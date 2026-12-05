"""A student's guidance-only goal (docs/guidance-goals/README.md): the goal page, the buddy's view of it, and setting it.

Everything here is read from the knowledge base or computed; nothing is generated. A guidance goal has no roadmap:
what the buddy can check is the student's record (which related courses are still open), the tracked topics a skill
area shares with a domain (real mastery from counted answers), dated milestones and their sources. The rest is said
plainly in `cannot_verify`.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from api import engine
from api.engine import Conn, kb
from api.roadmap.guidance import GuidanceGoal, days_until, exam_breaks, is_guidance, next_milestone

# grades that do not pass a course (the catalogue's scale); anything else on record is a pass
FAILING = {"F", "FR", "I", "X", "W", ""}
DONE = ("mastered", "refresh")
SHOWN = ("provisional", "mastered", "refresh")


class GuidanceError(ValueError):
    """The request names no guidance goal; the message says why in plain words."""


def catalogue() -> list[dict[str, Any]]:
    """The guidance goals as onboarding and goal pickers show them."""
    return [
        {
            "goal_id": g.goal_id,
            "name": g.name,
            "family": g.family,
            "description": g.description,
            "hours_per_week": {"low": g.hours_low, "high": g.hours_high, "note": g.hours_note},
            "areas": len(g.skills),
            "tracked_areas": sum(1 for s in g.skills if s.tracked_topics),
            "can_verify": list(g.can_verify),
            "cannot_verify": list(g.cannot_verify),
            "tracked_companions": [{"variant_id": v, "name": kb().variants[v].name} for v in g.tracked_companions],
        }
        for g in kb().guidance.values()
    ]


def goal_of(db: Conn, uid: int) -> GuidanceGoal | None:
    gid = engine.settings_row(db, uid).get("guidance_goal")
    return kb().guidance.get(gid) if gid else None


def set_goal(db: Conn, uid: int, goal_id: str | None) -> GuidanceGoal | None:
    """Set or clear the student's guidance goal. It changes no roadmap, so it needs no preview card."""
    if goal_id and goal_id not in kb().guidance:
        raise GuidanceError("That isn't one of the goals we guide. Pick one from the list, or ask the buddy.")
    engine.update_settings(db, uid, guidance_goal=goal_id or None)
    return kb().guidance.get(goal_id) if goal_id else None


def _course_status(course_id: str, prof: dict[str, Any] | None) -> dict[str, Any]:
    """Whether a related course can still be taken, from the student's record and the catalogue alone."""
    k = kb()
    c = k.courses.get(course_id)
    if c is None:  # a minor's own course
        mc = k.minor_courses.get(course_id) or {}
        minor = next((m["name"] for m in k.minors if course_id in m.get("courses", [])), None)
        return {"status": "minor", "detail": f"Through the {minor}" if minor else "Through a minor", "semester": None, "name": mc.get("name", course_id)}
    out: dict[str, Any] = {"name": c.name, "semester": c.semester, "credits": c.credits}
    if prof is None:
        return {**out, "status": "unknown", "detail": "No academic record on file, so we can't check this"}
    if c.programme != prof["programme"]:
        return {**out, "status": "unverified", "detail": "Not in your programme's catalogue: we can't check whether you can take it"}
    grade = prof["grades"].get(course_id)
    if grade is not None and grade.upper() not in FAILING:
        return {**out, "status": "done", "detail": f"Done (grade {grade})"}
    sem = prof["semester"]
    chosen = {slot for slot, cid in prof["electives"].items() if cid == course_id}
    if chosen:
        return {**out, "status": "chosen", "detail": "Chosen for its slot"}
    if c.slots:  # an option of one or more elective slots
        open_slots = [
            s for s in c.slots
            if s in k.courses and k.courses[s].semester >= sem and s not in prof["electives"]
        ]
        if open_slots:
            first = min(open_slots, key=lambda s: k.courses[s].semester)
            return {**out, "status": "open", "semester": k.courses[first].semester, "detail": f"You can still pick it for {k.courses[first].name} (semester {k.courses[first].semester})"}
        return {**out, "status": "closed", "detail": "Its elective slots are already used or past"}
    if c.semester >= sem:
        return {**out, "status": "planned", "detail": f"Part of your programme in semester {c.semester}"}
    if grade is not None:
        return {**out, "status": "backlog", "detail": f"A backlog (grade {grade}): clearing it comes first"}
    return {**out, "status": "past", "detail": f"Was in semester {c.semester}"}


