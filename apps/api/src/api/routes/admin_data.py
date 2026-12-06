"""Data control, part two (docs/data-control/README.md): a student's scores and plan settings, and the change log.

Scores are the student's answers (attempts) and the result of each sitting (learner_events of type score). An admin
can rescore an answer, void it (it stops counting everywhere, through the live_attempts view, and can be restored),
or add a simulated result: a short quiz on one topic with a chosen score, for showing how the plan adapts to a strong
or a weak result. Plan settings are the student's own choices: an admin can read them and propose a change, which
the student accepts or rejects like any other preview (F-078).
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from api import answers, bank, engine, reprocess, tools
from api.db import Db
from api.engine import Conn, kb
from api.routes.admin import Admin, admin_session, apply, summary

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(admin_session)])

MAX_ATTEMPTS = 400


def _student(db: Conn, student_id: int) -> dict[str, Any]:
    row = db.execute("SELECT id, name, email FROM users WHERE id = %s AND role = 'student'", (student_id,)).fetchone()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Student not found")
    return row


def _topic(topic_id: str) -> str:
    t = kb().topics.get(topic_id)
    return t.name if t else topic_id


# ---------------------------------------------------------------- scores


@router.get("/students/{student_id}/scores")
def scores(student_id: int, db: Db) -> dict[str, Any]:
    """Every answer (newest first, voided ones too), each sitting's result, the student's checks, and the topics a
    simulated result can be given for."""
    _student(db, student_id)
    judged = {a["id"]: a for a in answers.all_answers(db, student_id)}
    rows = db.execute(
        "SELECT id, question_id, kind, topic_id, context, correct, score, status, at, created_at, voided_at, void_reason, result "
        "FROM attempts WHERE user_id = %s AND context <> 'run' ORDER BY id DESC LIMIT %s",
        (student_id, MAX_ATTEMPTS),
    ).fetchall()
    out_attempts = []
    for r in rows:
        q = bank.get(r["question_id"])
        j = judged.get(r["id"])
        out_attempts.append({
            "id": r["id"], "question_id": r["question_id"], "title": q.title if q else r["question_id"], "kind": r["kind"],
            "topic_id": r["topic_id"], "topic": _topic(r["topic_id"]), "context": r["context"], "correct": r["correct"], "score": r["score"],
            "status": r["status"], "at": r["at"] or r["created_at"], "voided_at": r["voided_at"], "void_reason": r["void_reason"],
            "simulated": bool((r["result"] or {}).get("simulated")), "counted": bool(j and j["counted"]), "why": j["why"] if j else ("voided" if r["voided_at"] else None),
        })
    results = db.execute(
        "SELECT id, payload, at, source FROM learner_events WHERE user_id = %s AND type = 'score' ORDER BY id DESC LIMIT 100", (student_id,)
    ).fetchall()
    checks = db.execute(
        "SELECT id, purpose, topics, status, started_at, finished_at FROM checks WHERE user_id = %s ORDER BY id DESC LIMIT 50", (student_id,)
    ).fetchall()
    counts = bank.counts_by_topic()
    topics = sorted(
        ({"topic_id": t, "name": _topic(t), "skill": kb().skills.get(kb().topics[t].skill_id, ""), "mcq": c.get("mcq", 0)} for t, c in counts.items() if c.get("mcq") and t in kb().topics),
        key=lambda x: (x["skill"], x["name"]),
    )
    return engine.to_json({
        "attempts": out_attempts,
        "results": [
            {"id": r["id"], "at": r["at"], "topic_id": r["payload"].get("topic_id"), "topic": _topic(r["payload"].get("topic_id") or ""), "score": r["payload"].get("score"),
             "source": r["payload"].get("source") or r["source"], "simulated": bool(r["payload"].get("simulated")), "label": r["payload"].get("label")}
            for r in results
        ],
        "checks": [{**c, "topics": [_topic(t) for t in c["topics"]]} for c in checks],
        "topics": topics,
    })


class Rescore(BaseModel):
    score: float | None = Field(default=None, ge=0, le=1)  # written and hands-on answers: 0-1
    correct: bool | None = None  # a multiple-choice answer: right or wrong


class Void(BaseModel):
    reason: str = Field(default="", max_length=300)


def _attempt(db: Conn, student_id: int, attempt_id: int) -> dict[str, Any]:
    row = db.execute("SELECT * FROM attempts WHERE id = %s AND user_id = %s", (attempt_id, student_id)).fetchone()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Answer not found")
    return row


@router.patch("/students/{student_id}/attempts/{attempt_id}")
def rescore(student_id: int, attempt_id: int, body: Rescore, db: Db) -> dict[str, Any]:
    """Correct the grading of one answer."""
    a = _attempt(db, student_id, attempt_id)
    if a["kind"] == "mcq":
        if body.correct is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Say whether the answer is right (correct)")
        score, correct = (1.0 if body.correct else 0.0), body.correct
    else:
        if body.score is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Give the score, from 0 to 1")
        score, correct = body.score, answers.passes(a["kind"], body.score)
    _, out = apply(db, lambda: db.execute("UPDATE attempts SET score = %s, correct = %s, status = 'graded' WHERE id = %s", (score, correct, attempt_id)), student_id)
    return {"reprocessed": summary(out), **scores(student_id, db)}


@router.post("/students/{student_id}/attempts/{attempt_id}/void")
def void(student_id: int, attempt_id: int, body: Void, admin: Admin, db: Db) -> dict[str, Any]:
    """Stop an answer counting anywhere (mastery, checks, difficulty). The row stays, and can be restored."""
    a = _attempt(db, student_id, attempt_id)
    if a["voided_at"] is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "This answer is voided already")
    _, out = apply(
        db, lambda: db.execute("UPDATE attempts SET voided_at = now(), voided_by = %s, void_reason = %s WHERE id = %s", (admin["id"], body.reason.strip() or None, attempt_id)), student_id
    )
    return {"reprocessed": summary(out), **scores(student_id, db)}


@router.post("/students/{student_id}/attempts/{attempt_id}/restore")
def restore(student_id: int, attempt_id: int, db: Db) -> dict[str, Any]:
    a = _attempt(db, student_id, attempt_id)
    if a["voided_at"] is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "This answer is not voided")
    _, out = apply(db, lambda: db.execute("UPDATE attempts SET voided_at = NULL, voided_by = NULL, void_reason = NULL WHERE id = %s", (attempt_id,)), student_id)
    return {"reprocessed": summary(out), **scores(student_id, db)}


class Simulated(BaseModel):
    topic_id: str
    score: float = Field(ge=0, le=1)
    questions: int = Field(default=5, ge=1, le=20)
    label: str = Field(default="Simulated quiz", max_length=80)


@router.post("/students/{student_id}/scores", status_code=status.HTTP_201_CREATED)
def simulate(student_id: int, body: Simulated, admin: Admin, db: Db) -> dict[str, Any]:
    """A simulated result (docs/data-control/README.md, 4): `questions` multiple-choice answers on one topic, of which
    round(score x questions) are right, stored as answers like the student's own and marked simulated, plus the
    sitting's result. Questions the student hasn't met come first, since only a first answer counts."""
    _student(db, student_id)
    if body.topic_id not in kb().topics:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"Unknown topic: {body.topic_id}")
    pool = [q for qid in bank.bank().by_topic.get(body.topic_id, []) if (q := bank.get(qid)) and q.kind == "mcq" and q.answer and len(q.options) > 1]
    if not pool:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"The question bank has no multiple-choice question on {_topic(body.topic_id)}")
    met = answers.met(db, student_id)
    picked = answers.unseen_first(pool, met)[: body.questions]
    right = round(body.score * len(picked))
    at = engine.engine_now(db, student_id)

    def write() -> int:
        for i, q in enumerate(picked):
            ok = i < right
            option = q.answer if ok else next(o["id"] for o in q.options if o["id"] != q.answer)
            db.execute(
                "INSERT INTO attempts (user_id, question_id, kind, topic_id, context, answer, correct, score, at, result) VALUES (%s, %s, 'mcq', %s, 'checkpoint', %s, %s, %s, %s, %s)",
                (student_id, q.id, q.topic_id, option, ok, 1.0 if ok else 0.0, at, Jsonb({"simulated": True, "by": admin["id"], "label": body.label})),
            )
        db.execute(
            "INSERT INTO learner_events (user_id, type, payload, at, source) VALUES (%s, 'score', %s, %s, 'admin')",
            (student_id, Jsonb({"topic_id": body.topic_id, "score": round(right / len(picked), 3), "source": "admin", "simulated": True, "label": body.label, "questions": len(picked)}), at),
        )
        return sum(q.id not in met for q in picked)

    fresh, out = apply(db, write, student_id)
    note = None if fresh == len(picked) else f"{len(picked) - fresh} of the {len(picked)} questions were met before, so those answers don't count towards mastery."
    return {"reprocessed": summary(out), "asked": len(picked), "right": right, "counting": fresh, "note": note, **scores(student_id, db)}


# ---------------------------------------------------------------- plan settings


@router.get("/students/{student_id}/settings")
def settings(student_id: int, db: Db) -> dict[str, Any]:
    """The student's own plan choices, as the roadmap reads them."""
    _student(db, student_id)
    row = db.execute("SELECT * FROM learner_settings WHERE user_id = %s", (student_id,)).fetchone()
    cur = engine.current_plan(db, student_id)
    if row is None:
        return {"settings": None, "plan": None}
    goal = row["goal_variant_id"]
    return engine.to_json({
        "settings": {
            "goal_variant_id": goal,
            "goal": kb().variants[goal].name if goal in kb().variants else goal,
            "guidance_goal": row.get("guidance_goal"),
            "target_date": row["hard_date"],
            "mode": row["mode"],
            "hours": dict(zip(tools.DAYS, [round(m / 60, 2) for m in row["weekday_minutes"]])),
            "include_semester": row["include_semester"],
            "breaks": row["breaks"],
            "elective_choices": row["elective_choices"],
        },
        "plan": {"version": cur["version"], "reason": cur["reason"], **engine.plan_summary(cur["plan"])} if cur else None,
    })


