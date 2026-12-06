"""Timed sets: the evidence for "ready for the goal" (docs/personalisation, "Ready for the goal").

A set is a few bank questions the student has never met, answered against the clock: a coding mock (three
tasks, 60 minutes, hidden tests), a mock-interview set (three written answers), a timed SQL set, a timed
mixed quiz across the goal's must-have skills, or a timed quiz across one skill. The answers are ordinary
attempts, saved by the usual routes; a set only records which questions, when it started and how long it runs.
What was answered inside the window is the set's result.

Each goal lists the sets it needs in GOAL_BARS. A grade is never goal evidence, and a set the bank cannot
build yet is shown as "evidence missing", never as "skill absent".
"""

from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone
from typing import Any

from psycopg.types.json import Jsonb

from api import answers, bank, engine
from api.engine import Conn, kb

GRACE_SECONDS = 15  # a submit sent as the clock runs out still counts

KINDS: dict[str, dict[str, Any]] = {
    "coding_mock": {"title": "Timed coding mock", "minutes": 60, "count": 3, "software": {"code"}, "bar": "2 of 3 tasks pass every hidden test"},
    "interview_set": {"title": "Mock-interview set", "minutes": 45, "count": 3, "software": {"manual"}, "bar": "3 of 4 on the rubric, on average"},
    "sql_set": {"title": "Timed SQL set", "minutes": 45, "count": 3, "software": {"sql"}, "bar": "70% of the marks"},
    "mixed_set": {"title": "Timed mixed set", "minutes": 15, "count": 12, "software": {"mcq"}, "bar": "70% correct"},
    "skill_quiz": {"title": "Timed skill quiz", "minutes": 12, "count": 10, "software": {"mcq"}, "bar": "70% correct"},
}
PASS = {"interview_set": 0.75, "sql_set": 0.70, "mixed_set": 0.70, "skill_quiz": 0.70}
SOLVED = 0.999  # a coding task counts as solved when every hidden test passes
MOCK_SOLVED = 2

# What each goal needs beyond its skills. `sets` of a kind must be passed `need` times;
# `tasks` are hands-on tasks of one software passed at the first full submit.
GOAL_BARS: dict[str, list[dict[str, Any]]] = {
    "sde_entry_level": [
        {"kind": "coding_mock", "need": 2, "label": "Two timed coding mocks passed"},
        {"kind": "interview_set", "need": 2, "label": "Two mock-interview sets passed"},
    ],
    "sde_backend": [
        {"kind": "coding_mock", "need": 2, "label": "Two timed coding mocks passed"},
        {"kind": "interview_set", "need": 2, "label": "Two mock-interview sets passed"},
        {"kind": "sql_set", "need": 1, "label": "A timed SQL set passed"},
    ],
    "chemical_core_graduate_trainee": [
        {"kind": "mixed_set", "need": 2, "label": "Two timed mixed sets passed"},
        {"tasks": "dwsim", "need": 2, "label": "Two DWSIM tasks passed"},
    ],
}
# a domain goal (docs/roadmap/domain-roadmaps.md) takes its domain's bars, whatever tracks it has
GOAL_BARS["sde"] = GOAL_BARS["sde_entry_level"]
GOAL_BARS["chemical"] = GOAL_BARS["chemical_core_graduate_trainee"]
DEFAULT_BARS = [{"kind": "mixed_set", "need": 2, "label": "Two timed mixed sets passed"}]


class SetError(ValueError):
    pass


# ---------------------------------------------------------------- choosing the questions


def _goal_topics(variant_id: str, must_only: bool = False) -> list[str]:
    from api.mastery import needed_topics

    v = kb().variants[variant_id]
    req = needed_topics(variant_id)
    topics = [t for t in kb().topics.values() if t.topic_id in req and (not must_only or v.skills[t.skill_id].importance == "MUST")]
    return [t.topic_id for t in sorted(topics, key=lambda t: (-v.skills[t.skill_id].necessity, t.skill_id, t.order))]


def _touched(db: Conn, uid: int) -> set[str]:
    """Every question the student has opened work on, runs included: a timed set uses none of them."""
    rows = db.execute("SELECT DISTINCT question_id FROM live_attempts WHERE user_id = %s", (uid,)).fetchall()
    return {r["question_id"] for r in rows} | set(answers.examples(db, uid))


def candidates(db: Conn, uid: int, kind: str, variant_id: str, skill_id: str | None = None) -> dict[str, list[bank.Question]]:
    """Unmet questions of the right format, per topic, for the topics this set draws on."""
    spec = KINDS[kind]
    topics = _topics(kind, variant_id, skill_id)
    used = _touched(db, uid)
    out: dict[str, list[bank.Question]] = {}
    for t in topics:
        qs = [q for q in bank.topic_questions(t) if q.software in spec["software"] and q.id not in used]
        if qs:
            out[t] = qs
    return out