def _skills(goal: GuidanceGoal, state: Any | None) -> list[dict[str, Any]]:
    k = kb()
    out = []
    for s in goal.skills:
        row: dict[str, Any] = {"skill_id": s.skill_id, "name": s.name, "area": s.area, "note": s.note}
        if s.tracked_topics:
            topics = []
            for t in s.tracked_topics:
                st = state.status(t) if state is not None else "unknown"
                topics.append({"topic_id": t, "name": k.topics[t].name, "state": st})
            row["measured"] = True
            row["topics"] = topics
            row["shown"] = sum(1 for t in topics if t["state"] in SHOWN)
            row["mastered"] = sum(1 for t in topics if t["state"] in DONE)
        else:
            row["measured"] = False
        row["resources"] = [_resource(r) for r in k.guidance_resources.get(s.skill_id, [])]
        out.append(row)
    return out


def _resource(r: Any) -> dict[str, Any]:
    return {"name": r.name, "url": r.url, "kind": r.kind, "provider": r.provider, "source_id": r.source_id, "note": r.note}


def _milestone(m: Any, today: date) -> dict[str, Any]:
    return {
        "id": m.milestone_id,
        "name": m.name,
        "kind": m.kind,
        "start": m.start.isoformat() if m.start else None,
        "end": m.end.isoformat() if m.end else None,
        "window": m.window,
        "days_away": days_until(m, today),
        "past": not m.upcoming(today),
        "official_status": m.official_status,
        "can_assert": m.official_status == "VERIFIED",
        "source_id": m.source_id,
        "as_of": m.as_of.isoformat(),
        "note": m.note,
    }


def view(db: Conn, uid: int, goal_id: str | None = None) -> dict[str, Any]:
    """The goal page: one guidance goal as this student sees it. Defaults to the student's own goal."""
    goal = kb().guidance.get(goal_id) if goal_id else goal_of(db, uid)
    if goal is None:
        raise GuidanceError("No guidance goal chosen" if not goal_id else "That isn't one of the goals we guide")
    from api.mastery import student_state

    today = engine.today_for(db, uid)
    prof = engine.academic_profile(db, uid)
    try:
        state = student_state(db, uid)
    except Exception:  # noqa: BLE001 - no record at all: every tracked area reads "no evidence yet"
        state = None
    settings = engine.settings_row(db, uid)
    skills = _skills(goal, state)
    measured = [s for s in skills if s["measured"]]
    courses = [{"course_id": c.course_id, "why": c.why, "mapping": c.status, **_course_status(c.course_id, prof)} for c in goal.courses]
    nxt = next_milestone(goal, today)
    has_roadmap = engine.current_plan(db, uid) is not None
    taken_breaks = {(b.get("from"), b.get("to")) for b in settings.get("breaks") or []}
    breaks = [b for b in exam_breaks(goal, today) if (b["from"], b["to"]) not in taken_breaks]
    return {
        "goal_id": goal.goal_id,
        "name": goal.name,
        "family": goal.family,
        "description": goal.description,
        "is_mine": settings.get("guidance_goal") == goal.goal_id,
        "tracked_goal": kb().variants[settings["goal_variant_id"]].name if settings.get("goal_variant_id") in kb().variants else None,
        "has_roadmap": has_roadmap,
        "hours_per_week": {"low": goal.hours_low, "high": goal.hours_high, "note": goal.hours_note},
        "coverage": {"areas": len(skills), "measured": len(measured), "shown": sum(1 for s in measured if s["shown"])},
        "skills": skills,
        "courses": courses,
        "milestones": [_milestone(m, today) for m in goal.milestones],
        "next_milestone": _milestone(nxt, today) if nxt else None,
        # exam pauses not yet in the student's breaks: offered as add_break cards, only when there is a roadmap to pause
        "exam_breaks": breaks if has_roadmap else [],
        "resources": [_resource(r) for r in kb().guidance_resources.get(goal.goal_id, [])],
        "can_verify": list(goal.can_verify),
        "cannot_verify": list(goal.cannot_verify),
        "outside_help": list(goal.outside_help),
        "tracked_companions": [{"variant_id": v, "name": kb().variants[v].name} for v in goal.tracked_companions],
        "source": {"status": kb().sources.get("guidance", ""), "checked": (kb().source_meta.get("guidance") or {}).get("checked")},
    }