class SettingsChange(BaseModel):
    tool: Literal["set_hours", "change_deadline"]
    args: dict[str, Any]


@router.post("/students/{student_id}/settings/propose")
def propose_settings(student_id: int, body: SettingsChange, admin: Admin, db: Db) -> dict[str, Any]:
    """Offer the student a change of study hours or target date. Nothing changes until they accept the preview in their
    bell; the offer is logged as a change."""
    _student(db, student_id)
    with db.transaction():
        try:
            made = tools.propose(db, student_id, body.tool, body.args)
        except tools.ToolError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
        pid = made["proposal_id"]
        if made["status"] == "pending":
            db.execute(
                "INSERT INTO buddy_notifications (user_id, family, kind, trigger_key, body, chips, proposal_id) VALUES (%s, 'data', 'suggestion', %s, %s, '[]', %s) "
                "ON CONFLICT (user_id, trigger_key) DO NOTHING",
                (student_id, f"data:{pid}", f"Your admin suggested a change to your plan: {made['this_card_contains_only']}. Have a look and apply it, or keep your plan.", pid),
            )
        db.execute(
            "INSERT INTO data_changes (entity, entity_id, student_id, op, after, source, actor_id, reason, status, result, processed_at) "
            "VALUES ('learner_settings', %s, %s, 'update', %s, 'admin_api', %s, nullif(current_setting('kibo.reason', true), ''), 'done', %s, now())",
            (str(student_id), student_id, Jsonb({"proposed": body.tool, "args": body.args}), admin["id"], Jsonb({"plan": "update offered" if made["status"] == "pending" else "no longer fits", "proposal_id": pid})),
        )
        db.execute("UPDATE users SET data_version = data_version + 1 WHERE id = %s", (student_id,))
    return engine.to_json({"proposal_id": pid, "status": made["status"], "label": made["this_card_contains_only"], "note": made.get("note"), "alternatives": made.get("alternatives")})


