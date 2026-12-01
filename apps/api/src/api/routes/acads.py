"""Acads (docs/fork-redesign, Phase 5): this term's courses, its elective slots and every elective, and the
minors and double majors with whether the student meets their rules today.

Courses come from the catalogue and the student's record, with the electives the student picked for their
roadmap (learner_settings.elective_choices). A slot the record already fills is "registered" and fixed: only an
admin changes the record. Picking a course for an open slot goes through the roadmap's change preview, as the
buddy's choose_elective does. Open electives, class times and the minors are placeholder data for now (each
seed file says so); `placeholder` tells the page which parts are.

The web app's Semester Planning page (it replaced the Acads page) reads GET /planning: the registration window from
the academic calendar and this view for the term that window plans. While the window is open, PUT
/planning/preferences/{slot_id} saves the student's ranking of a slot's courses (elective_preferences, migration 0026).
"""

from __future__ import annotations

import re
from typing import Any

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from api import engine, planning_window, semester, tools
from api.db import Db
from api.engine import kb
from api.profiles import load_profile
from api.roadmap.kb import Term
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
    return _view(db, user["id"])


@router.get("/planning")
def planning(user: CurrentStudent, db: Db) -> dict[str, Any]:
    """Semester Planning: the registration window (api/planning_window.py) and the view of the term it plans. With no
    window ahead, the view is of the current term."""
    uid = user["id"]
    win = planning_window.window(engine.today_for(db, uid))
    term = next((t for t in kb().terms if t.term_id == win["term_id"]), None)
    try:
        view = _view(db, uid, term)
    except LookupError as e:  # the term's courses come from the roadmap profile, which needs a goal
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Set your goal on the roadmap first: your semester is worked out from it.") from e
    return {"window": engine.to_json(win), "view": view}


def _view(db: Db, uid: int, for_term: Term | None = None) -> dict[str, Any]:
    """This term's courses and elective slots (or `for_term`'s), the electives on offer, minors and double majors."""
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
    if for_term is not None and for_term.term_id != term.term_id:
        term, current_term = for_term, for_term.teaching_start <= today <= for_term.end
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
    ranked = {
        r["slot_id"]: list(r["ranking"])
        for r in db.execute("SELECT slot_id, ranking FROM elective_preferences WHERE user_id = %s AND term_id = %s", (uid, term.term_id))
    }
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
            # the student's ranking of every course on offer (Semester Planning), first choice first
            "preference": ranked.get(slot.course_id),
        })

    # Overloads: an active backlog taken again. A course runs in odd or even terms only, like the semester it belongs to.
    in_term = {c["course_id"] for c in courses}
    backlogs = []
    for b in record.get("active_backlogs") or []:
        cat = kb().courses.get(b["course_id"])
        backlogs.append({
            "course_id": b["course_id"],
            "name": b["name"],
            "credits": cat.credits if cat else 0,
            "ltp": cat.ltp if cat else "",
            "semester": cat.semester if cat else None,
            "department": _department(b["course_id"], prog["department_name"]),
            "offered": bool(cat) and (cat.semester % 2 == 1) == (term.season == "odd"),
            "in_term": b["course_id"] in in_term,
            "topics": _topics(b["course_id"], goal_skills),
            "sessions": _sessions(b["course_id"], None),
        })

    return engine.to_json({
        "programme": {"name": prog["name"], "department": prog["department_name"]},
        "credit_limit": _credit_limit(db, uid, prog["id"]),
        "backlogs": backlogs,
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


def _credit_limit(db: Db, uid: int, programme_id: str) -> dict[str, Any]:
    """The institute's credits a semester (rules.json): the first row whose conditions the profile meets, as the
    roadmap's credit check reads it. min/max are None when the rule doesn't give them."""
    table = kb().rules.get("programmes", {}).get(programme_id, {}).get("credits_per_semester", [])
    prof = engine.academic_profile(db, uid) or {}
    row = next((r for r in table if all(prof.get(k, False) == v for k, v in r.get("if", {}).items())), {})
    return {"min": row.get("min"), "max": row.get("max"), "source": row.get("source")}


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


class RankingIn(BaseModel):
    ranking: list[str]


def ranking_problem(options: list[str], ranking: list[str]) -> str | None:
    """Why a ranking can't be saved, or None. It must hold every course on offer exactly once."""
    if len(set(ranking)) != len(ranking):
        return "A course appears more than once in the ranking."
    unknown = [c for c in ranking if c not in options]
    if unknown:
        return f"{unknown[0]} isn't on offer for this slot."
    missing = [c for c in options if c not in ranking]
    if missing:
        return f"Rank every course on offer: {len(missing)} still missing."
    return None


@router.put("/planning/preferences/{slot_id}")
def save_ranking(slot_id: str, body: RankingIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    """Save the student's ranking for one elective slot of the term being planned. Only while its planning window is
    open, and not for a slot the record already registers. Saving again replaces the ranking."""
    uid = user["id"]
    win = planning_window.window(engine.today_for(db, uid))
    term = next((t for t in kb().terms if t.term_id == win["term_id"]), None)
    if not win["open"] or term is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Semester Planning is closed, so preferences can't be changed now.")
    try:
        view = _view(db, uid, term)
    except LookupError as e:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Set your goal on the roadmap first: your semester is worked out from it.") from e
    slot = next((x for x in view["electives"]["this_term"] if x["slot_id"] == slot_id), None)
    if slot is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "That elective slot isn't in the semester you're planning.")
    if slot["source"] == "registered":
        raise HTTPException(status.HTTP_409_CONFLICT, "Your record already registers a course for this slot.")
    problem = ranking_problem([o["course_id"] for o in slot["options"]], body.ranking)
    if problem:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, problem)
    row = db.execute(
        """
        INSERT INTO elective_preferences (user_id, term_id, slot_id, ranking)
        VALUES (%s, %s, %s, %s)
        ON CONFLICT (user_id, term_id, slot_id) DO UPDATE SET ranking = EXCLUDED.ranking, updated_at = now()
        RETURNING updated_at
        """,
        (uid, term.term_id, slot_id, body.ranking),
    ).fetchone()
    return engine.to_json({"slot_id": slot_id, "term_id": term.term_id, "ranking": body.ranking, "updated_at": row["updated_at"]})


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