def for_buddy(db: Conn, uid: int, goal_id: str | None = None) -> dict[str, Any]:
    """The goal as the buddy's read tool returns it: the page, trimmed to what an answer needs, with instructions."""
    v = view(db, uid, goal_id)
    return {
        "goal": v["name"],
        "is_their_goal": v["is_mine"],
        "tracked_goal": v["tracked_goal"],
        "has_roadmap": v["has_roadmap"],
        "what_this_is": "A guidance-only goal: no roadmap, no mastery tracking for it, no question bank. Only the areas listed under measured_areas have real evidence.",
        "cannot_verify": v["cannot_verify"],
        "can_verify": v["can_verify"],
        "measured_areas": [
            {"area": s["name"], "topics": [{"name": t["name"], "state": t["state"]} for t in s["topics"]]}
            for s in v["skills"] if s["measured"]
        ],
        "not_measured_areas": [s["name"] for s in v["skills"] if not s["measured"]],
        "related_courses": [{"course_id": c["course_id"], "name": c["name"], "why": c["why"], "status": c["status"], "detail": c["detail"]} for c in v["courses"]],
        "milestones": [
            {k: m[k] for k in ("name", "start", "end", "window", "official_status", "can_assert", "as_of", "note") if m.get(k) not in (None, "")}
            for m in v["milestones"] if not m["past"]
        ],
        "exam_breaks_to_offer": v["exam_breaks"],
        "hours_per_week": v["hours_per_week"],
        "starting_resources": [{"area": s["name"], **s["resources"][0]} for s in v["skills"] if s["resources"]][:6] + v["resources"][:3],
        "outside_help": v["outside_help"],
        "tracked_companions": v["tracked_companions"],
        "instruction": (
            "Say first that this goal is guided, not tracked. Quote the cannot_verify lines that matter to the question, as given. "
            "Name only courses from related_courses, with their status. Give dates only from milestones; when can_assert is false, "
            "say it is a typical window, not an official date. Never write a study plan or timetable for the exam itself, and never "
            "say the student is ready. Offer a tracked_companions goal or a track as a side goal only if it helps. "
            "Point to the Goal page for the full list of areas and links."
        ),
    }


def buddy_state(db: Conn, uid: int, settings: dict[str, Any]) -> dict[str, Any] | None:
    """The guidance goal in learner_state: small, so it is always in context."""
    gid = settings.get("guidance_goal")
    goal = kb().guidance.get(gid) if gid else None
    if goal is None:
        return None
    today = engine.today_for(db, uid)
    nxt = next_milestone(goal, today)
    return {
        "name": goal.name,
        "kind": "guidance only: no roadmap or mastery for it; call get_guidance before answering about it",
        "cannot_verify": list(goal.cannot_verify),
        **({"next_milestone": {"name": nxt.name, "date": nxt.start.isoformat(), "official_status": nxt.official_status}} if nxt else {}),
    }


__all__ = ["GuidanceError", "catalogue", "goal_of", "set_goal", "view", "for_buddy", "buddy_state", "is_guidance"]
