"""Acads (docs/fork-redesign, Phase 5): this term's courses, its elective slots and every elective, and the
minors and double majors with whether the student meets their rules today.

Courses come from the catalogue and the student's record, with the electives the student picked for their
roadmap (learner_settings.elective_choices). A slot the record already fills is "registered" and fixed: only an
admin changes the record. Picking a course for an open slot goes through the roadmap's change preview, as the
buddy's choose_elective does. Open electives, class times and the minors are placeholder data for now (each
seed file says so); `placeholder` tells the page which parts are.
"""

from __future__ import annotations

import re
from typing import Any

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from api import engine, semester, tools
from api.db import Db
from api.engine import kb
from api.profiles import load_profile
from api.security import CurrentStudent

router = APIRouter(prefix="/api/me/acads", tags=["acads"])

DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def _slot_type(name: str) -> str:
    """'Department elective 1' -> 'Department elective'; 'Flexi core course' -> 'Flexi core'."""
    name = re.sub(r"\s+\d+$", "", name.strip())
    return {"Flexi core course": "Flexi core", "Language and management course": "Language and management"}.get(name, name)


def _topics(course_id: str, goal_skills: set[str]) -> list[dict[str, Any]]:
    out = []
    for tid, level in sorted(kb().course_topics.get(course_id, {}).items(), key=lambda x: (kb().topics[x[0]].skill_id, kb().topics[x[0]].order) if x[0] in kb().topics else ("", 0)):
        t = kb().topics.get(tid)
        if t is None:
            continue
        out.append({"topic_id": tid, "name": t.name, "skill": kb().skills.get(t.skill_id, t.skill_id), "level": level, "in_goal": t.skill_id in goal_skills})
    return out


def _sessions(course_id: str, slot_id: str | None) -> list[dict[str, str]]:
    """When the course meets each week: its own times, or its elective slot's."""
    rows = kb().timetable.get(course_id) or (kb().timetable.get(slot_id) if slot_id else None) or []
    return sorted(rows, key=lambda s: (DAYS.index(s["day"]) if s["day"] in DAYS else 9, s["start"]))


def _department(course_id: str, programme_department: str) -> str:
    return kb().course_meta.get(course_id, {}).get("department") or programme_department


@router.get("")
def acads(user: CurrentStudent, db: Db) -> dict[str, Any]:
    uid = user["id"]
    student = load_profile(db, uid)
    if student is None or student.get("profile") is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No academic profile yet")
    profile, record = student["profile"], student["record"]
    prog = profile["programme"]
    s = engine.settings_row(db, uid)
    goal_skills = set(kb().variants[s["goal_variant_id"]].skills) if s["goal_variant_id"] in kb().variants else set()
    today = engine.today_for(db, uid)
    terms = semester.terms_now_and_next(today)
    if not terms:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No term in the academic calendar")
    term, current_term = terms[0]
    sem, courses = semester.courses_in(db, uid, term)
    registered: dict[str, str] = (engine.academic_profile(db, uid) or {}).get("electives", {})
    planned: dict[str, str] = {k: v for k, v in (s["elective_choices"] or {}).items() if k not in registered}
    slot_of = {course: slot for slot, course in {**planned, **registered}.items()}
    # every course the record has, in any semester: an elective already taken isn't offered again
    taken = {line["course_id"] for sem_ in record["semesters"] for line in sem_["courses"] if line["course_id"] and line["status"] != "not chosen"}

    your_courses = []
    for c in courses:
        cid = c["course_id"]
        cat = kb().courses.get(cid)
        slot_id = slot_of.get(cid) or (cid if cat and cat.kind == "slot" else None)
        slot = kb().courses.get(slot_id) if slot_id else None
        kind = "Core" if cat and cat.kind == "core" else _slot_type(slot.name) if slot else (cat.kind.title() if cat else "Course")
        your_courses.append({
            "course_id": cid,
            "name": c["name"],
            "credits": c["credits"],
            "ltp": cat.ltp if cat else "",
            "kind": kind,
            "chosen": c["chosen"],
            "slot_id": slot_id,
            "source": "registered" if slot_id in registered else "plan" if slot_id in planned else None,
            "department": _department(cid, prog["department_name"]),
            "topics": _topics(cid, goal_skills),
            "sessions": _sessions(cid, slot_id),
            "placeholder": bool(kb().course_meta.get(cid, {}).get("placeholder")),
        })

    def option_row(o, for_slot: str | None = None) -> dict[str, Any]:
        topics = _topics(o.course_id, goal_skills)
        slots = [kb().courses[x] for x in o.slots if x in kb().courses]
        return {
            "course_id": o.course_id,
            "name": o.name,
            "credits": o.credits,
            "ltp": o.ltp,
            "department": _department(o.course_id, prog["department_name"]),
            "description": kb().course_meta.get(o.course_id, {}).get("description", ""),
            "type": _slot_type(slots[0].name) if slots else "Elective",
            "semesters": sorted({x.semester for x in slots}),
            "slots": [{"slot_id": x.course_id, "name": x.name, "semester": x.semester} for x in slots],
            "topics": topics,
            "goal_topics": sum(t["in_goal"] for t in topics),
            "taken": o.course_id in taken,
            "chosen_for": next((slot for slot, course in {**planned, **registered}.items() if course == o.course_id), None),
            "placeholder": bool(kb().course_meta.get(o.course_id, {}).get("placeholder")),
            "sessions": _sessions(o.course_id, for_slot) if for_slot else [],
        }

    options = [c for c in kb().courses.values() if c.kind == "option" and c.programme == prog["id"]]
    this_term = []
    for slot in sorted((c for c in kb().courses.values() if c.kind == "slot" and c.programme == prog["id"] and c.semester == sem), key=lambda c: c.course_id):
        chosen = registered.get(slot.course_id) or planned.get(slot.course_id)
        opts = [o for o in options if slot.course_id in o.slots and (o.course_id not in taken or o.course_id == chosen)]
        this_term.append({
            "slot_id": slot.course_id,
            "name": slot.name,
            "type": _slot_type(slot.name),
            "credits": slot.credits,
            "chosen": {"course_id": chosen, "name": kb().courses[chosen].name} if chosen in kb().courses else None,
            "source": "registered" if slot.course_id in registered else "plan" if slot.course_id in planned else None,
            "options": [option_row(o, slot.course_id) for o in sorted(opts, key=lambda o: (-sum(t["in_goal"] for t in _topics(o.course_id, goal_skills)), o.name))],
            "sessions": _sessions(slot.course_id, None),
        })

    return engine.to_json({
        "programme": {"name": prog["name"], "department": prog["department_name"]},
        "semester": sem,
        "term": {"term_id": term.term_id, "season": term.season, "current": current_term, "teaching_start": term.teaching_start, "teaching_end": term.teaching_end},
        "credits": sum(c["credits"] for c in courses),
        "courses": your_courses,
        "electives": {
            "this_term": this_term,
            "all": [option_row(o) for o in sorted(options, key=lambda o: (min(kb().courses[x].semester for x in o.slots if x in kb().courses), o.course_id))],
        },
        "minors": [_minor(m, record, profile) for m in kb().minors],
        "placeholder": {
            "open_electives": any(m.get("placeholder") for m in kb().course_meta.values()),
            "minors": bool(kb().minors),
            "timetable": bool(kb().timetable),
        },
    })