# ---------------------------------------------------------------- the change log


def _change(r: dict[str, Any], names: dict[int, str]) -> dict[str, Any]:
    return {
        "id": r["id"], "entity": r["entity"], "entity_id": r["entity_id"], "op": r["op"], "student_id": r["student_id"], "student": names.get(r["student_id"]) if r["student_id"] else None,
        "summary": reprocess.describe(r), "before": r["before"], "after": r["after"], "source": r["source"], "actor": names.get(r["actor_id"]) if r["actor_id"] else None,
        "reason": r["reason"], "status": r["status"], "attempts": r["attempts"], "result": r["result"], "error": r["error"], "created_at": r["created_at"], "processed_at": r["processed_at"],
    }


@router.get("/changes")
def changes(
    db: Db,
    student_id: int | None = None,
    entity: str | None = None,
    status_: Annotated[str | None, Query(alias="status")] = None,
    source: str | None = None,
    before: int | None = None,
    limit: int = Query(default=100, ge=1, le=500),
) -> dict[str, Any]:
    """Every recorded change, newest first, with what re-processing did. `before`: an id, for the next page."""
    where, args = ["TRUE"], []
    for col, val in (("student_id", student_id), ("entity", entity), ("status", status_), ("source", source)):
        if val is not None:
            where.append(f"{col} = %s")
            args.append(val)
    if before is not None:
        where.append("id < %s")
        args.append(before)
    rows = db.execute(f"SELECT * FROM data_changes WHERE {' AND '.join(where)} ORDER BY id DESC LIMIT %s", (*args, limit)).fetchall()  # noqa: S608 - fixed column names
    ids = {r["student_id"] for r in rows if r["student_id"]} | {r["actor_id"] for r in rows if r["actor_id"]}
    names = {u["id"]: u["name"] for u in db.execute("SELECT id, name FROM users WHERE id = ANY(%s)", (list(ids),)).fetchall()} if ids else {}
    counts = {r["status"]: r["n"] for r in db.execute("SELECT status, count(*) AS n FROM data_changes GROUP BY status").fetchall()}
    gen = db.execute("SELECT generation, changed_at FROM catalogue_meta WHERE id = 1").fetchone()
    return engine.to_json({
        "changes": [_change(r, names) for r in rows],
        "counts": counts,
        "catalogue": {"generation": gen["generation"], "changed_at": gen["changed_at"], "served": kb().generation},
        "next": rows[-1]["id"] if len(rows) == limit else None,
    })


@router.post("/changes/{change_id}/retry")
def retry(change_id: int, db: Db) -> dict[str, Any]:
    """Run a failed change's re-processing again, now."""
    with db.transaction():
        row = db.execute("UPDATE data_changes SET status = 'pending', error = NULL WHERE id = %s AND status = 'failed' RETURNING id", (change_id,)).fetchone()
        if row is None:
            raise HTTPException(status.HTTP_409_CONFLICT, "Only a failed change can be retried")
    out = reprocess.drain()
    r = db.execute("SELECT * FROM data_changes WHERE id = %s", (change_id,)).fetchone()
    names = {u["id"]: u["name"] for u in db.execute("SELECT id, name FROM users WHERE id = ANY(%s)", ([x for x in (r["student_id"], r["actor_id"]) if x],)).fetchall()}
    return engine.to_json({"processed": out, "change": _change(r, names)})
