"""Semester courses alongside the goal: self-study progress, optional practice suggestions, and the
semester islands of the map.

Nothing here schedules work. The roadmap engine already places semester self-study blocks; this module
records which ones the student did, and suggests practice on the topics this term's courses teach. A
suggestion becomes planned work only through the usual preview card ("Add to my plan" -> add_test).
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from typing import Any

from api.roadmap.daycap import term_for
from api.roadmap.enrol import enrolment, semester_by_term
from api.roadmap.kb import Term

from api import bank, engine
from api.engine import Conn, kb
from api.mastery import band, student_state
from api.roadmap.evidence import P0, TopicState

QUIZ_MINUTES = 15


# ---------------------------------------------------------------- terms and courses


def terms_now_and_next(today: date) -> list[tuple[Term, bool]]:
    """The term containing today (or the next one between terms), then the one after it."""
    current = term_for(kb(), today)
    ahead = [t for t in kb().terms if t.teaching_start > today]
    out: list[tuple[Term, bool]] = []
    if current is not None:
        out.append((current, True))
    elif ahead:
        out.append((ahead.pop(0), True))
    if ahead:
        out.append((ahead[0], False))
    return out


def courses_in(db: Conn, uid: int, term: Term) -> tuple[int | None, list[dict[str, Any]]]:
    prof = engine.engine_profile(db, uid)
    today = engine.today_for(db, uid)
    sem = semester_by_term(kb(), prof, today).get(term.term_id)
    rows = enrolment(kb(), prof, today).get(term.term_id) or []
    out = []
    for cid, name, credits in rows:
        c = kb().courses.get(cid)
        kind = "open" if c is None or c.kind == "slot" else "elective" if c.kind == "option" else c.kind
        topics = [t for t in sorted(kb().course_topics.get(cid, {})) if t in kb().topics]
        out.append({"course_id": cid, "name": name.replace(" (not chosen yet)", ""), "credits": credits, "kind": kind, "chosen": "not chosen" not in name, "topics": topics})
    return sem, out


# ---------------------------------------------------------------- self-study blocks


def block_ids(day: dict[str, Any]) -> list[str | None]:
    """A stable id for each semester block of a day: date|course|n. None for other entries, and for a course's
    module (docs/roadmap/semester-and-roadmap.md): that is done like any module, by finishing it."""
    seen: dict[str, int] = defaultdict(int)
    out: list[str | None] = []
    for e in day["entries"]:
        if e["kind"] != "semester" or e.get("module_id"):
            out.append(None)
            continue
        key = e.get("course_id") or e.get("unit_id") or e["title"]
        seen[key] += 1
        out.append(f"{day['date']}|{key}|{seen[key]}")
    return out


def blocks_done(db: Conn, uid: int) -> dict[str, dict[str, Any]]:
    rows = db.execute("SELECT payload, at FROM learner_events WHERE user_id = %s AND type = 'course_block' ORDER BY id", (uid,)).fetchall()
    return {r["payload"]["block_id"]: {**r["payload"], "at": r["at"]} for r in rows}


def finished_ids(db: Conn, uid: int) -> set[str]:
    return {e.get("module_id") or e.get("task_id") or e.get("unit_id") or "" for e in engine.events(db, uid) if e["type"] == "finished"}


def course_progress(db: Conn, uid: int, plan: dict[str, Any], term: Term) -> dict[str, dict[str, Any]]:
    """Per course this term: study minutes planned, planned up to today, and done, in all and for each half
    (`halves`: before and after the mid-sem). A block is done when it is ticked, a course's module when it is finished."""
    done = blocks_done(db, uid)
    finished = finished_ids(db, uid)
    today = engine.today_for(db, uid).isoformat()
    lo, hi = term.teaching_start.isoformat(), term.end.isoformat()
    mid = term.midsem[0].isoformat()

    def fresh() -> dict[str, Any]:
        return {"planned": 0, "due": 0, "done": 0, "halves": {h: {"planned": 0, "due": 0, "done": 0, "modules": 0, "modules_done": 0} for h in ("before", "after")}}

    out: dict[str, dict[str, Any]] = defaultdict(fresh)
    counted: set[str] = set()
    for d in plan["days"]:
        if not lo <= d["date"] <= hi:
            continue
        for e, bid in zip(d["entries"], block_ids(d)):
            module = e.get("module_id") if e["kind"] == "semester" else None
            if (bid is None and module is None) or not e.get("course_id"):
                continue
            p = out[e["course_id"]]
            h = p["halves"]["before" if d["date"] < mid else "after"]
            is_done = bid in done if bid is not None else module in finished
            for x in (p, h):
                x["planned"] += e["minutes"]
                if d["date"] <= today:
                    x["due"] += e["minutes"]
                if is_done:
                    x["done"] += e["minutes"]
            if module is not None and module not in counted:
                counted.add(module)
                h["modules"] += 1
                h["modules_done"] += int(module in finished)
    return out


