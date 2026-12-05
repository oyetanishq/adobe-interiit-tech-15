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
from datetime import date
from typing import Any

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from api import course_insights, eligibility, engine, fit, planning_window, semester, tools
from api.db import Db
from api.engine import kb
from api.profiles import load_profile
from api.roadmap import coverage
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


def _roadmap_overlap(db: Db, uid: int, today: date) -> Any:
    """option, slot -> {modules, minutes}: the roadmap modules the option would teach before the goal's date if it
    filled the slot (the owner rule, roadmap/coverage.py), so they come off the goal's side. None without a roadmap."""
    cur = engine.current_plan(db, uid)
    try:
        profile = engine.engine_profile(db, uid) if cur else None
    except LookupError:
        profile = None
    if profile is None or cur is None:
        return lambda option, slot: None
    plan = cur["plan"]
    minutes = {m: v["minutes"] for m, v in {**plan.get("booked", {}), **plan.get("modules", {})}.items()}
    hard = date.fromisoformat(profile["goal"]["hard_date"])

    def overlap(option: str, slot: str) -> dict[str, int]:
        mine = coverage.owned_modules(kb(), {**profile, "electives": {**profile["electives"], slot: option}}, today, hard)
        mods = [m for m, b in mine.items() if b.course_id == option and m in minutes]
        return {"modules": len(mods), "minutes": sum(minutes[m] for m in mods)}

    return overlap


