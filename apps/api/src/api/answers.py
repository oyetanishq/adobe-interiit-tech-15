"""Which answers count as evidence (docs/personalisation/README.md, "Which answers count").

Every answer is kept in `attempts`. Whether one counts is worked out on read, so the rule can change without
touching old rows:
- the first attempt at a question counts, once. Later attempts are practice.
- a multiple-choice answer given faster than it can be read is a guess (handoff threshold: two seconds, or a fifth of
  the question's median answer time once 30 students have answered it in time). "I'm not sure yet" is not a
  guess: it always counts, as wrong.
- a question the student was shown as a worked example never counts.
- a run from the editor is never an answer, and a submission the grader could not grade is not one either.
- a practical is the one exception to "first attempt only": there are too few tasks to always give a new one, so a
  new submission of the same task counts again when it comes a day or more after the last counted one, up to
  PRACTICAL_COUNTED times per task (docs/assessment/mastery-checks.md, 2.1).
- a written answer that was mostly pasted in, or typed faster than a person types, is kept but not counted.
- a level-3 task fully passed at its first submit, with no run from the editor before it, counts but is marked
  "unverified"; the next check on the topic asks an explain item about it first.

The counted answers go to the roadmap engine as `answer` events, one each. Everything else stays visible to the
student as practice.
"""

from __future__ import annotations

import time
from datetime import datetime
from typing import Any

import psycopg
from psycopg.rows import DictRow
from psycopg.types.json import Jsonb

from api import bank, clock

Conn = psycopg.Connection[DictRow]

MIN_RESPONSE_MS = 2000
# Strategy B11: once a question has RAPID_MIN_TIMINGS valid timed answers from different students, a guess is an
# answer under max(2 s, RAPID_SHARE x the question's median time). Until then 2 s. MCQ only.
RAPID_MIN_TIMINGS = 30
RAPID_SHARE = 0.2
MEDIAN_TTL_SECONDS = 300
_medians: dict[str, Any] = {"at": float("-inf"), "values": {}}
NOT_SURE = "not_sure"
# a written answer is "correct" from half its marks (the model ticks checks, twice in a check, so a point is hard to
# earn: 3 of 6 checks); a hands-on task from 70% of its hidden tests
WRITTEN_PASS = 0.5
PRACTICAL_PASS = 0.7
PASS_SCORE = PRACTICAL_PASS  # kept for older callers: a hands-on task's mark


def pass_mark(kind: str) -> float:
    return WRITTEN_PASS if kind == "written" else PRACTICAL_PASS


def passes(kind: str, score: float | None) -> bool:
    """Is a written or hands-on answer's score a pass? (An MCQ is right or wrong.)"""
    return (score or 0) >= pass_mark(kind)
PRACTICAL_COUNTED = 3  # counted submissions per hands-on task
PRACTICAL_GAP_HOURS = 24  # between two counted submissions of the same task
PASTED_SHARE = 0.8  # of a written answer, pasted within five seconds of opening the item
TYPING_CPS = 15  # steady typing faster than this (characters a second) is not typing
WHY = {
    "repeat": "You have answered this question before, so this time is practice",
    "rushed": "Answered too quickly to have read the question, so it is not counted",
    "example": "You saw this question as a worked example, so it is practice",
    "pasted": "Most of this answer was pasted in, so it is practice; the feedback still applies",
    "retry_soon": "A hands-on task counts again a day after your last counted submission; this one is practice",
    "retry_spent": "This task has already counted three times; this submission is practice",
}


def _naive(t: datetime) -> datetime:
    return t.astimezone(clock.zone()).replace(tzinfo=None) if t.tzinfo else t  # on engine_now's clock (api/clock.py)


def examples(db: Conn, uid: int) -> dict[str, str]:
    """Questions shown to the student as a worked example: question id -> when (the engine's clock)."""
    row = db.execute("SELECT data->'examples' AS e FROM dashboard_state WHERE user_id = %s", (uid,)).fetchone()
    return (row and row["e"]) or {}