def pick(db: Conn, uid: int, kind: str, variant_id: str, skill_id: str | None = None) -> list[bank.Question]:
    """The set's questions: spread over as many topics as possible, in this student's own order. The same
    student gets the same next set until they take it."""
    spec = KINDS[kind]
    pools = candidates(db, uid, kind, variant_id, skill_id)
    taken = db.execute("SELECT count(*) AS n FROM assessment_sets WHERE user_id = %s AND kind = %s AND ref = %s", (uid, kind, skill_id or variant_id)).fetchone()["n"]
    rng = random.Random(f"{uid}:{kind}:{skill_id or variant_id}:{taken}")
    topics = sorted(pools)
    rng.shuffle(topics)
    for t in topics:
        rng.shuffle(pools[t])
    picked: list[bank.Question] = []
    while len(picked) < spec["count"] and any(pools[t] for t in topics):
        for t in topics:
            if pools[t] and len(picked) < spec["count"]:
                picked.append(pools[t].pop())
    return picked


def _topics(kind: str, variant_id: str, skill_id: str | None) -> list[str]:
    if kind == "skill_quiz":
        return [t for t in _goal_topics(variant_id) if kb().topics[t].skill_id == skill_id]
    if kind == "interview_set":
        # explaining your work is asked of every role, whether or not the goal lists it as a skill
        return sorted(t for t in kb().topics if any(q.software == "manual" for q in bank.topic_questions(t)))
    return _goal_topics(variant_id, must_only=kind == "mixed_set")


def availability(db: Conn, uid: int, kind: str, variant_id: str, skill_id: str | None = None) -> dict[str, Any]:
    """Can a set of this kind be built for this student now? If not, why: the bank is too small, or used up."""
    spec = KINDS[kind]
    have = sum(len(v) for v in candidates(db, uid, kind, variant_id, skill_id).values())
    total = sum(1 for t in _topics(kind, variant_id, skill_id) for q in bank.topic_questions(t) if q.software in spec["software"])
    ok = have >= spec["count"]
    why = None
    if not ok:
        fmt = "questions" if "mcq" in spec["software"] else "tasks"
        why = f"The bank has {total} of these {fmt} for your goal; a set needs {spec['count']}" if total < spec["count"] else f"Only {have} {fmt} are left that you have not met; a set needs {spec['count']}"
    return {"kind": kind, "title": spec["title"], "minutes": spec["minutes"], "count": spec["count"], "bar": spec["bar"], "available": ok, "why_not": why}


# ---------------------------------------------------------------- running a set


def running(db: Conn, uid: int) -> dict[str, Any] | None:
    return db.execute("SELECT * FROM assessment_sets WHERE user_id = %s AND finished_at IS NULL ORDER BY id DESC LIMIT 1", (uid,)).fetchone()


def start(db: Conn, uid: int, kind: str, skill_id: str | None = None) -> dict[str, Any]:
    if kind not in KINDS:
        raise SetError("Unknown kind of set")
    variant_id = engine.settings_row(db, uid)["goal_variant_id"]
    if not variant_id:
        raise SetError("Choose a goal first")
    if kind == "skill_quiz" and skill_id not in kb().variants[variant_id].skills:
        raise SetError("That skill is not part of your goal")
    open_ = running(db, uid)
    if open_ is not None:
        view(db, uid, open_["id"])  # closes it if its time is up
        if running(db, uid) is not None:
            raise SetError("Finish the timed set you already started first")
    avail = availability(db, uid, kind, variant_id, skill_id)
    if not avail["available"]:
        raise SetError(avail["why_not"])
    questions = pick(db, uid, kind, variant_id, skill_id)
    row = db.execute(
        "INSERT INTO assessment_sets (user_id, kind, ref, questions, minutes, started_at) VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
        (uid, kind, skill_id or variant_id, Jsonb([q.id for q in questions]), KINDS[kind]["minutes"], engine.engine_now(db, uid)),
    ).fetchone()
    return view(db, uid, row["id"])


def _row(db: Conn, uid: int, set_id: int) -> dict[str, Any]:
    row = db.execute("SELECT * FROM assessment_sets WHERE id = %s AND user_id = %s", (set_id, uid)).fetchone()
    if row is None:
        raise LookupError("No such set")
    return row