def _view(db: Db, uid: int, for_term: Term | None = None) -> dict[str, Any]:
    """This term's courses and elective slots (or `for_term`'s), the electives on offer, minors and double majors."""
    student = load_profile(db, uid)
    if student is None or student.get("profile") is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No academic profile yet")
    profile, record = student["profile"], student["record"]
    prog = profile["programme"]
    s = engine.settings_row(db, uid)
    goal_skills = set(kb().variants[s["goal_variant_id"]].skills) if s["goal_variant_id"] in kb().variants else set()
    # F-041 fit, weighted by the student's remaining gap per goal skill (api/fit.py); one per course
    skills = fit.student_skills(db, uid, s["goal_variant_id"] if s["goal_variant_id"] in kb().variants else None)
    fits: dict[str, dict[str, Any]] = {}

    def fit_of(course_id: str) -> dict[str, Any]:
        if course_id not in fits:
            fits[course_id] = fit.course_fit(course_id, s["goal_variant_id"], skills)
        return fits[course_id]

    def by_fit(course_id: str, name: str) -> tuple[Any, ...]:
        f = fit_of(course_id)
        return (f["score"] is None, -(f["score"] or 0), -sum(t["in_goal"] for t in _topics(course_id, goal_skills)), name)

    today = engine.today_for(db, uid)
    terms = semester.terms_now_and_next(today)
    if not terms:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No term in the academic calendar")
    term, current_term = terms[0]
    if for_term is not None and for_term.term_id != term.term_id:
        term, current_term = for_term, for_term.teaching_start <= today <= for_term.end
    sem, courses = semester.courses_in(db, uid, term)
    study = semester.course_study(db, uid, term)
    overlap = _roadmap_overlap(db, uid, today)
    registered: dict[str, str] = (engine.academic_profile(db, uid) or {}).get("electives", {})
    planned: dict[str, str] = {k: v for k, v in (s["elective_choices"] or {}).items() if k not in registered}
    slot_of = {course: slot for slot, course in {**planned, **registered}.items()}
    # every course the record has, in any semester: an elective already taken isn't offered again
    taken = {line["course_id"] for sem_ in record["semesters"] for line in sem_["courses"] if line["course_id"] and line["status"] != "not chosen"}
    # courses the student ruled out (plan_locks): not offered again here either, as in the chat (B13)
    ruled = set(engine.ruled_out_courses(db, uid))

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
            "weekly_hours": fit.weekly_hours(cat.ltp if cat else None),
            "kind": kind,
            "chosen": c["chosen"],
            "slot_id": slot_id,
            "source": "registered" if slot_id in registered else "plan" if slot_id in planned else None,
            "department": _department(cid, prog["department_name"]),
            "topics": _topics(cid, goal_skills),
            "fit": fit_of(cid),
            "sessions": _sessions(cid, slot_id),
            "placeholder": bool(kb().course_meta.get(cid, {}).get("placeholder")),
            # what it teaches of the roadmap's modules, before and after the mid-sem, and how much is done
            "study": study.get(cid),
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
            "fit": fit_of(o.course_id),
            "weekly_hours": fit.weekly_hours(o.ltp),
            "taken": o.course_id in taken,
            "ruled_out": o.course_id in ruled,
            "chosen_for": next((slot for slot, course in {**planned, **registered}.items() if course == o.course_id), None),
            "placeholder": bool(kb().course_meta.get(o.course_id, {}).get("placeholder")),
            "sessions": _sessions(o.course_id, for_slot) if for_slot else [],
            "stats": summary.get(o.course_id),
            # chosen for this slot: the roadmap modules it would teach, which then come off the roadmap
            **({"roadmap": overlap(o.course_id, for_slot)} if for_slot else {}),
        }

    options = [c for c in kb().courses.values() if c.kind == "option" and c.programme == prog["id"]]
    # what past students found (api/course_insights.py): the ranking pop-up sorts by it
    summary = course_insights.summaries(db, [o.course_id for o in options])
    ranked = {
        r["slot_id"]: list(r["ranking"])
        for r in db.execute("SELECT slot_id, ranking FROM elective_preferences WHERE user_id = %s AND term_id = %s", (uid, term.term_id))
    }
    this_term = []
    for slot in sorted((c for c in kb().courses.values() if c.kind == "slot" and c.programme == prog["id"] and c.semester == sem), key=lambda c: c.course_id):
        chosen = registered.get(slot.course_id) or planned.get(slot.course_id)
        opts = [o for o in options if slot.course_id in o.slots and (o.course_id not in taken | ruled or o.course_id == chosen)]
        this_term.append({
            "slot_id": slot.course_id,
            "name": slot.name,
            "type": _slot_type(slot.name),
            "credits": slot.credits,
            "chosen": {"course_id": chosen, "name": kb().courses[chosen].name} if chosen in kb().courses else None,
            "source": "registered" if slot.course_id in registered else "plan" if slot.course_id in planned else None,
            "options": [option_row(o, slot.course_id) for o in sorted(opts, key=lambda o: by_fit(o.course_id, o.name))],
            "sessions": _sessions(slot.course_id, None),
            # the student's ranking of every course on offer (Semester Planning), first choice first
            "preference": ranked.get(slot.course_id),
        })

    # Overloads: an active backlog taken again. A course runs in odd or even terms only, like the semester it belongs to.
    # Each carries its precheck (api/eligibility.py) for adding it alone, and its clashes with this term's courses.
    in_term = {c["course_id"] for c in courses}
    limit = _credit_limit(db, uid, prog["id"])
    term_sections = [{"course_id": c["course_id"], "sessions": resolve_sessions(c["course_id"], c["slot_id"])} for c in your_courses if c["chosen"]]
    backlogs = []
    for b in record.get("active_backlogs") or []:
        cat = kb().courses.get(b["course_id"])
        credits = cat.credits if cat else 0
        clash = eligibility.clash_check([{"course_id": b["course_id"], "sessions": resolve_sessions(b["course_id"], None)}, *term_sections], _timetable_source())
        backlogs.append({
            "course_id": b["course_id"],
            "name": b["name"],
            "credits": credits,
            "ltp": cat.ltp if cat else "",
            "weekly_hours": fit.weekly_hours(cat.ltp if cat else None),
            "semester": cat.semester if cat else None,
            "department": _department(b["course_id"], prog["department_name"]),
            "offered": bool(cat) and (cat.semester % 2 == 1) == (term.season == "odd"),
            "in_term": b["course_id"] in in_term,
            "topics": _topics(b["course_id"], goal_skills),
            "sessions": _sessions(b["course_id"], None),
            "precheck": _overload_precheck(b["course_id"], term, b["course_id"] in in_term, record.get("cgpa"), sum(c["credits"] for c in courses) + credits, limit, prog["id"]),
            "clash": {**clash, "pairs": [p for p in clash["pairs"] if b["course_id"] in p["courses"]]},
        })

    return engine.to_json({
        "programme": {"name": prog["name"], "department": prog["department_name"]},
        "credit_limit": limit,
        "backlogs": backlogs,
        "semester": sem,
        "term": {"term_id": term.term_id, "season": term.season, "current": current_term, "teaching_start": term.teaching_start, "teaching_end": term.teaching_end},
        "credits": sum(c["credits"] for c in courses),
        "courses": your_courses,
        # F-042: the study hours a week the student set, against which the draft's workload is weighed
        "capacity_hours": _capacity(s),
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
        # where each set of rules comes from: verified, assumed or placeholder (api/eligibility.provenance)
        "provenance": {
            "credit_limit": limit["provenance"],
            "minors": eligibility.provenance(kb().sources.get("minors"), meta=kb().source_meta.get("minors")),
            "timetable": _timetable_source(),
            "open_electives": eligibility.provenance(kb().sources.get("open_electives"), meta=kb().source_meta.get("open_electives")),
            "grades": eligibility.provenance(kb().rules.get("grades", {}).get("status"), kb().rules.get("grades", {}).get("source"), meta=kb().rules.get("grades")),
            "overload": _overload_provenance(prog["id"]),
        },
    })