def note_example(db: Conn, uid: int, question_id: str, at: str) -> None:
    """Remember that a question was shown with its answer. The first time is the one that matters."""
    if question_id in examples(db, uid):
        return
    db.execute(
        "INSERT INTO dashboard_state (user_id, data) VALUES (%s, jsonb_build_object('examples', jsonb_build_object(%s::text, %s::text))) "
        "ON CONFLICT (user_id) DO UPDATE SET data = jsonb_set(dashboard_state.data, '{examples}', "
        "COALESCE(dashboard_state.data->'examples', '{}') || jsonb_build_object(%s::text, %s::text))",
        (uid, question_id, at, question_id, at),
    )


def methods(db: Conn, uid: int) -> dict[str, list[str]]:
    """Other ways in that the student tried on a topic (a worked example): topic id -> when, oldest first."""
    row = db.execute("SELECT data->'methods' AS m FROM dashboard_state WHERE user_id = %s", (uid,)).fetchone()
    return (row and row["m"]) or {}


def note_method(db: Conn, uid: int, topic_id: str, at: str) -> None:
    """Remember that the student opened a worked example on a topic, once a day at most."""
    seen = methods(db, uid).get(topic_id, [])
    if seen and seen[-1][:10] == at[:10]:
        return
    db.execute(
        "INSERT INTO dashboard_state (user_id, data) VALUES (%s, jsonb_build_object('methods', jsonb_build_object(%s::text, %s::jsonb))) "
        "ON CONFLICT (user_id) DO UPDATE SET data = jsonb_set(dashboard_state.data, '{methods}', "
        "COALESCE(dashboard_state.data->'methods', '{}') || jsonb_build_object(%s::text, %s::jsonb))",
        (uid, topic_id, Jsonb([at]), topic_id, Jsonb([*seen, at])),
    )


def item_medians(db: Conn) -> dict[str, float]:
    """Median valid response time per question, for questions with at least RAPID_MIN_TIMINGS of them. A valid
    timing is a student's first timed answer to the question that was not itself a guess under the 2 s floor and
    not "I'm not sure yet". Kept for MEDIAN_TTL_SECONDS per process: one grouped query, not one per answer."""
    now = time.monotonic()
    if now - _medians["at"] < MEDIAN_TTL_SECONDS:
        return _medians["values"]
    rows = db.execute(
        "SELECT question_id, percentile_cont(0.5) WITHIN GROUP (ORDER BY response_ms) AS med FROM ("
        "  SELECT DISTINCT ON (user_id, question_id) question_id, response_ms FROM live_attempts"
        "  WHERE kind = 'mcq' AND context <> 'run' AND status <> 'failed' AND response_ms >= %s AND answer IS DISTINCT FROM %s"
        "  ORDER BY user_id, question_id, id"
        ") t GROUP BY question_id HAVING count(*) >= %s",
        (MIN_RESPONSE_MS, NOT_SURE, RAPID_MIN_TIMINGS),
    ).fetchall()
    values = {r["question_id"]: float(r["med"]) for r in rows}
    _medians.update(at=now, values=values)
    return values


def forget_medians() -> None:
    """Drop the cached medians (tests, or after a bulk import)."""
    _medians.update(at=float("-inf"), values={})


def rapid_threshold(median_ms: float | None) -> int:
    """The rapid-guess threshold for a question: max(2 s, 0.2 x its median), or 2 s without enough timings."""
    if median_ms is None:
        return MIN_RESPONSE_MS
    return max(MIN_RESPONSE_MS, int(RAPID_SHARE * median_ms))


def pasted(signals: dict[str, Any] | None) -> bool:
    """Was a written answer pasted in rather than written? From what the page measured while it was typed."""
    s = signals or {}
    return float(s.get("paste_share") or 0) > PASTED_SHARE or float(s.get("cps") or 0) > TYPING_CPS


