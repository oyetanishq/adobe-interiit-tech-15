"""Checks: the ladder that replaces the quiz (api/checks.py has the rules; docs/assessment/mastery-checks.md the plan).

    POST /api/me/checks                 start a check on a topic (or resume the open one for the same topic and purpose)
    GET  /api/me/checks/{id}            where it stands; a practical waiting for the grader is looked up again
    POST /api/me/checks/{id}/answer     an MCQ (with how sure the student was) or a written answer
    POST /api/me/checks/{id}/submit     a practical: the attempt made on the task page (upload or editor)
    POST /api/me/checks/{id}/finish     end it now (the answers given so far stand)

Every answer is saved as an attempt with the check's id; api/answers.py still decides what counts. A finished check
leaves one `score` event for the history pages, ticks its module when it reached a written answer (a module
check), fills the week's row (a weekly check or a re-check), and records a test-out check's result (`test_out`).
"""

from __future__ import annotations

import logging
import random
from datetime import datetime
from typing import Any

from fastapi import APIRouter, HTTPException, status
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from api import answers, bank, checks, difficulty, engine, llm, question_levels
from api.db import Db
from api.engine import kb
from api.mastery import STATE_LABEL, student_state
from api.roadmap.build import PROVE, TESTOUT
from api.roadmap.evidence import P0
from api.roadmap.state import clamp_minutes
from api.routes.dashboard import WEEKLY_TOPICS, _is_recheck, _monday, _weekly_open
from api.routes.plan import complete_module
from api.routes.practice import _score_event, names, resolve_attempt
from api.security import CurrentStudent

router = APIRouter(prefix="/api/me", tags=["checks"])
log = logging.getLogger(__name__)

SOURCE = {
    "daily": "daily check",
    "weekly": "weekly check",
    "recheck": "re-check",
    "checkpoint": "checkpoint check",
    "prove": "prove it",
    "practice": "practice check",
    "testout": "test-out check",
}
RESUME_HOURS = 12


class CheckIn(BaseModel):
    topic_id: str | None = None  # left out: the topic of task_id, a roadmap module
    purpose: str = Field(default="practice", pattern="^(daily|weekly|recheck|checkpoint|prove|practice|testout)$")
    task_id: str | None = None  # the roadmap entry this check is for (a module check, "prove it" or a test-out)
    count: int | None = Field(default=None, ge=1, le=10)  # a daily check's most MCQs (the dashboard's 3-question check)
    activity_minutes: float | None = Field(default=None, ge=0, le=24 * 60)  # a module's check: the active minutes on it before


def _row(db: Db, uid: int, check_id: int, lock: bool = False) -> dict[str, Any]:
    row = db.execute(f"SELECT * FROM checks WHERE id = %s AND user_id = %s{' FOR UPDATE' if lock else ''}", (check_id, uid)).fetchone()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown check")
    return row


def _pools(topic_id: str) -> dict[str, list[bank.Question]]:
    return {k: bank.topic_questions(topic_id, k) for k in ("mcq", "written", "practical")}


def _counted_tasks(all_answers: list[dict[str, Any]]) -> dict[str, list[datetime]]:
    out: dict[str, list[datetime]] = {}
    for a in all_answers:
        if a["kind"] == "practical" and a["counted"]:
            out.setdefault(a["question_id"], []).append(a["at"])
    return out


def _next(db: Db, uid: int, row: dict[str, Any], state: dict[str, Any]) -> bank.Question | None:
    """Pick the next item (or end the check) and save the state."""
    q = None
    if not state["ended"]:
        everything = answers.all_answers(db, uid)
        q = checks.next_item(
            state,
            _pools(state["topic_id"]),
            answers.met(db, uid),
            difficulty.measured(db),
            _counted_tasks(everything),
            datetime.fromisoformat(engine.engine_now(db, uid)),
            f"{uid}:{state['topic_id']}:{row['seed']}",
        )
    db.execute("UPDATE checks SET state = %s WHERE id = %s", (Jsonb(state), row["id"]))
    return q