def _minor(m: dict[str, Any], record: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
    """A minor or double major with each of its rules checked against the record today."""
    passed = {line["course_id"] for sem in record["semesters"] for line in sem["courses"] if line["status"] == "passed"}
    cgpa = record.get("cgpa")
    active = len(record.get("active_backlogs") or [])
    rules: list[dict[str, Any]] = []
    if m.get("cgpa_min") is not None:
        rules.append({"label": f"CGPA {m['cgpa_min']:.1f} or higher", "met": cgpa is not None and cgpa >= m["cgpa_min"], "detail": f"yours is {cgpa:.2f}" if cgpa is not None else "no CGPA yet"})
    if m.get("max_active_backlogs") is not None:
        n = m["max_active_backlogs"]
        rules.append({"label": "No active backlogs" if n == 0 else f"At most {n} active backlog{'s' if n > 1 else ''}", "met": active <= n, "detail": f"you have {active}"})
    if m.get("no_backlogs_ever"):
        total = len(record.get("total_backlogs") or [])
        rules.append({"label": "Never failed a course", "met": total == 0, "detail": f"{total} so far" if total else "none so far"})
    for cid in m.get("prerequisites", []):
        c = kb().courses.get(cid)
        rules.append({"label": f"Passed {c.name if c else cid} ({cid})", "met": cid in passed, "detail": "passed" if cid in passed else "not yet"})
    sem = profile["current_semester"]
    window = m.get("apply_in_semester")
    when = None
    if window:
        when = "open now" if sem == window else "passed" if sem > window else f"in semester {window}"
    return {
        "id": m["id"],
        "kind": m.get("kind", "minor"),
        "name": m["name"],
        "department": m.get("department", ""),
        "description": m.get("description", ""),
        "credits": m.get("credits"),
        "apply_in_semester": window,
        "window": when,
        "rules": rules,
        "eligible": all(r["met"] for r in rules),
    }


class ElectiveIn(BaseModel):
    slot_id: str
    course_id: str


@router.post("/electives")
def choose(body: ElectiveIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    """Pick a course for an open elective slot: the roadmap's change preview, applied only when accepted
    (POST /api/me/proposals/{id})."""
    try:
        out = tools.propose(db, user["id"], "choose_elective", {"slot_id": body.slot_id, "course_id": body.course_id})
    except tools.ToolError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    row = db.execute("SELECT * FROM proposals WHERE id = %s", (out["proposal_id"],)).fetchone()
    return tools.public_proposal(row)
