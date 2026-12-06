"""The skill check: a short multiple-choice check that adapts by topic (docs/personalisation, "The skill check").

For each skill of the goal, the topics the goal needs are taken in teaching order. Where the check starts
depends on what the student said: "On my own" starts at the middle topic, "Can teach others" at the last,
anything lower at the first. A skill left at "Not sure" uses the overall level the same way. Up to three
questions per topic: three correct is a pass, and the first wrong answer that takes the estimate under 0.40
ends the topic. A pass moves halfway toward the last topic, a miss halfway back toward the first. The skills
take turns, most necessary first, so 24 questions reach as many skills as possible.

The questions come from a shuffle seeded per student: two students get different questions, and a retake
never repeats one, because only questions the student has never met are asked.

Every answer is saved like any other (api/answers.py). A pass makes the topic provisional in the roadmap: its
first module is skipped and the rest stay to confirm it. Nothing is written to the roadmap here.

State lives in learner_settings.onboarding_draft["diagnostic"], so a refresh resumes it.
"""

from __future__ import annotations

import random
from datetime import date
from typing import Any

from api.roadmap.build import goal_items
from api.roadmap.coverage import owned_modules
from api.roadmap.evidence import LOW, MIN_ANSWERS, bkt_soft, guess_slip
from api.roadmap.state import State, build_state

from api import answers, bank, engine
from api.engine import Conn, kb
from api.mastery import needed_topics

MAX_QUESTIONS = 24
TOPICS_PER_SKILL = {"MUST": 3, "SHOULD": 2, "COULD": 1}
PER_TOPIC = MIN_ANSWERS  # three correct is a pass
MAX_RUSHED = 3  # quick answers replaced on one topic before the check moves on
LEVELS = ["Not explored", "Just starting", "With a guide", "On my own", "Can teach others"]
TIER = {"beginner": 0, "intermediate": 1, "advanced": 2}


def _state(db: Conn, user_id: int) -> State:
    """What the student has shown so far. The check runs before the roadmap exists, so there may be no goal date yet."""
    profile = engine.academic_profile(db, user_id) or {}
    return build_state(kb(), profile, engine.events(db, user_id))


def _pool(user_id: int, topic_id: str, met: set[str]) -> list[bank.Question]:
    """The topic's questions this student has not met, in this student's own order."""
    pool = [q for q in bank.topic_questions(topic_id, "mcq") if q.id not in met]
    random.Random(f"{user_id}:{topic_id}").shuffle(pool)
    return pool


