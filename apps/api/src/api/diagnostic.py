"""The onboarding gap assessment: a short adaptive MCQ diagnostic.

For each goal skill, from the most necessary down, the foundation topics are tested in order. Two questions
per topic, a third when they split. The first weak topic stops that skill: the topics after it are left
untested (UNKNOWN), so the roadmap keeps them. A self-rating of "new" skips the skill entirely, and topics
already shown by a grade are not asked again. When it finishes, one `score` event per tested topic goes to
the engine, which then skips proven topics and puts reviews in front of weak ones.

State lives in learner_settings.onboarding_draft["diagnostic"], so a refresh resumes it.
"""

from __future__ import annotations

from typing import Any

from api.roadmap.state import build_state

from api import bank, engine
from api.engine import Conn, kb
from api.mastery import required_levels

MAX_QUESTIONS = 24
TOPICS_PER_SKILL = {"MUST": 3, "SHOULD": 2, "COULD": 1}
MIN_RESPONSE_MS = 2000  # faster answers are guesses (F-005): asked again with another question, not counted


def plan_topics(db: Conn, user_id: int, variant_id: str, self_rating: dict[str, str]) -> list[dict[str, Any]]:
    profile = engine.academic_profile(db, user_id) or {}
    state = build_state(kb(), {**profile, "grades": profile.get("grades", {})}, [])
    required = required_levels(variant_id)
    variant = kb().variants[variant_id]
    out = []
    budget = MAX_QUESTIONS
    for gs in sorted(variant.skills.values(), key=lambda g: (-g.necessity, g.skill_id)):
        if self_rating.get(gs.skill_id) == "new":
            continue
        topics = sorted((t for t in kb().topics.values() if t.skill_id == gs.skill_id), key=lambda t: t.order)
        picked = []
        for t in topics:
            req = required.get(t.topic_id, 0)
            if req <= 0 or state.level(t.topic_id) >= req:
                continue
            if len(bank.topic_questions(t.topic_id, "mcq")) < 3:
                continue
            picked.append({"skill_id": gs.skill_id, "topic_id": t.topic_id, "name": t.name, "level": req})
            if len(picked) >= TOPICS_PER_SKILL.get(gs.importance, 1):
                break
        for p in picked:
            if budget < 2:
                return out
            out.append(p)
            budget -= 2
    return out


def start(db: Conn, user_id: int) -> dict[str, Any]:
    s = engine.settings_row(db, user_id)
    topics = plan_topics(db, user_id, s["goal_variant_id"], s["self_rating"] or {})
    diag = {"topics": topics, "index": 0, "asked": [], "results": {}, "stopped_skills": [], "finished": not topics}
    _save(db, user_id, diag)
    return diag


def _save(db: Conn, user_id: int, diag: dict[str, Any]) -> None:
    draft = dict(engine.settings_row(db, user_id)["onboarding_draft"] or {})
    draft["diagnostic"] = diag
    engine.update_settings(db, user_id, onboarding_draft=draft)


def load(db: Conn, user_id: int) -> dict[str, Any] | None:
    return (engine.settings_row(db, user_id)["onboarding_draft"] or {}).get("diagnostic")


def _current(diag: dict[str, Any]) -> dict[str, Any] | None:
    while diag["index"] < len(diag["topics"]):
        t = diag["topics"][diag["index"]]
        if t["skill_id"] not in diag["stopped_skills"]:
            return t
        diag["index"] += 1
    return None


def _result(diag: dict[str, Any], topic_id: str) -> dict[str, Any]:
    return diag["results"].setdefault(topic_id, {"asked": 0, "correct": 0, "questions": []})


def next_question(diag: dict[str, Any]) -> dict[str, Any] | None:
    """The next question to show, or None when the diagnostic is over. Same question until answered."""
    t = _current(diag)
    if t is None or len(diag["asked"]) >= MAX_QUESTIONS:
        return None
    r = _result(diag, t["topic_id"])
    pending = diag.get("pending")
    if pending:
        q = bank.get(pending)
        if q is not None:
            return q
    used = set(r["questions"]) | set(diag.get("skipped", []))
    # spread the picks over the topic's questions, deterministic for a given position
    pool = [q for q in bank.topic_questions(t["topic_id"], "mcq") if q.id not in used]
    if not pool:
        return None
    q = pool[(len(diag["asked"]) * 7) % len(pool)]
    diag["pending"] = q.id
    return q


def progress(diag: dict[str, Any]) -> dict[str, Any]:
    t = _current(diag)
    return {
        "asked": len(diag["asked"]),
        "max": min(MAX_QUESTIONS, 3 * len(diag["topics"])),
        "topic": t,
        "finished": diag.get("finished", False),
        "results": [
            {**tp, **diag["results"].get(tp["topic_id"], {"asked": 0, "correct": 0}), "stopped": tp["skill_id"] in diag["stopped_skills"]}
            for tp in diag["topics"]
        ],
    }


def answer(db: Conn, user_id: int, diag: dict[str, Any], question_id: str, option_id: str, response_ms: int | None) -> dict[str, Any]:
    q = bank.get(question_id)
    if q is None or diag.get("pending") != question_id:
        raise ValueError("not the current question")
    t = _current(diag)
    assert t is not None
    graded = bank.grade_mcq(q, option_id)
    rushed = response_ms is not None and response_ms < MIN_RESPONSE_MS
    db.execute(
        "INSERT INTO attempts (user_id, question_id, kind, topic_id, context, answer, correct, score, status, response_ms) "
        "VALUES (%s, %s, 'mcq', %s, 'diagnostic', %s, %s, %s, %s, %s)",
        (user_id, q.id, q.topic_id, option_id, graded["correct"], 1.0 if graded["correct"] else 0.0, "failed" if rushed else "graded", response_ms),
    )
    diag["pending"] = None
    if rushed:
        diag.setdefault("skipped", []).append(q.id)
        _save(db, user_id, diag)
        return {**graded, "counted": False}

    r = _result(diag, t["topic_id"])
    r["asked"] += 1
    r["correct"] += int(graded["correct"])
    r["questions"].append(q.id)
    diag["asked"].append(q.id)
    split = r["asked"] == 2 and r["correct"] == 1
    if r["asked"] >= 3 or (r["asked"] == 2 and not split):
        score = r["correct"] / r["asked"]
        r["score"] = score
        if score < 0.5:
            diag["stopped_skills"].append(t["skill_id"])  # later topics of this skill stay untested
        diag["index"] += 1
    if _current(diag) is None or len(diag["asked"]) >= MAX_QUESTIONS:
        finish(db, user_id, diag)
    _save(db, user_id, diag)
    return {**graded, "counted": True}


def finish(db: Conn, user_id: int, diag: dict[str, Any]) -> None:
    if diag.get("finished") and diag.get("scored"):
        return
    diag["finished"] = True
    for tp in diag["topics"]:
        r = diag["results"].get(tp["topic_id"])
        if not r or not r["asked"]:
            continue
        score = r.get("score", r["correct"] / r["asked"])
        engine.add_event(
            db,
            user_id,
            "score",
            {"topic_id": tp["topic_id"], "level": tp["level"], "score": round(score, 3), "source": "diagnostic"},
            "diagnostic",
        )
    diag["scored"] = True
