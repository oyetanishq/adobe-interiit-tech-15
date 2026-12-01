"""Which answers count as evidence (docs/personalisation/README.md, "Which answers count").

Every answer is kept in `attempts`. Whether one counts is worked out on read, so the rule can change without
touching old rows:
- the first attempt at a question counts, once. Later attempts are practice.
- a multiple-choice answer given faster than it can be read is a guess (handoff threshold: two seconds, or a fifth of
  the question's median answer time once 30 students have answered it in time). "I'm not sure yet" is not a
  guess: it always counts, as wrong.
- a question the student was shown as a worked example never counts.
- a run from the editor is never an answer, and a submission the grader could not grade is not one either.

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

from api import bank

Conn = psycopg.Connection[DictRow]

MIN_RESPONSE_MS = 2000
# Strategy B11: once a question has RAPID_MIN_TIMINGS valid timed answers from different students, a guess is an
# answer under max(2 s, RAPID_SHARE x the question's median time). Until then 2 s. MCQ only.
RAPID_MIN_TIMINGS = 30
RAPID_SHARE = 0.2
MEDIAN_TTL_SECONDS = 300
_medians: dict[str, Any] = {"at": float("-inf"), "values": {}}
NOT_SURE = "not_sure"
PASS_SCORE = 0.7  # a practical or a written answer is "correct" from 70% of its marks
WHY = {
    "repeat": "You have answered this question before, so this time is practice",
    "rushed": "Answered too quickly to have read the question, so it is not counted",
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


def item_medians(db: Conn) -> dict[str, float]:
    """Median valid response time per question, for questions with at least RAPID_MIN_TIMINGS of them. A valid
    timing is a student's first timed answer to the question that was not itself a guess under the 2 s floor and
    not "I'm not sure yet". Kept for MEDIAN_TTL_SECONDS per process: one grouped query, not one per answer."""
    now = time.monotonic()
    if now - _medians["at"] < MEDIAN_TTL_SECONDS:
        return _medians["values"]
    rows = db.execute(
        "SELECT question_id, percentile_cont(0.5) WITHIN GROUP (ORDER BY response_ms) AS med FROM ("
        "  SELECT DISTINCT ON (user_id, question_id) question_id, response_ms FROM attempts"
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


def judge(kind: str, answer: str | None, response_ms: int | None, status: str, seen: bool, shown_as_example: bool, min_ms: int = MIN_RESPONSE_MS) -> str | None:
    """Why an answer does not count, or None when it does. `min_ms` is the question's rapid-guess threshold."""
    if seen:
        return "repeat"
    if shown_as_example:
        return "example"
    if kind == "mcq" and answer != NOT_SURE and (status == "failed" or (response_ms is not None and response_ms < min_ms)):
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
    medians = item_medians(db) if any(r["kind"] == "mcq" and r["response_ms"] is not None for r in rows) else {}
    seen: set[str] = set()
    out = []
    for r in rows:
        if r["status"] == "failed" and r["kind"] != "mcq":
            continue  # the grader could not grade it: not an answer
        at = r["at"] or _naive(r["created_at"])
        example_at = shown.get(r["question_id"])
        why = judge(r["kind"], r["answer"], r["response_ms"], r["status"], r["question_id"] in seen, bool(example_at) and example_at <= at.isoformat(), rapid_threshold(medians.get(r["question_id"])))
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
    min_ms = rapid_threshold(item_medians(db).get(q.id)) if q.kind == "mcq" and response_ms is not None else MIN_RESPONSE_MS
    return judge(q.kind, option_id, response_ms, status, seen, bool(example_at) and example_at <= at, min_ms)


def save_mcq(db: Conn, uid: int, q: bank.Question, option_id: str, context: str, at: str, response_ms: int | None = None) -> dict[str, Any]:
    """Grade and store one multiple-choice answer. Returns the grading with `counted` and `why`.
    `response_ms`: time from the question being shown to the answer, measured by the client (None: not timed)."""
    if response_ms is not None:
        response_ms = max(0, min(int(response_ms), 24 * 3600 * 1000))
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