def judge(
    kind: str,
    answer: str | None,
    response_ms: int | None,
    status: str,
    seen: bool,
    shown_as_example: bool,
    min_ms: int = MIN_RESPONSE_MS,
    signals: dict[str, Any] | None = None,
    retry: str | None = None,
) -> str | None:
    """Why an answer does not count, or None when it does. `min_ms` is the question's rapid-guess threshold.
    `retry`: for a practical seen before, None when this submission may count again, else why not."""
    if seen and kind == "practical" and not shown_as_example:
        return retry
    if seen:
        return "repeat"
    if shown_as_example:
        return "example"
    if kind == "mcq" and answer != NOT_SURE and (status == "failed" or (response_ms is not None and response_ms < min_ms)):
        return "rushed"
    if kind == "written" and pasted(signals):
        return "pasted"
    return None


def practical_retry(counted_at: list[datetime], at: datetime) -> str | None:
    """May a new submission of a task count, given when its earlier submissions counted?"""
    if len(counted_at) >= PRACTICAL_COUNTED:
        return "retry_spent"
    if counted_at and (at - counted_at[-1]).total_seconds() < PRACTICAL_GAP_HOURS * 3600:
        return "retry_soon"
    return None


def all_answers(db: Conn, uid: int) -> list[dict[str, Any]]:
    """Every answer in the order given, each with `counted` and, when it is not, `why`."""
    rows = db.execute(
        "SELECT id, question_id, kind, topic_id, context, answer, correct, score, status, response_ms, at, created_at, "
        "confidence, signals, check_id FROM live_attempts WHERE user_id = %s AND context <> 'run' AND status <> 'pending' ORDER BY id",
        (uid,),
    ).fetchall()
    shown = examples(db, uid)
    medians = item_medians(db) if any(r["kind"] == "mcq" and r["response_ms"] is not None for r in rows) else {}
    seen: set[str] = set()
    tasks: dict[str, list[datetime]] = {}  # practical -> when its submissions counted
    out = []
    for r in rows:
        if r["status"] == "failed" and r["kind"] != "mcq":
            continue  # the grader could not grade it: not an answer
        at = r["at"] or _naive(r["created_at"])
        qid = r["question_id"]
        example_at = shown.get(qid)
        retry = practical_retry(tasks.get(qid, []), at) if r["kind"] == "practical" else None
        why = judge(r["kind"], r["answer"], r["response_ms"], r["status"], qid in seen, bool(example_at) and example_at <= at.isoformat(), rapid_threshold(medians.get(qid)), r["signals"], retry)
        first = qid not in seen
        seen.add(qid)
        # a written answer is judged from its score, so a change of pass mark applies to old answers too
        correct = passes("written", r["score"]) if r["kind"] == "written" else bool(r["correct"]) if r["correct"] is not None else passes(r["kind"], r["score"])
        q = bank.get(qid)
        unverified = bool(
            r["kind"] == "practical" and first and q is not None and q.level == 3 and (r["score"] or 0) >= 0.999 and not (r["signals"] or {}).get("runs")
        )
        if why is None and r["kind"] == "practical":
            tasks.setdefault(qid, []).append(at)
        out.append({
            "id": r["id"], "question_id": qid, "topic_id": r["topic_id"], "kind": r["kind"], "context": r["context"], "correct": correct,
            "score": r["score"], "at": at, "counted": why is None, "why": why, "confidence": r["confidence"], "check_id": r["check_id"],
            "level": q.level if q else None, "action": q.cognitive_action if q else None, "unverified": unverified,
        })
    return out


def events(db: Conn, uid: int) -> list[dict[str, Any]]:
    """The engine's view: one `answer` event per counted answer, and a `method` event per worked example
    (it is what gets a stuck topic moving again)."""
    out: list[dict[str, Any]] = []
    for a in all_answers(db, uid):
        if not a["counted"]:
            continue
        e = {"type": "answer", "at": a["at"].isoformat(), "seq": a["id"], "topic_id": a["topic_id"], "question_id": a["question_id"], "kind": a["kind"], "correct": a["correct"], "source": a["context"]}
        # partial credit, the item's level and action (its guess and slip), and how sure the student was
        if a["kind"] != "mcq" and a["score"] is not None:
            e["score"] = round(float(a["score"]), 4)
        e |= {k: a[k] for k in ("level", "action", "confidence") if a[k] is not None}
        if a["unverified"]:
            e["unverified"] = True
        out.append(e)
    for topic_id, times in sorted(methods(db, uid).items()):
        out += [{"type": "method", "at": at, "topic_id": topic_id, "method": "worked example"} for at in times]
    return out