def _start(n: int, confidence: int | None, overall: str | None) -> tuple[int, str]:
    """Where a skill's check starts among its n topics, and what decided it."""
    if confidence is not None and confidence >= 0:
        tier, why = (0 if confidence <= 2 else 1 if confidence == 3 else 2), f"you said “{LEVELS[confidence]}”"
    elif overall in TIER:
        tier, why = TIER[overall], f"your overall level ({overall})"
    else:
        tier, why = 0, "no rating"
    return [0, n // 2, n - 1][tier], why


def plan_skills(db: Conn, user_id: int, variant_id: str) -> list[dict[str, Any]]:
    """Each goal skill with the topics the check can test, and where it starts."""
    s = engine.settings_row(db, user_id)
    confidence = s.get("skill_confidence") or {}
    state = _state(db, user_id)
    met = answers.met(db, user_id)
    required = needed_topics(variant_id)
    variant = kb().variants[variant_id]
    out = []
    for gs in sorted(variant.skills.values(), key=lambda g: (-g.necessity, g.skill_id)):
        topics = []
        for t in sorted((t for t in kb().topics.values() if t.skill_id == gs.skill_id), key=lambda t: t.order):
            ts = state.topics.get(t.topic_id)
            if t.topic_id not in required:
                continue
            if ts is not None and (ts.status == "mastered" or ts.check_passed):
                continue  # already mastered, or already passed in an earlier check
            if len(_pool(user_id, t.topic_id, met)) < PER_TOPIC:
                continue
            topics.append({"topic_id": t.topic_id, "name": t.name, "level": required[t.topic_id], "p": round(ts.estimate, 4) if ts else None, "prior": ts.prior if ts else None})
        if not topics:
            continue
        said = confidence.get(gs.skill_id)
        start, why = _start(len(topics), said, s.get("overall_level"))
        out.append(
            {
                "skill_id": gs.skill_id,
                "name": kb().skills.get(gs.skill_id, gs.skill_id),
                "importance": gs.importance,
                "topics": topics,
                "said": said,
                "start": start,
                "start_why": why,
                "budget": TOPICS_PER_SKILL.get(gs.importance, 1),
                "lo": 0,
                "hi": len(topics) - 1,
                "cur": start,
                "tested": [],
            }
        )
    return out


def start(db: Conn, user_id: int) -> dict[str, Any]:
    s = engine.settings_row(db, user_id)
    previous = load(db, user_id) or {}
    skills = plan_skills(db, user_id, s["goal_variant_id"])
    diag = {
        "v": 2,
        "variant_id": s["goal_variant_id"],
        "skills": skills,
        "turn": 0,
        "asked": [],
        "skipped": [],
        "pending": None,
        "results": {},
        "finished": not skills,
        "scored": not skills,
        "attempt": int(previous.get("attempt", 0)) + 1 if previous.get("finished") else int(previous.get("attempt", 1)),
        "started_at": engine.engine_now(db, user_id),
    }
    _save(db, user_id, diag)
    return diag


def apply_ratings(db: Conn, user_id: int) -> bool:
    """The student changed a rating (or their overall level) while a check is running. A skill the check has
    not asked about yet starts from the topic the new rating points to. A skill with an answer already keeps
    its course: those answers stand. Returns True when anything moved."""
    diag = load(db, user_id)
    if not is_current(diag) or diag.get("finished"):
        return False
    s = engine.settings_row(db, user_id)
    confidence = s.get("skill_confidence") or {}
    pending = bank.get(diag["pending"]) if diag.get("pending") else None
    moved = False
    for sk in diag["skills"]:
        touched = sk["tested"] or any(r["asked"] or r["rushed"] for t in sk["topics"] if (r := diag["results"].get(t["topic_id"])))
        if touched:
            continue
        said = confidence.get(sk["skill_id"])
        start, why = _start(len(sk["topics"]), said, s.get("overall_level"))
        if (said, start, why) == (sk["said"], sk["start"], sk["start_why"]):
            continue
        sk.update({"said": said, "start": start, "start_why": why, "cur": start, "lo": 0, "hi": len(sk["topics"]) - 1})
        if pending is not None and pending.skill_id == sk["skill_id"]:
            diag["pending"] = None  # the question on screen was for the old starting topic
        moved = True
    if moved:
        _save(db, user_id, diag)
    return moved


def _save(db: Conn, user_id: int, diag: dict[str, Any]) -> None:
    draft = dict(engine.settings_row(db, user_id)["onboarding_draft"] or {})
    draft["diagnostic"] = diag
    engine.update_settings(db, user_id, onboarding_draft=draft)


def load(db: Conn, user_id: int) -> dict[str, Any] | None:
    return (engine.settings_row(db, user_id)["onboarding_draft"] or {}).get("diagnostic")


def is_current(diag: dict[str, Any] | None) -> bool:
    """False for a check saved before the check adapted by topic: it is started again."""
    return bool(diag) and diag.get("v") == 2


def _current(diag: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]] | None:
    """The skill whose turn it is and the topic it is on. Skills take turns; a topic is finished first."""
    skills = diag["skills"]
    for step in range(len(skills)):
        sk = skills[(diag["turn"] + step) % len(skills)]
        if sk["cur"] is not None:
            diag["turn"] = (diag["turn"] + step) % len(skills)
            return sk, sk["topics"][sk["cur"]]
    return None


def _result(diag: dict[str, Any], topic: dict[str, Any]) -> dict[str, Any]:
    return diag["results"].setdefault(topic["topic_id"], {"asked": 0, "correct": 0, "questions": [], "rushed": 0, "p": topic.get("p") or topic.get("prior") or 0.20, "outcome": None})