def course_study(db: Conn, uid: int, term: Term) -> dict[str, dict[str, Any]]:
    """Per course of `term`, what it teaches (roadmap/coverage.py), before and after the mid-sem: its modules, their
    minutes, how many are finished, and the day they are due by. Counted from the course, not the roadmap's days,
    which drop a finished module when they are rebuilt. A module two courses teach counts for the first."""
    from api.roadmap import coverage

    try:
        profile = engine.engine_profile(db, uid)
    except LookupError:
        return {}
    today = engine.today_for(db, uid)
    finished = finished_ids(db, uid)
    w = next((w for w in coverage.windows(kb(), profile, today) if w.term_id == term.term_id), None)
    if w is None:
        return {}
    due = {"before": (w.midsem[0] - timedelta(days=1)).isoformat(), "after": (w.endsem[0] - timedelta(days=1)).isoformat()}
    out: dict[str, dict[str, Any]] = {}
    for mid, bs in coverage.bookings(kb(), profile, today).items():
        b = bs[0]
        if b.term_id != term.term_id:
            continue
        halves = out.setdefault(b.course_id, {h: {"modules": 0, "done": 0, "minutes": 0, "done_minutes": 0, "due": due[h]} for h in coverage.HALVES})
        h = halves[b.half]
        minutes = kb().modules[mid].minutes
        h["modules"] += 1
        h["minutes"] += minutes
        if mid in finished:
            h["done"] += 1
            h["done_minutes"] += minutes
    return out


def mark_block(db: Conn, uid: int, block_id: str, done: bool) -> None:
    cur = engine.current_plan(db, uid)
    if cur is None:
        raise LookupError("no roadmap")
    for d in cur["plan"]["days"]:
        for e, bid in zip(d["entries"], block_ids(d)):
            if bid == block_id:
                if done:
                    if block_id not in blocks_done(db, uid):
                        engine.add_event(db, uid, "course_block", {"block_id": block_id, "course_id": e.get("course_id"), "minutes": e["minutes"], "date": d["date"]}, "student")
                else:
                    db.execute("DELETE FROM learner_events WHERE user_id = %s AND type = 'course_block' AND payload->>'block_id' = %s", (uid, block_id))
                return
    raise LookupError("no such block in the current roadmap")


# ---------------------------------------------------------------- practice suggestions


def _topic_state(db: Conn, uid: int) -> dict[str, TopicState]:
    """The mastery estimate per topic, from the counted answers: the same model the roadmap reads."""
    return {t: ts for t, ts in student_state(db, uid).topics.items() if ts.answers}


def _next_exam(term: Term, today: date) -> tuple[str, date] | None:
    for name, (a, b) in (("mid-sem", term.midsem), ("end-sem", term.endsem)):
        if b >= today:
            return name, a
    return None