def _deadline(row: dict[str, Any]) -> datetime:
    """When the set's clock stops: its time limit, or earlier when the student handed it in."""
    end = row["started_real"] + timedelta(minutes=row["minutes"]) + timedelta(seconds=GRACE_SECONDS)
    handed_in = (row["result"] or {}).get("handed_in")
    return min(end, datetime.fromisoformat(handed_in)) if handed_in else end


def _in_window(db: Conn, row: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """The answers given to the set's questions while its clock was running, per question, oldest first."""
    rows = db.execute(
        "SELECT * FROM live_attempts WHERE user_id = %s AND question_id = ANY(%s) AND context <> 'run' AND created_at >= %s AND created_at <= %s ORDER BY id",
        (row["user_id"], list(row["questions"]), row["started_real"], _deadline(row)),
    ).fetchall()
    out: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        out.setdefault(r["question_id"], []).append(r)
    return out


def score(kind: str, items: list[dict[str, Any]]) -> dict[str, Any]:
    """A set's result from its items (each with `score`, None when unanswered)."""
    marks = [i["score"] or 0.0 for i in items]
    mean = sum(marks) / len(marks) if marks else 0.0
    if kind == "coding_mock":
        solved = sum(1 for m in marks if m >= SOLVED)
        return {"score": round(mean, 3), "solved": solved, "passed": solved >= MOCK_SOLVED, "summary": f"{solved} of {len(marks)} tasks passed every hidden test"}
    return {"score": round(mean, 3), "passed": mean >= PASS[kind], "summary": f"{round(100 * mean)}% (needs {round(100 * PASS[kind])}%)"}


def _items(db: Conn, uid: int, row: dict[str, Any], resolve=None) -> tuple[list[dict[str, Any]], bool]:
    """Each question of a running set with what was answered so far, and whether a task is still being graded."""
    mcq = "mcq" in KINDS[row["kind"]]["software"]
    given = _in_window(db, row)
    items, pending = [], False
    for qid in row["questions"]:
        q = bank.get(qid)
        tries = given.get(qid, [])
        if resolve is not None:
            tries = [resolve(db, uid, a) if a["status"] == "pending" else a for a in tries]
        graded = [a for a in tries if a["status"] == "graded"]
        waiting = any(a["status"] == "pending" for a in tries)
        pending |= waiting
        # a quiz answer is the first one given; a task may be submitted again inside the window, the best one stands
        best = (graded[0]["score"] if mcq else max((a["score"] or 0.0) for a in graded)) if graded else None
        items.append(
            {
                "question_id": qid,
                "title": q.title if q else qid,
                "topic": kb().topics[q.topic_id].name if q and q.topic_id in kb().topics else "",
                "kind": q.kind if q else "",
                "software": q.software if q else "",
                "status": "grading" if waiting and best is None else "answered" if best is not None else "open",
                "score": best,
                "chosen": graded[0]["answer"] if mcq and graded else None,
            }
        )
    return items, pending


def view(db: Conn, uid: int, set_id: int, resolve=None) -> dict[str, Any]:
    """The set as it stands. It closes when the time is up, when it is handed in, or when every item is
    answered and graded; from then on its result is fixed. `resolve` asks the grader about a pending
    submission and returns the updated attempt."""
    row = _row(db, uid, set_id)
    spec = KINDS[row["kind"]]
    mcq = "mcq" in spec["software"]
    done = row["finished_at"] is not None
    left, pending = 0, False
    if done:
        items = row["result"]["items"]
    else:
        handed_in = bool((row["result"] or {}).get("handed_in"))
        left = 0 if handed_in else max(0, int((_deadline(row) - datetime.now(timezone.utc)).total_seconds()) - GRACE_SECONDS)
        items, pending = _items(db, uid, row, resolve)
        if not pending and (left == 0 or all(i["score"] is not None for i in items)):
            result = {**score(row["kind"], items), "items": items}
            db.execute("UPDATE assessment_sets SET finished_at = %s, result = %s WHERE id = %s AND finished_at IS NULL", (engine.engine_now(db, uid), Jsonb(result), set_id))
            row = _row(db, uid, set_id)
            done, left = True, 0
    out = {
        "id": row["id"],
        "kind": row["kind"],
        "title": spec["title"],
        "bar": spec["bar"],
        "ref": row["ref"],
        # what the set is for, by name: a skill (a skill's timed quiz) or the goal
        "ref_name": kb().skills.get(row["ref"]) or getattr(kb().variants.get(row["ref"]), "name", row["ref"]),
        "minutes": row["minutes"],
        "started_at": row["started_at"].isoformat(),
        "seconds_left": left,
        "finished": done,
        "grading": pending,
        "result": {k: v for k, v in row["result"].items() if k != "items"} if done else None,
        # a quiz shows its marks only at the end
        "items": items if done or not mcq else [{**i, "score": None} for i in items],
        "questions": [bank.public(q) for q in map(bank.get, row["questions"]) if q is not None] if mcq and not done else [],
    }
    if done and mcq:
        out["review"] = [
            {"question_id": i["question_id"], "prompt": bank.public(q)["statement_md"] or q.title, "options": q.options, "chosen": i["chosen"], "answer": q.answer, "correct": bool(i["score"]), "why": q.explanation or ""}
            for i in items
            for q in [bank.get(i["question_id"])]
            if q is not None
        ]
    return out


def answer(db: Conn, uid: int, set_id: int, question_id: str, option_id: str, response_ms: int | None = None) -> dict[str, Any]:
    """One answer in a timed quiz. Nothing is revealed until the set is over. `response_ms`: the time from the
    question being shown to this answer, so a rushed guess does not count (answers.py)."""
    row = _row(db, uid, set_id)
    if "mcq" not in KINDS[row["kind"]]["software"]:
        raise SetError("This set is answered on each task's own page")
    if row["finished_at"] is not None or datetime.now(timezone.utc) > _deadline(row):
        raise SetError("The time for this set is up")
    if question_id not in row["questions"]:
        raise SetError("Not a question of this set")
    if question_id in _in_window(db, row):
        raise SetError("Already answered")
    q = bank.get(question_id)
    assert q is not None
    answers.save_mcq(db, uid, q, option_id, "checkpoint", engine.engine_now(db, uid), response_ms)
    return {"saved": True}


def finish(db: Conn, uid: int, set_id: int, resolve=None) -> dict[str, Any]:
    """Hand the set in early: whatever is unanswered counts as zero."""
    row = _row(db, uid, set_id)
    if row["finished_at"] is None and not (row["result"] or {}).get("handed_in"):
        # the clock stops now; a task still being graded is waited for, nothing sent later counts
        db.execute("UPDATE assessment_sets SET result = %s WHERE id = %s AND finished_at IS NULL", (Jsonb({"handed_in": datetime.now(timezone.utc).isoformat()}), set_id))
    return view(db, uid, set_id, resolve)


# ---------------------------------------------------------------- what the sets add up to


def finished_sets(db: Conn, uid: int) -> list[dict[str, Any]]:
    return db.execute("SELECT id, kind, ref, minutes, started_at, finished_at, result FROM assessment_sets WHERE user_id = %s AND finished_at IS NOT NULL ORDER BY id", (uid,)).fetchall()


def best(taken: list[dict[str, Any]], kind: str, ref: str) -> dict[str, Any] | None:
    mine = [s["result"] for s in taken if s["kind"] == kind and s["ref"] == ref and s["result"]]
    return max(mine, key=lambda r: (r["passed"], r["score"])) if mine else None


def goal_bars(db: Conn, uid: int, variant_id: str, every: list[dict[str, Any]], taken: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The goal's own evidence, one line each: passed, not yet, or evidence missing."""
    out = []
    for bar in GOAL_BARS.get(variant_id) or GOAL_BARS.get(variant_id.split(":")[0], DEFAULT_BARS):
        if "tasks" in bar:
            done = [a for a in every if a["counted"] and a["kind"] == "practical" and getattr(bank.get(a["question_id"]), "software", None) == bar["tasks"]]
            passed = sum(1 for a in done if a["correct"])
            out.append({"id": f"tasks:{bar['tasks']}", "label": bar["label"], "pass": passed >= bar["need"] if done else None, "detail": f"{passed} of {bar['need']} passed at the first full submit" if done else "no task submitted yet", "kind": None})
            continue
        kind = bar["kind"]
        mine = [s for s in taken if s["kind"] == kind and s["ref"] == variant_id and s["result"]]
        passed = sum(1 for s in mine if s["result"]["passed"])
        avail = availability(db, uid, kind, variant_id)
        spec = KINDS[kind]
        detail = f"{passed} of {bar['need']} passed" + (f"; {len(mine)} taken" if len(mine) > passed else "") + f". {spec['count']} {'questions' if 'mcq' in spec['software'] else 'tasks'} in {spec['minutes']} minutes; a pass is {spec['bar']}"
        if passed < bar["need"] and not avail["available"]:
            detail = f"Evidence missing: {avail['why_not']}"
        out.append({"id": f"set:{kind}", "label": bar["label"], "pass": passed >= bar["need"] if mine or avail["available"] else None, "detail": detail, "kind": kind, "available": avail["available"] and passed < bar["need"], "minutes": spec["minutes"]})
    return out