def _close_topic(diag: dict[str, Any], sk: dict[str, Any], passed: bool) -> None:
    """Record the topic as done and move this skill: up after a pass, back after a miss. Then the next skill's turn."""
    i = sk["cur"]
    sk["tested"].append(i)
    if passed:
        sk["lo"] = i + 1
    else:
        sk["hi"] = i - 1
    if len(sk["tested"]) >= sk["budget"] or sk["lo"] > sk["hi"]:
        sk["cur"] = None
    else:
        sk["cur"] = (sk["lo"] + sk["hi"] + 1) // 2 if passed else (sk["lo"] + sk["hi"]) // 2
    diag["turn"] = (diag["turn"] + 1) % len(diag["skills"])


def next_question(db: Conn, user_id: int, diag: dict[str, Any]) -> bank.Question | None:
    """The next question to show, or None when the check is over. Same question until answered."""
    if diag.get("finished") or len(diag["asked"]) >= MAX_QUESTIONS:
        return None
    pending = diag.get("pending")
    if pending:
        q = bank.get(pending)
        if q is not None:
            return q
    met = answers.met(db, user_id) | set(diag["skipped"])
    while True:
        cur = _current(diag)
        if cur is None:
            return None
        sk, topic = cur
        pool = _pool(user_id, topic["topic_id"], met)
        if pool:
            diag["pending"] = pool[0].id
            return pool[0]
        _result(diag, topic)["outcome"] = _result(diag, topic)["outcome"] or "untested"
        _close_topic(diag, sk, False)  # no question left for this topic: leave it untested


def answer(db: Conn, user_id: int, diag: dict[str, Any], question_id: str, option_id: str, response_ms: int | None) -> dict[str, Any]:
    q = bank.get(question_id)
    if q is None or diag.get("pending") != question_id:
        raise ValueError("not the current question")
    cur = _current(diag)
    assert cur is not None
    sk, topic = cur
    graded = answers.save_mcq(db, user_id, q, option_id, "diagnostic", engine.engine_now(db, user_id), response_ms)
    diag["pending"] = None
    r = _result(diag, topic)
    if not graded["counted"]:
        # too quick to be an answer: another question on the same topic, a few times at most
        diag["skipped"].append(q.id)
        r["rushed"] += 1
        if r["rushed"] >= MAX_RUSHED:
            r["outcome"] = "untested"
            _close_topic(diag, sk, False)
    else:
        r["asked"] += 1
        r["correct"] += int(graded["correct"])
        r["questions"].append(q.id)
        # the item's own guess and slip, as mastery uses them (B22: one guess rate of 0.25 for every item)
        g, sl = guess_slip(q.kind, q.level, q.cognitive_action)
        r["p"] = round(bkt_soft(r["p"], 1.0 if graded["correct"] else 0.0, g, sl), 4)
        diag["asked"].append(q.id)
        if r["correct"] >= PER_TOPIC:
            r["outcome"] = "pass"
        elif r["asked"] >= PER_TOPIC or (not graded["correct"] and r["p"] < LOW):
            r["outcome"] = "miss"
        if r["outcome"]:
            _close_topic(diag, sk, r["outcome"] == "pass")
    if _current(diag) is None or len(diag["asked"]) >= MAX_QUESTIONS:
        finish(db, user_id, diag)
    _save(db, user_id, diag)
    return graded


def finish(db: Conn, user_id: int, diag: dict[str, Any]) -> None:
    """Close the check. One `score` row per tested topic goes to the history; the answers are already saved."""
    if diag.get("finished") and diag.get("scored"):
        return
    diag["finished"] = True
    diag["pending"] = None
    diag["finished_at"] = engine.engine_now(db, user_id)
    for topic_id, r in diag["results"].items():
        if r["asked"]:
            engine.add_event(db, user_id, "score", {"topic_id": topic_id, "score": round(r["correct"] / r["asked"], 3), "source": "diagnostic"}, "diagnostic")
    diag["scored"] = True