def _capacity(settings: dict[str, Any]) -> float | None:
    """C for F-042: the study hours a week the student set (Monday to Sunday minutes), None when not set."""
    minutes = settings.get("weekday_minutes")
    return sum(int(m) for m in minutes) / 60 if minutes else None


def draft_workload(view: dict[str, Any], sections: list[tuple[str, str | None]], overloads: list[str]) -> dict[str, Any]:
    """F-042 for a draft of the term: the term's courses, each open elective slot filled by the course the draft picks
    for it (else what the plan has, else the slot's own L-T-P), and the overloads added. Courses the draft only
    shortlists don't count."""
    open_slots = {x["slot_id"] for x in view["electives"]["this_term"] if x["source"] != "registered"}
    picked = {slot: cid for cid, slot in sections if slot in open_slots}
    rows: list[tuple[str, float | None]] = []
    for c in view["courses"]:
        cid = picked.get(c["slot_id"], c["course_id"]) if c["slot_id"] in open_slots else c["course_id"]
        cat = kb().courses.get(cid)
        rows.append((cid, fit.weekly_hours(cat.ltp if cat else c["ltp"])))
    backlogs = {b["course_id"]: b for b in view["backlogs"]}
    rows += [(cid, backlogs[cid]["weekly_hours"]) for cid in overloads if cid in backlogs and cid not in {r[0] for r in rows}]
    return fit.workload(rows, view["capacity_hours"])


def resolve_sessions(course_id: str, slot_id: str | None) -> list[dict[str, Any]] | None:
    """A course's weekly sessions for a clash check: its own times, else its slot's; [] for a project course (5 or more
    practical hours: the timetable gives those no class times); None when the times aren't known."""
    tt = kb().timetable
    if course_id in tt:
        return tt[course_id]
    if slot_id and slot_id in tt:
        return tt[slot_id]
    c = kb().courses.get(course_id)
    parts = (c.ltp if c else "").split("-")
    if len(parts) == 3 and parts[2].strip().isdigit() and int(parts[2]) >= 5:
        return []
    return None


def _overload_rule(programme_id: str) -> dict[str, Any] | None:
    """The institute's overload rule (rules.json, programmes.<id>.overload), None while the rules don't give one."""
    return kb().rules.get("programmes", {}).get(programme_id, {}).get("overload") or None


def _overload_provenance(programme_id: str) -> dict[str, Any]:
    rule = _overload_rule(programme_id)
    if rule is None:
        return {"label": "missing", "note": "The institute's rules on file have no overload rule (CGPA, terms allowed): verify with the academic office."}
    return eligibility.provenance(rule.get("status"), rule.get("source"), meta=rule)


def _timetable_source() -> dict[str, Any]:
    """The timetable's provenance with its freshness and validity (strategy B16); a stale one makes clashes unknown."""
    return eligibility.provenance(kb().sources.get("timetable"), meta=kb().source_meta.get("timetable"))


def _overload_precheck(course_id: str, term: Term, in_term: bool, cgpa: float | None, credits_after: int, limit: dict[str, Any], programme_id: str) -> dict[str, Any]:
    cat = kb().courses.get(course_id)
    return eligibility.overload_precheck(
        semester=cat.semester if cat else None,
        season=term.season,
        in_term=in_term,
        cgpa=cgpa,
        credits_after=credits_after,
        limit=limit,
        rule=_overload_rule(programme_id),
    )


def _credit_limit(db: Db, uid: int, programme_id: str) -> dict[str, Any]:
    """The institute's credits a semester (rules.json): the first row whose conditions the profile meets, as the
    roadmap's credit check reads it. min/max are None when the rule doesn't give them."""
    table = kb().rules.get("programmes", {}).get(programme_id, {}).get("credits_per_semester", [])
    prof = engine.academic_profile(db, uid) or {}
    row = next((r for r in table if all(prof.get(k, False) == v for k, v in r.get("if", {}).items())), {})
    return {"min": row.get("min"), "max": row.get("max"), "source": row.get("source"), "provenance": eligibility.provenance(row.get("source"), meta=row) if row else eligibility.provenance()}


def course_semesters(course_id: str) -> list[int] | None:
    """The semesters a course can be taken in: its own, or for an elective option those of the slots it fills."""
    c = kb().courses.get(course_id)
    if c is None:
        return None
    if c.kind == "option":
        return sorted({kb().courses[x].semester for x in c.slots if x in kb().courses}) or None
    return [c.semester]