def _item(q: bank.Question) -> dict[str, Any]:
    out = bank.public(q)
    if q.kind == "mcq":
        out["statement_md"] = bank.statement(q)
    return out


def _asked_view(state: dict[str, Any]) -> list[dict[str, Any]]:
    """Each answer of the check, for the result screen: what was asked, the score, and for a written answer the
    checks met and missed with the student's own words."""
    out = []
    for a in state["asked"]:
        q = bank.get(a["question_id"])
        out.append({
            "question_id": a["question_id"],
            "kind": a["kind"],
            "rung": a["rung"],
            "title": q.title if q else a["question_id"],
            "level": q.level if q else None,
            "score": a["s"],
            "counted": a["counted"],
            **{k: a[k] for k in ("why", "chosen", "answer", "options", "explanation", "criteria", "feedback", "confidence", "attempt_id") if a.get(k) is not None},
        })
    return out


def view(db: Db, uid: int, row: dict[str, Any], q: bank.Question | None = None) -> dict[str, Any]:
    state = row["state"]
    if q is None and state.get("current"):
        q = bank.get(state["current"])
    out: dict[str, Any] = {
        "check_id": row["id"],
        "topic_id": state["topic_id"],
        **names(state["topic_id"]),
        "purpose": row["purpose"],
        "task_id": row["task_id"],
        "status": row["status"],
        "rung": state["rung"],
        "estimate": state["p"],
        "budget_min": row["budget_min"],
        "spent_min": round(state["spent_ms"] / 60000, 1),
        "skipped": state["skipped"],
        "ended": state["ended"],
        "asked": _asked_view(state),
        "item": _item(q) if q is not None and row["status"] != "done" else None,
        "attempt_id": state.get("attempt"),
        "confidence": state["rung"] == 1,
        "error": state.get("last_error"),
    }
    if row["status"] == "done":
        out["result"] = state.get("result")
    return engine.to_json(out)


def _finish(db: Db, uid: int, row: dict[str, Any], state: dict[str, Any]) -> None:
    """End the check: its score event, the module tick, the week's row, and where the topic now stands."""
    state["ended"] = state["ended"] or "stopped"
    now = engine.engine_now(db, uid)
    topic_id = state["topic_id"]
    if state["asked"]:
        _score_event(db, uid, topic_id, checks.score(state), SOURCE[row["purpose"]], clamp_minutes(state["spent_ms"] / 60000))
    ticked = False
    if row["task_id"] and row["purpose"] == "testout":
        # taken, whatever the result: a pass keeps the topic's modules out of the roadmap, a fail brings them back
        engine.add_event(
            db, uid, "test_out",
            {"topic_id": topic_id, "task_id": row["task_id"], "level": state.get("level", 2), "passed": checks.testout_passed(state)},
            "student",
        )
        engine.add_event(db, uid, "finished", {"task_id": row["task_id"]}, "student")
        state["passed"] = checks.testout_passed(state)
        ticked = True
    elif row["task_id"] and row["purpose"] in ("checkpoint", "prove") and state["ended"] != "struggling" and (checks.produced(state) or state["ended"] == "no_items"):
        if row["task_id"] in kb().modules:  # a module: its one-shot partners, measured minutes and dashboard record too
            spent = (state.get("activity_minutes") or 0) + state["spent_ms"] / 60000
            right = sum(1 for a in state["asked"] if checks.passed(a))
            complete_module(db, uid, row["task_id"], spent, right, len(state["asked"]))
        else:
            engine.add_event(db, uid, "finished", {"task_id": row["task_id"]}, "student")
        ticked = True
    if row["purpose"] in ("weekly", "recheck") and state["asked"]:
        monday = _monday(engine.today_for(db, uid))
        week = [{
            "question_id": a["question_id"], "kind": a["kind"], "prompt": a.get("prompt") or "", "options": a.get("options") or [],
            "chosen": a.get("chosen"), "answer": a.get("answer"), "correct": checks.passed(a), "score": a["s"],
            "why": a.get("explanation") or a.get("feedback") or "", "counted": a["counted"], **({"recheck": True} if row["purpose"] == "recheck" else {}),
        } for a in state["asked"]]
        db.execute(
            "INSERT INTO weekly_checks (user_id, monday, topic_id, correct, total, answers, at) VALUES (%s, %s, %s, %s, %s, %s, %s) "
            "ON CONFLICT DO NOTHING",
            (uid, monday, topic_id, sum(1 for a in week if a["correct"]), len(week), Jsonb(week), now),
        )
    st = student_state(db, uid)
    ts = st.topics.get(topic_id)
    state_now = "refresh" if ts is not None and ts.needs_refresh(engine.today_for(db, uid)) else st.status(topic_id)
    state["result"] = {
        "score": round(checks.score(state), 3),
        "shown_by": checks.shown_by(state),
        "ticked": ticked,
        **({"tested_out": state["passed"], "level": state.get("level", 2)} if "passed" in state else {}),
        "topic": {
            "state": state_now,
            "state_label": STATE_LABEL[state_now],
            "reason": st.why(topic_id),
            "estimate": round(ts.estimate, 3) if ts else None,
            "misconception": bool(ts and ts.misconception),
            "task_count": len(bank.topic_questions(topic_id, "practical")) + len(bank.topic_questions(topic_id, "written")),
        },
    }
    db.execute("UPDATE checks SET state = %s, status = 'done', finished_at = %s WHERE id = %s", (Jsonb(state), now, row["id"]))
    row["status"] = "done"
    row["state"] = state