def _rows(diag: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for sk in diag["skills"]:
        for i in sk["tested"] + ([sk["cur"]] if sk["cur"] is not None else []):
            t = sk["topics"][i]
            r = diag["results"].get(t["topic_id"])
            if r:
                out.append({"skill_id": sk["skill_id"], "topic_id": t["topic_id"], "name": t["name"], "level": t["level"], "asked": r["asked"], "correct": r["correct"], "outcome": r["outcome"], "stopped": r["outcome"] == "miss"})
    return out


def progress(diag: dict[str, Any]) -> dict[str, Any]:
    cur = None if diag.get("finished") else _current(diag)
    asked = len(diag["asked"])
    # an estimate for "question 5 of about N": two questions for each topic still to probe
    left = sum(min(sk["budget"] - len(sk["tested"]), sk["hi"] - sk["lo"] + 1) for sk in diag["skills"] if sk["cur"] is not None)
    return {
        "asked": asked,
        "max": min(MAX_QUESTIONS, max(asked + 1, asked + 2 * left)),
        "topic": {"skill_id": cur[0]["skill_id"], "skill": cur[0]["name"], **{k: cur[1][k] for k in ("topic_id", "name", "level")}} if cur else None,
        "finished": diag.get("finished", False),
        "attempt": diag.get("attempt", 1),
        "results": _rows(diag),
    }


def _missed(q: bank.Question | None, chosen: str | None) -> dict[str, str] | None:
    """One question the student got wrong, for the results screen: what it asked, what they chose, the answer."""
    if q is None:
        return None
    text = {o["id"]: o["text"] for o in q.options}
    first = bank.statement(q).split("\n\n")[0].replace("**", "").replace("`", "").strip()
    return {
        "question_id": q.id,
        "prompt": first if len(first) <= 180 else first[:177].rstrip() + "…",
        "chosen": "I’m not sure yet" if chosen == answers.NOT_SURE else text.get(chosen or "", chosen or ""),
        "answer": text.get(q.answer or "", q.answer or ""),
        "why": q.explanation or "",
    }


def summary(db: Conn, user_id: int, diag: dict[str, Any] | None) -> dict[str, Any]:
    """For the results screen, per goal skill: what the student said, what the check found, and what the
    roadmap does about it. Works before any check too: grades alone can make a topic provisional."""
    s = engine.settings_row(db, user_id)
    variant_id = s["goal_variant_id"]
    variant = kb().variants[variant_id]
    required = needed_topics(variant_id)
    confidence = s.get("skill_confidence") or {}
    state = _state(db, user_id)
    planned = {sk["skill_id"]: sk for sk in (diag or {}).get("skills", [])} if is_current(diag) else {}
    results = (diag or {}).get("results", {}) if is_current(diag) else {}
    # what the roadmap would hold right now: a module counts as skipped only if the engine really leaves it out
    profile = engine.academic_profile(db, user_id) or {}
    # what a course teaches before the goal's date is left to the course, with college courses on or off
    hard = s.get("hard_date")
    hard = date.fromisoformat(hard) if isinstance(hard, str) else hard
    booked = owned_modules(kb(), profile, engine.today_for(db, user_id), hard) if profile and hard else {}
    in_plan = {it.module_id for it in goal_items(kb(), variant, state, booked)[0]}
    # what the student chose for each question of the check, so the wrong ones can be shown with the right answer
    given = {
        r["question_id"]: r
        for r in db.execute("SELECT DISTINCT ON (question_id) question_id, answer, correct FROM live_attempts WHERE user_id = %s AND context = 'diagnostic' ORDER BY question_id, id", (user_id,)).fetchall()
    }
    skills = []
    for gs in sorted(variant.skills.values(), key=lambda g: (-g.necessity, g.skill_id)):
        sk = planned.get(gs.skill_id)
        tested, skipped, kept, starts = [], [], 0, []
        for t in sorted((t for t in kb().topics.values() if t.skill_id == gs.skill_id), key=lambda t: t.order):
            req = required.get(t.topic_id, 0)
            needed = [m for m in kb().chain.get(t.topic_id, []) if m.level <= req]
            if not needed:
                continue
            r = results.get(t.topic_id)
            status = state.status(t.topic_id)
            if r and r["asked"]:
                wrong = [_missed(bank.get(qid), given[qid]["answer"]) for qid in r["questions"] if qid in given and not given[qid]["correct"]]
                tested.append({"topic_id": t.topic_id, "name": t.name, "asked": r["asked"], "correct": r["correct"], "outcome": r["outcome"], "state": status, "reason": state.why(t.topic_id), "missed": [w for w in wrong if w]})
            ts = state.topics.get(t.topic_id)
            if t.topic_id in state.skip_first and needed[0].module_id not in in_plan and state.level(t.topic_id) < needed[0].level:
                skipped.append({"topic": t.name, "module": needed[0].title, "minutes": needed[0].minutes, "basis": ts.basis or ts.status})
                kept += sum(1 for m in needed[1:] if m.module_id in in_plan)
            elif status == "mastered":
                gone = [m for m in needed if m.level <= state.level(t.topic_id) and m.module_id not in in_plan and m.module_id not in state.finished_at]
                skipped += [{"topic": t.name, "module": m.title, "minutes": m.minutes, "basis": "mastered"} for m in gone]
            elif r and r["outcome"] == "miss":
                starts.append(t.name)
        said = confidence.get(gs.skill_id)
        passed = sum(1 for x in tested if x["outcome"] == "pass")
        missed = sum(1 for x in tested if x["outcome"] == "miss")
        open_ = sum(1 for x in tested if x["outcome"] is None)  # the check was left in the middle of this topic
        if not tested:
            found = "not checked"
        elif sk is not None and said is not None and said >= 3 and results.get(sk["topics"][sk["start"]]["topic_id"], {}).get("outcome") == "miss":
            found = "below what you said"
        elif said is not None and 0 <= said <= 2 and passed and not missed:
            found = "ahead of what you said"
        elif passed and not missed:
            found = "a strong start"
        elif passed:
            found = "partly there"
        elif missed:
            found = "not passed yet, so nothing is skipped"
        else:
            found = "not finished" if open_ else "not checked"
        skills.append(
            {
                "skill_id": gs.skill_id,
                "name": kb().skills.get(gs.skill_id, gs.skill_id),
                "importance": gs.importance,
                "said": said,
                "said_label": "No rating" if said is None else "Not sure" if said < 0 else LEVELS[said],
                "started_at": sk["topics"][sk["start"]]["name"] if sk else None,
                "start_why": sk["start_why"] if sk else None,
                "tested": tested,
                "found": found,
                "skipped": skipped,
                "skipped_minutes": sum(x["minutes"] for x in skipped),
                "kept_to_confirm": kept,
                "starts_from_basics": starts,
            }
        )
    asked = sum(t["asked"] for x in skills for t in x["tested"])
    every = [k for x in skills for k in x["skipped"]]
    from_grades = [k for k in every if k["basis"] == "grade"]
    running = is_current(diag) and not diag.get("finished")
    return {
        "taken": is_current(diag) and bool(asked),
        "finished": bool(diag and diag.get("finished")),
        # a check left early: how many of its skills still have a topic to ask about
        "skills_left": sum(1 for sk in diag["skills"] if sk["cur"] is not None) if running else 0,
        "skills_total": len(diag["skills"]) if is_current(diag) else 0,
        "topics_open": sum(1 for x in skills for t in x["tested"] if t["outcome"] is None),
        # what is skipped because of a course grade is not a result of the check: the screen says which is which
        "skipped_by_grade": {"modules": len(from_grades), "minutes": sum(k["minutes"] for k in from_grades)},
        "skipped_by_check": {"modules": len(every) - len(from_grades), "minutes": sum(k["minutes"] for k in every) - sum(k["minutes"] for k in from_grades)},
        "attempt": (diag or {}).get("attempt", 0) if is_current(diag) else 0,
        "asked": asked,
        "correct": sum(t["correct"] for x in skills for t in x["tested"]),
        "topics_passed": sum(1 for x in skills for t in x["tested"] if t["outcome"] == "pass"),
        "topics_tested": sum(len(x["tested"]) for x in skills),
        "modules_skipped": sum(len(x["skipped"]) for x in skills),
        "minutes_skipped": sum(x["skipped_minutes"] for x in skills),
        "modules_to_confirm": sum(x["kept_to_confirm"] for x in skills),
        "skills": skills,
    }