def _minor(m: dict[str, Any], record: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
    """A minor or double major with each of its rules checked against the record today: met (True), not met (False)
    or unknown (None, when the record can't say yet). Eligible only when every rule is met (api/eligibility.py)."""
    cgpa = record.get("cgpa")
    active = len(record.get("active_backlogs") or [])
    ungraded = record.get("ungraded") or 0  # past courses with no grade: one of them could still be a fail
    missing = f"{ungraded} past course{'s' if ungraded != 1 else ''} with no grade yet"
    sem = profile["current_semester"]
    rules: list[dict[str, Any]] = []
    if m.get("cgpa_min") is not None:
        floor = m["cgpa_min"]
        rules.append({
            "label": f"CGPA {floor:.1f} or higher",
            "pass": None if cgpa is None else cgpa >= floor,
            "detail": f"yours is {cgpa:.2f}" if cgpa is not None else f"no CGPA yet: {eligibility.OFFICE}",
        })
    if m.get("max_active_backlogs") is not None:
        n = m["max_active_backlogs"]
        ok = False if active > n else True if not ungraded else None
        rules.append({
            "label": "No active backlogs" if n == 0 else f"At most {n} active backlog{'s' if n > 1 else ''}",
            "pass": ok,
            "detail": f"you have {active}" + (f"; {missing}" if ok is None else ""),
        })
    if m.get("no_backlogs_ever"):
        total = len(record.get("total_backlogs") or [])
        ok = False if total else True if not ungraded else None
        rules.append({"label": "Never failed a course", "pass": ok, "detail": f"{total} so far" if total else "none so far" + (f"; {missing}" if ok is None else "")})
    for cid in m.get("prerequisites", []):
        c = kb().courses.get(cid)
        ok, detail = eligibility.course_passed(record, cid, course_semesters(cid), sem)
        rules.append({"label": f"Passed {c.name if c else cid} ({cid})", "pass": ok, "detail": detail})
    for r in rules:
        r["met"] = r["pass"] is True  # older readers: met only when verified
    window = m.get("apply_in_semester")
    when = None
    if window:
        when = "open now" if sem == window else "passed" if sem > window else f"in semester {window}"
    source = eligibility.provenance(kb().sources.get("minors"), m.get("source"), meta={**kb().source_meta.get("minors", {}), **m})
    result = eligibility.gate(eligibility.all_of(r["pass"] for r in rules), source)  # a stale rule never makes you eligible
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
        # True only when every rule is met; None when any is unknown and none fails
        "eligible": result,
        "status": eligibility.verdict(result),
        "source": source,
    }


class SectionIn(BaseModel):
    course_id: str
    slot_id: str | None = None


class CheckIn(BaseModel):
    sections: list[SectionIn] = []
    overloads: list[str] = []


@router.post("/planning/check")
def check_plan(body: CheckIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    """Check a draft of the term being planned: clashes between the chosen course sections (pairs and minutes a week)
    and the precheck of every overload added, with the credits of all of them together. Nothing is saved."""
    uid = user["id"]
    win = planning_window.window(engine.today_for(db, uid))
    term = next((t for t in kb().terms if t.term_id == win["term_id"]), None)
    try:
        view = _view(db, uid, term)
    except LookupError as e:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Set your goal on the roadmap first: your semester is worked out from it.") from e
    backlogs = {b["course_id"]: b for b in view["backlogs"]}
    added = [c for c in dict.fromkeys(body.overloads) if c in backlogs]
    total = view["credits"] + sum(backlogs[c]["credits"] for c in added)
    planned = next(t for t in kb().terms if t.term_id == view["term"]["term_id"])
    student = load_profile(db, uid) or {}
    cgpa = (student.get("record") or {}).get("cgpa")
    prog_id = (student.get("profile") or {}).get("programme", {}).get("id", "")
    items = [{"course_id": c, **_overload_precheck(c, planned, backlogs[c]["in_term"], cgpa, total, view["credit_limit"], prog_id)} for c in added]
    sections = [{"course_id": x.course_id, "sessions": resolve_sessions(x.course_id, x.slot_id)} for x in body.sections]
    sections += [{"course_id": c, "sessions": resolve_sessions(c, None)} for c in added if c not in {x.course_id for x in body.sections}]
    statuses = {i["status"] for i in items}
    return {
        "workload": draft_workload(view, [(x.course_id, x.slot_id) for x in body.sections], added),
        "clashes": eligibility.clash_check(sections, _timetable_source()),
        "overloads": {
            "credits": total,
            "max": view["credit_limit"]["max"],
            "status": "FAIL" if "FAIL" in statuses else "UNKNOWN" if "UNKNOWN" in statuses else "PASS" if items else None,
            "items": items,
        },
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


@router.get("/courses/{course_id}/insights")
def course_details(course_id: str, user: CurrentStudent, db: Db) -> dict[str, Any]:
    """What past students found in a course (api/course_insights.py): grades, reviews, workload, pathways."""
    if course_id not in kb().courses:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such course")
    return engine.to_json(course_insights.insights(db, user["id"], course_id))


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