@router.post("/checks")
def start(body: CheckIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    uid = user["id"]
    module = kb().modules.get(body.task_id or "")
    if body.topic_id is None:
        if module is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Name a topic, or a module as the task")
        body.topic_id = module.topic_id
    if body.topic_id not in kb().topics and not bank.topic_questions(body.topic_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown topic")
    if not bank.topic_questions(body.topic_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No check for this module yet: mark it complete yourself" if module else "No questions for this topic yet")
    now = engine.engine_now(db, uid)
    purpose = body.purpose
    if body.task_id and purpose == "practice":
        # a roadmap task: "prove it", a test-out check, or a module's (or an added test's) check, which ticks it
        purpose = "prove" if body.task_id.startswith(PROVE) else "testout" if body.task_id.startswith(TESTOUT) else "checkpoint"
    if purpose == "testout" and body.task_id != f"{TESTOUT}{body.topic_id}":
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "A test-out check is the roadmap's task for its topic")
    if purpose == "weekly":
        _weekly_open(db, uid)
        if _is_recheck(db, uid, body.topic_id):
            purpose = "recheck"
    # a check left open (a refresh, a closed tab) is picked up again rather than started over
    open_row = db.execute(
        "SELECT * FROM checks WHERE user_id = %s AND topics = %s AND purpose = %s AND task_id IS NOT DISTINCT FROM %s "
        "AND status IN ('open', 'grading') AND started_at > %s::timestamp - make_interval(hours => %s) ORDER BY id DESC LIMIT 1",
        (uid, [body.topic_id], purpose, body.task_id, now, RESUME_HOURS),
    ).fetchone()
    if open_row is not None:
        return view(db, uid, open_row)
    try:
        difficulty.maybe_refresh(db, datetime.fromisoformat(now))
    except Exception:  # measuring difficulty must never stop a check
        log.exception("could not refresh item difficulty")
    st = student_state(db, uid)
    if purpose == "testout" and body.topic_id not in st.testing:
        raise HTTPException(status.HTTP_409_CONFLICT, "No test-out is booked for this topic: it needs a strong grade in a course that covers it")
    ts = st.topics.get(body.topic_id)
    p = ts.estimate if ts else P0
    module_id = body.task_id if body.task_id and question_levels.module_band(body.task_id) else None
    band = question_levels.module_band(module_id) if module_id else question_levels.topic_band(body.topic_id, st.finished_at)
    # a test-out check asks across the topic up to the level the course covered it to
    tested = st.testing.get(body.topic_id) or st.grade_level.get(body.topic_id) or 2
    if purpose == "testout":
        band = (1, tested)
    style = engine.settings_row(db, uid)["practice_style"] or {}
    minutes = checks.budget(purpose, style.get("len"), WEEKLY_TOPICS)
    state = checks.new_state(
        body.topic_id, purpose, p, band or question_levels.FULL, module_id, minutes,
        explain_first=bool(ts and (ts.misconception or ts.unverified)), max_mcq=body.count if purpose == "daily" else None, llm=llm.enabled(),
    )
    if body.activity_minutes is not None:
        state["activity_minutes"] = body.activity_minutes
    if purpose == "testout":
        state["level"] = tested
    seed = random.SystemRandom().randrange(1, 2**31)
    row = db.execute(
        "INSERT INTO checks (user_id, purpose, topics, task_id, budget_min, seed, state, started_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING *",
        (uid, purpose, [body.topic_id], body.task_id, minutes, seed, Jsonb(state), now),
    ).fetchone()
    q = _next(db, uid, row, state)
    if q is None:
        _finish(db, uid, row, state)
    return view(db, uid, row, q)


@router.get("/checks/{check_id}")
def get(check_id: int, user: CurrentStudent, db: Db) -> dict[str, Any]:
    uid = user["id"]
    row = _row(db, uid, check_id, lock=True)
    if row["status"] == "grading":
        _poll_practical(db, uid, row)
    return view(db, uid, row)


class AnswerIn(BaseModel):
    question_id: str
    option_id: str | None = None  # an MCQ
    response_ms: int | None = Field(default=None, ge=0)
    confidence: int | None = Field(default=None, ge=0, le=2)  # 0 guessing, 1 fairly sure, 2 certain
    text: str | None = Field(default=None, min_length=20, max_length=6000)  # a written answer
    signals: dict[str, float] | None = None  # how the written answer was entered: paste_share, cps


def _open(db: Db, uid: int, check_id: int, question_id: str) -> tuple[dict[str, Any], dict[str, Any], bank.Question]:
    row = _row(db, uid, check_id, lock=True)
    state = row["state"]
    if row["status"] != "open" or state.get("current") != question_id:
        raise HTTPException(status.HTTP_409_CONFLICT, "Not the question this check is on")
    q = bank.get(question_id)
    if q is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown question")
    return row, state, q


def _context(purpose: str) -> str:
    return "checkpoint" if purpose == "checkpoint" else "practice"


def _after(db: Db, uid: int, row: dict[str, Any], state: dict[str, Any]) -> dict[str, Any]:
    checks.advance(state)
    q = _next(db, uid, row, state)
    if q is None:
        _finish(db, uid, row, state)
    row["state"] = state
    return view(db, uid, row, q)


@router.post("/checks/{check_id}/answer")
def answer(check_id: int, body: AnswerIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    uid = user["id"]
    row, state, q = _open(db, uid, check_id, body.question_id)
    at = engine.engine_now(db, uid)
    if q.kind == "mcq":
        if not body.option_id:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Pick an option")
        graded = answers.save_mcq(db, uid, q, body.option_id, _context(row["purpose"]), at, body.response_ms, body.confidence, check_id)
        public = bank.public(q)
        checks.record(state, q, 1.0 if graded["correct"] else 0.0, graded["counted"], body.response_ms, extra={
            "chosen": body.option_id, "answer": graded["correct_option_id"], "explanation": graded["explanation"] or "",
            "why": graded["why"], "confidence": body.confidence, "prompt": bank.statement(q) or q.title, "options": public["options"],
        }, confidence=body.confidence)
    elif q.kind == "written":
        if not body.text:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Write an answer")
        try:
            graded = llm.grade_written_twice(bank.statement(q), body.text, q.marking)
        except llm.LLMDisabled as exc:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from None
        except Exception as exc:  # noqa: BLE001 - provider errors, timeouts, bad JSON
            raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"Marking failed, try again: {exc.__class__.__name__}") from None
        signals = {k: float(v) for k, v in (body.signals or {}).items() if k in ("paste_share", "cps")}
        why = answers.verdict(db, uid, q, None, None, at, signals=signals)
        attempt_id = answers.save_written(db, uid, q, body.text, graded, at, _context(row["purpose"]), check_id, signals or None)
        checks.record(state, q, float(graded["score"]), why is None, body.response_ms, attempt_id, extra={
            "why": answers.WHY.get(why or ""), "criteria": graded.get("criteria"), "feedback": graded.get("feedback") or "", "prompt": q.title,
        })
    else:
        raise HTTPException(status.HTTP_409_CONFLICT, "A hands-on task is submitted from its page")
    return _after(db, uid, row, state)


class SubmitIn(BaseModel):
    attempt_id: int


def _poll_practical(db: Db, uid: int, row: dict[str, Any]) -> None:
    """A practical waiting for the grader: look again; once graded, it is the check's answer."""
    state = row["state"]
    a = db.execute("SELECT * FROM attempts WHERE id = %s AND user_id = %s", (state.get("attempt"), uid)).fetchone()
    if a is None:
        state["attempt"] = None
        db.execute("UPDATE checks SET state = %s, status = 'open' WHERE id = %s", (Jsonb(state), row["id"]))
        row["status"] = "open"
        return
    a = resolve_attempt(db, uid, a)
    if a["status"] == "pending":
        return
    if a["status"] == "failed":  # the grader could not grade it: the task stays, try again
        state["attempt"] = None
        state["last_error"] = "The grader could not grade that submission; submit again"
        db.execute("UPDATE checks SET state = %s, status = 'open' WHERE id = %s", (Jsonb(state), row["id"]))
        row["status"] = "open"
        return
    q = bank.get(a["question_id"])
    assert q is not None
    mine = next((x for x in answers.all_answers(db, uid) if x["id"] == a["id"]), None)
    counted = bool(mine and mine["counted"])
    checks.record(state, q, float(a["score"] or 0), counted, None, a["id"], extra={
        "why": answers.WHY.get((mine or {}).get("why") or ""), "unverified": bool(mine and mine["unverified"]),
    })
    row["status"] = "open"
    db.execute("UPDATE checks SET status = 'open' WHERE id = %s", (row["id"],))
    _after(db, uid, row, state)


@router.post("/checks/{check_id}/submit")
def submit(check_id: int, body: SubmitIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    """The practical of this check was submitted on its task page: tie the attempt to the check and wait for it."""
    uid = user["id"]
    a = db.execute("SELECT * FROM attempts WHERE id = %s AND user_id = %s", (body.attempt_id, uid)).fetchone()
    if a is None or a["context"] == "run":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown submission")
    row, state, _q = _open(db, uid, check_id, a["question_id"])
    db.execute("UPDATE attempts SET check_id = %s WHERE id = %s", (check_id, a["id"]))
    state["attempt"] = a["id"]
    state.pop("last_error", None)
    db.execute("UPDATE checks SET state = %s, status = 'grading' WHERE id = %s", (Jsonb(state), check_id))
    row["status"] = "grading"
    _poll_practical(db, uid, row)
    return view(db, uid, row)


@router.post("/checks/{check_id}/finish")
def finish(check_id: int, user: CurrentStudent, db: Db) -> dict[str, Any]:
    """End the check now. The answers given so far stand; a practical still being graded is left to the grader."""
    uid = user["id"]
    row = _row(db, uid, check_id, lock=True)
    if row["status"] != "done":
        state = row["state"]
        state["current"] = None
        _finish(db, uid, row, state)
    return view(db, uid, row)