def met(db: Conn, uid: int) -> set[str]:
    """Questions the student has already met: answered (a run does not count) or shown as a worked example."""
    rows = db.execute("SELECT DISTINCT question_id FROM live_attempts WHERE user_id = %s AND context <> 'run'", (uid,)).fetchall()
    return {r["question_id"] for r in rows} | set(examples(db, uid))


def unseen_first(pool: list[bank.Question], seen: set[str]) -> list[bank.Question]:
    """Questions the student has not met come first, so their answers can count."""
    return sorted(pool, key=lambda q: (q.id in seen, q.id))


def verdict(
    db: Conn, uid: int, q: bank.Question, option_id: str | None, response_ms: int | None, at: str, status: str = "graded", signals: dict[str, Any] | None = None
) -> str | None:
    """Would an answer to this question, given now, count? Called just before it is saved."""
    seen = db.execute("SELECT 1 FROM live_attempts WHERE user_id = %s AND question_id = %s AND context <> 'run' AND NOT (status = 'failed' AND kind <> 'mcq') LIMIT 1", (uid, q.id)).fetchone() is not None
    example_at = examples(db, uid).get(q.id)
    min_ms = rapid_threshold(item_medians(db).get(q.id)) if q.kind == "mcq" and response_ms is not None else MIN_RESPONSE_MS
    retry = None
    if q.kind == "practical" and seen:
        when = datetime.fromisoformat(at)
        mine = [a for a in all_answers(db, uid) if a["question_id"] == q.id and a["counted"]]
        retry = practical_retry([a["at"] for a in mine], when)
    return judge(q.kind, option_id, response_ms, status, seen, bool(example_at) and example_at <= at, min_ms, signals, retry)


def save_mcq(
    db: Conn, uid: int, q: bank.Question, option_id: str, context: str, at: str, response_ms: int | None = None, confidence: int | None = None, check_id: int | None = None
) -> dict[str, Any]:
    """Grade and store one multiple-choice answer. Returns the grading with `counted` and `why`.
    `response_ms`: time from the question being shown to the answer, measured by the client (None: not timed).
    `confidence`: 0 guessing, 1 fairly sure, 2 certain (None: not asked or not given)."""
    if response_ms is not None:
        response_ms = max(0, min(int(response_ms), 24 * 3600 * 1000))
    graded = bank.grade_mcq(q, option_id)
    why = verdict(db, uid, q, option_id, response_ms, at)
    db.execute(
        "INSERT INTO attempts (user_id, question_id, kind, topic_id, context, answer, correct, score, response_ms, at, confidence, check_id) "
        "VALUES (%s, %s, 'mcq', %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (uid, q.id, q.topic_id, context, option_id, graded["correct"], 1.0 if graded["correct"] else 0.0, response_ms, at, confidence, check_id),
    )
    return {**graded, "counted": why is None, "why": WHY.get(why or "")}


def save_written(
    db: Conn, uid: int, q: bank.Question, text: str, graded: dict[str, Any], at: str, context: str = "practice", check_id: int | None = None, signals: dict[str, Any] | None = None
) -> int:
    row = db.execute(
        "INSERT INTO attempts (user_id, question_id, kind, topic_id, context, answer, correct, score, result, at, check_id, signals) "
        "VALUES (%s, %s, 'written', %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (uid, q.id, q.topic_id, context, text, passes("written", graded["score"]), graded["score"], Jsonb(graded), at, check_id, Jsonb(signals) if signals else None),
    ).fetchone()
    return int(row["id"])