def suggestions(db: Conn, uid: int, limit: int | None = None, term: Term | None = None) -> list[dict[str, Any]]:
    """Optional practice on this term's course topics, best first.

    Score = 0.5 x need (1 - mastery estimate; untested counts as low) + 0.3 x exam urgency (closer exam, higher)
          + 0.2 x staleness (days since last practised, capped at 14). Topics already READY are left out.
    """
    today = engine.today_for(db, uid)
    terms = terms_now_and_next(today)
    if not terms:
        return []
    term = term or terms[0][0]
    _, courses = courses_in(db, uid, term)
    state = _topic_state(db, uid)
    exam = _next_exam(term, today)
    days_to_exam = (exam[1] - today).days if exam else None
    urgency = 0.0 if days_to_exam is None else max(0.0, 1 - max(0, days_to_exam) / 30)
    out = []
    for c in courses:
        for t in c["topics"]:
            qs = bank.topic_questions(t, "mcq")
            if len(qs) < 3:
                continue
            st = state.get(t)
            p = st.estimate if st else None
            if band(st) == "READY" and not st.needs_refresh(today):
                continue
            last = st.last_at if st else None
            stale_days = 14 if last is None else max(0, min(14, (today - last.date()).days))
            score = 0.5 * (1 - (p if p is not None else P0)) + 0.3 * urgency + 0.2 * stale_days / 14
            why = []
            if exam and days_to_exam is not None and days_to_exam <= 30:
                why.append(f"{c['name']} {exam[0]} exams in {max(0, days_to_exam)} days" if days_to_exam > 0 else f"{c['name']} {exam[0]} exams are on")
            why.append("not practised yet" if st is None else "mastered, and its re-check is due" if band(st) == "READY" else f"estimate {p:.2f} after {st.answers} counted answers")
            if last is not None and stale_days >= 7:
                why.append(f"last practised {stale_days}+ days ago")
            out.append(
                {
                    "topic_id": t,
                    "topic": kb().topics[t].name,
                    "course_id": c["course_id"],
                    "course": c["name"],
                    "score": round(score, 3),
                    "why": "; ".join(why),
                    "questions": 5,
                    "minutes": QUIZ_MINUTES,
                    "mcq_count": len(qs),
                    "practicals": len(bank.topic_questions(t, "practical")),
                }
            )
    out.sort(key=lambda s: (-s["score"], s["topic_id"]))
    if limit is None:
        return out
    # more in the week before an exam
    n = limit + 1 if days_to_exam is not None and 0 <= days_to_exam <= 7 else limit
    return out[:n]


# ---------------------------------------------------------------- the semester islands


