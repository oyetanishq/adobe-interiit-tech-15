"""Which answers count as evidence (docs/personalisation/README.md, "Which answers count").

Every answer is kept in `attempts`. Whether one counts is worked out on read, so the rule can change without
touching old rows:
- the first attempt at a question counts, once. Later attempts are practice.
- an answer given in under two seconds is a guess. "I'm not sure yet" is not: it always counts, as wrong.
- a question the student was shown as a worked example never counts.
- a run from the editor is never an answer, and a submission the grader could not grade is not one either.

The counted answers go to the roadmap engine as `answer` events, one each. Everything else stays visible to the
student as practice.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import psycopg
from psycopg.rows import DictRow
from psycopg.types.json import Jsonb

from api import bank

Conn = psycopg.Connection[DictRow]

MIN_RESPONSE_MS = 2000
NOT_SURE = "not_sure"
PASS_SCORE = 0.7  # a practical or a written answer is "correct" from 70% of its marks
WHY = {
    "repeat": "You have answered this question before, so this time is practice",
    "rushed": "Answered in under two seconds, so it is not counted",
    "example": "You saw this question as a worked example, so it is practice",
}


def _naive(t: datetime) -> datetime:
    return t.astimezone().replace(tzinfo=None) if t.tzinfo else t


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


def judge(kind: str, answer: str | None, response_ms: int | None, status: str, seen: bool, shown_as_example: bool) -> str | None:
    """Why an answer does not count, or None when it does."""
    if seen:
        return "repeat"
    if shown_as_example:
        return "example"
    if kind == "mcq" and answer != NOT_SURE and (status == "failed" or (response_ms is not None and response_ms < MIN_RESPONSE_MS)):
        return "rushed"
    return None


def all_answers(db: Conn, uid: int) -> list[dict[str, Any]]:
    """Every answer in the order given, each with `counted` and, when it is not, `why`."""
    rows = db.execute(
        "SELECT id, question_id, kind, topic_id, context, answer, correct, score, status, response_ms, at, created_at "
        "FROM attempts WHERE user_id = %s AND context <> 'run' AND status <> 'pending' ORDER BY id",
        (uid,),
    ).fetchall()
    shown = examples(db, uid)
    seen: set[str] = set()
    out = []
    for r in rows:
        if r["status"] == "failed" and r["kind"] != "mcq":
            continue  # the grader could not grade it: not an answer
        at = r["at"] or _naive(r["created_at"])
        example_at = shown.get(r["question_id"])
        why = judge(r["kind"], r["answer"], r["response_ms"], r["status"], r["question_id"] in seen, bool(example_at) and example_at <= at.isoformat())
        seen.add(r["question_id"])
        correct = bool(r["correct"]) if r["correct"] is not None else (r["score"] or 0) >= PASS_SCORE
        out.append({"id": r["id"], "question_id": r["question_id"], "topic_id": r["topic_id"], "kind": r["kind"], "context": r["context"], "correct": correct, "score": r["score"], "at": at, "counted": why is None, "why": why})
    return out


def events(db: Conn, uid: int) -> list[dict[str, Any]]:
    """The engine's view: one `answer` event per counted answer, and a `method` event per worked example
    (it is what gets a stuck topic moving again)."""
    out: list[dict[str, Any]] = [
        {"type": "answer", "at": a["at"].isoformat(), "seq": a["id"], "topic_id": a["topic_id"], "question_id": a["question_id"], "kind": a["kind"], "correct": a["correct"], "source": a["context"]}
        for a in all_answers(db, uid)
        if a["counted"]
    ]
    for topic_id, times in sorted(methods(db, uid).items()):
        out += [{"type": "method", "at": at, "topic_id": topic_id, "method": "worked example"} for at in times]
    return out


def met(db: Conn, uid: int) -> set[str]:
    """Questions the student has already met: answered (a run does not count) or shown as a worked example."""
    rows = db.execute("SELECT DISTINCT question_id FROM attempts WHERE user_id = %s AND context <> 'run'", (uid,)).fetchall()
    return {r["question_id"] for r in rows} | set(examples(db, uid))


def unseen_first(pool: list[bank.Question], seen: set[str]) -> list[bank.Question]:
    """Questions the student has not met come first, so their answers can count."""
    return sorted(pool, key=lambda q: (q.id in seen, q.id))


def verdict(db: Conn, uid: int, q: bank.Question, option_id: str | None, response_ms: int | None, at: str, status: str = "graded") -> str | None:
    """Would an answer to this question, given now, count? Called just before it is saved."""
    seen = db.execute("SELECT 1 FROM attempts WHERE user_id = %s AND question_id = %s AND context <> 'run' AND NOT (status = 'failed' AND kind <> 'mcq') LIMIT 1", (uid, q.id)).fetchone() is not None
    example_at = examples(db, uid).get(q.id)
    return judge(q.kind, option_id, response_ms, status, seen, bool(example_at) and example_at <= at)


def save_mcq(db: Conn, uid: int, q: bank.Question, option_id: str, context: str, at: str, response_ms: int | None = None) -> dict[str, Any]:
    """Grade and store one multiple-choice answer. Returns the grading with `counted` and `why`."""
    graded = bank.grade_mcq(q, option_id)
    why = verdict(db, uid, q, option_id, response_ms, at)
    db.execute(
        "INSERT INTO attempts (user_id, question_id, kind, topic_id, context, answer, correct, score, response_ms, at) VALUES (%s, %s, 'mcq', %s, %s, %s, %s, %s, %s, %s)",
        (uid, q.id, q.topic_id, context, option_id, graded["correct"], 1.0 if graded["correct"] else 0.0, response_ms, at),
    )
    return {**graded, "counted": why is None, "why": WHY.get(why or "")}


def save_written(db: Conn, uid: int, q: bank.Question, text: str, graded: dict[str, Any], at: str) -> None:
    db.execute(
        "INSERT INTO attempts (user_id, question_id, kind, topic_id, context, answer, correct, score, result, at) VALUES (%s, %s, 'written', %s, 'practice', %s, %s, %s, %s, %s)",
        (uid, q.id, q.topic_id, text, graded["score"] >= PASS_SCORE, graded["score"], Jsonb(graded), at),
    )