def island(db: Conn, uid: int, term: Term, current: bool) -> dict[str, Any]:
    """One term drawn like a roadmap: courses are the regions, topics inside them, stops are self-study
    and optional practice. Shaped like /plan/map so the same map code draws it."""
    cur = engine.current_plan(db, uid)
    assert cur is not None
    plan = cur["plan"]
    today = engine.today_for(db, uid)
    sem, courses = courses_in(db, uid, term)
    progress = course_progress(db, uid, plan, term)
    state = _topic_state(db, uid)
    ranked = {s["topic_id"]: s for s in suggestions(db, uid, term=term)}
    top = next(iter(ranked), None)

    order = 0
    rows: list[dict[str, Any]] = []
    kind_importance = {"core": "MUST", "elective": "SHOULD"}
    for c in courses:
        pr = progress.get(c["course_id"], {"planned": 0, "due": 0, "done": 0})
        # one "you are here" per island: the top practice suggestion. Self-study is done once every block is.
        study_status = "done" if pr["planned"] and pr["done"] >= pr["planned"] else "upcoming"
        topics: list[dict[str, Any]] = []
        order += 1
        topics.append(
            {
                "topic_id": f"{c['course_id'] or c['name']}::study",
                "name": "Self-study",
                "level": 1,
                "modules": [
                    {
                        "module_id": f"study::{c['course_id'] or c['name']}",
                        "kind": "study",
                        "title": f"{c['name']}: self-study",
                        "order": order,
                        "status": study_status,
                        "level": 1,
                        "minutes": max(pr["planned"], 1),
                        "first_day": term.teaching_start.isoformat(),
                        "last_day": term.end.isoformat(),
                        "facts": [
                            ["Course", f"{c['course_id'] or 'slot'} · {c['credits']} credits · {c['kind']}"],
                            ["Self-study", f"{_hm(pr['done'])} done of {_hm(pr['planned'])} planned" if pr["planned"] else "not in the roadmap (college courses are off, or the term is ahead)"],
                            ["Due so far", _hm(pr["due"])],
                        ],
                        "note": None if c["chosen"] else "Elective not chosen yet. Ask the buddy for the options.",
                    }
                ],
            }
        )
        if not c["topics"]:
            topics[0]["modules"][0]["note"] = (topics[0]["modules"][0]["note"] or "") + " No practice in the bank for this course yet."
        for t in c["topics"]:
            qs = len(bank.topic_questions(t, "mcq"))
            st = state.get(t)
            b = band(st)
            order += 1
            s = ranked.get(t)
            status = "done" if b == "READY" else ("current" if current and t == top else "upcoming")
            topics.append(
                {
                    "topic_id": f"{c['course_id']}::{t}",
                    "name": kb().topics[t].name,
                    "level": kb().topics[t].level,
                    "modules": [
                        {
                            "module_id": f"practice::{t}",
                            "kind": "practice",
                            "topic_ref": t,
                            "title": f"Practise: {kb().topics[t].name}",
                            "order": order,
                            "status": status,
                            "level": kb().topics[t].level,
                            "minutes": QUIZ_MINUTES,
                            "first_day": today.isoformat(),
                            "last_day": term.end.isoformat(),
                            "facts": [
                                ["Optional", "practice, not scheduled time"],
                                ["Questions", f"{qs} quiz questions" + (f", {len(bank.topic_questions(t, 'practical'))} hands-on" if bank.topic_questions(t, "practical") else "")],
                                ["Your estimate", f"{b.lower()}" + (f" (p={st.estimate:.2f}, {st.answers} counted answers)" if st else "")],
                            ],
                            "note": (f"Suggested: {s['why']}." if s else "Shown as ready: you have answered enough of these correctly.") if qs else "No quiz questions for this topic yet.",
                            "can_practise": qs >= 3,
                        }
                    ],
                }
            )
        rows.append(
            {
                "skill_id": c["course_id"] or c["name"],
                "name": c["name"],
                "importance": kind_importance.get(c["kind"], "COULD"),
                "required_level": 1,
                "topics": topics,
            }
        )
    exam_notes = [f"mid-sem {term.midsem[0].isoformat()} to {term.midsem[1].isoformat()}", f"end-sem {term.endsem[0].isoformat()} to {term.endsem[1].isoformat()}"]
    label = f"Semester {sem}" if sem else term.term_id
    return {
        "kind": "semester",
        "island_id": term.term_id,
        "label": label if current else f"{label} · next",
        "current": current,
        "version": cur["version"],
        "student_id": str(uid),
        "today": today.isoformat(),
        "hard_date": None,
        "finish_date": term.end.isoformat(),
        "exams": [{"what": "Mid-sem exams", "from": term.midsem[0].isoformat(), "to": term.midsem[1].isoformat()}, {"what": "End-sem exams", "from": term.endsem[0].isoformat(), "to": term.endsem[1].isoformat()}],
        "fingerprint": f"sem:{term.term_id}:{cur['version']}:{len(blocks_done(db, uid))}:{sum(s.answers for s in state.values())}",
        "goal": {
            "goal_id": term.term_id,
            "name": label,
            "description": f"{term.term_id} · " + " · ".join(exam_notes),
            "variant": {"variant_id": term.term_id, "name": term.term_id, "description": "College courses", "skills": rows},
        },
    }


def islands(db: Conn, uid: int) -> list[dict[str, Any]]:
    """The semester islands to draw: only when college courses are part of the roadmap."""
    if not engine.settings_row(db, uid)["include_semester"]:
        return []
    out = []
    for term, current in terms_now_and_next(engine.today_for(db, uid)):
        isl = island(db, uid, term, current)
        if isl["goal"]["variant"]["skills"]:
            out.append(isl)
    return out


def _hm(minutes: int) -> str:
    h, m = divmod(int(minutes), 60)
    return f"{h}h {m:02d}m" if h else f"{m}m"
