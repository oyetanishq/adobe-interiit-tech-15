"""Minors and double majors, Semester Planning's last tab: when they are applied for, the one rule, and the goal fit.

When: between semester 4 and semester 5. The tab opens the day after semester 4's end-sem exams end and closes the day
before semester 5's teaching starts, both days included (as registration windows are, api/planning_window.py). Each
date comes from the student's terms in the academic calendar, or from the same season's term a whole number of years
on or back when the calendar doesn't reach it. Outside the window the page doesn't show the tab.

The rule: a CGPA of 8.0 or higher, the same for every programme (the product owner's rule, 5 Dec 2026). No CGPA on
the record is unknown, never eligible. minors.json's own rule fields (cgpa_min, backlogs, prerequisites,
apply_in_semester) are no longer read.

Goal fit: F-041 (api/fit.programme_fit) over the programme's courses taken together, each goal topic at the highest
level any of them teaches it, over the whole goal (skills no course on file teaches count as not covered). The courses
are the programme's `courses` in minors.json, from the catalogue or from the courses minors.json itself defines for
minors (KB.minor_courses); a programme that lists none falls back to its department's courses in the catalogue, an
estimate, and the card says which.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from api import eligibility
from api.roadmap.enrol import semester_by_term
from api.roadmap.kb import KB

CGPA_MIN = 8.0
BEFORE, AFTER = 4, 5  # applied for after semester 4, before semester 5


def _shift(d: date, years: int) -> date:
    try:
        return d.replace(year=d.year + years)
    except ValueError:  # 29 February
        return d.replace(year=d.year + years, day=28)


def _dates(kb: KB, profile: dict, today: date, semester: int) -> tuple[date, date] | None:
    """(teaching starts, end-sem exams end) of the student's semester: its term in the calendar, else the nearest term
    of the same season moved a whole number of years. None when the profile has no semester."""
    sems = semester_by_term(kb, profile, today)
    same = [t for t in kb.terms if t.season == ("odd" if semester % 2 else "even") and t.term_id in sems]
    if not same:
        return None
    base = min(same, key=lambda t: (abs(sems[t.term_id] - semester), t.teaching_start))
    years = (semester - sems[base.term_id]) // 2
    return _shift(base.teaching_start, years), _shift(base.end, years)


def window(kb: KB, profile: dict, today: date) -> dict[str, Any]:
    """{open, state, opens, closes} and days_left (open) or days_until (not yet). state: open, not yet, passed, or
    unknown when the student's semester can't be placed in the calendar."""
    before, after = _dates(kb, profile, today, BEFORE), _dates(kb, profile, today, AFTER)
    if before is None or after is None:
        return {"open": False, "state": "unknown", "opens": None, "closes": None}
    opens, closes = before[1] + timedelta(days=1), after[0] - timedelta(days=1)
    if today > closes:
        return {"open": False, "state": "passed", "opens": opens, "closes": closes}
    if today < opens:
        return {"open": False, "state": "not yet", "opens": opens, "closes": closes, "days_until": (opens - today).days}
    return {"open": True, "state": "open", "opens": opens, "closes": closes, "days_left": (closes - today).days}


def courses_of(kb: KB, programme: dict[str, Any]) -> tuple[list[str], str]:
    """The programme's courses for its goal fit, and where they come from: "listed" in minors.json, or "department",
    its department's courses in the catalogue."""
    if "courses" in programme:
        return list(programme["courses"]), "listed"
    dept = programme.get("department")
    return sorted(cid for cid, meta in kb.course_meta.items() if dept and meta.get("department") == dept), "department"


def _course(kb: KB, course_id: str) -> dict[str, Any]:
    own = kb.minor_courses.get(course_id)
    if own is not None:
        return {"course_id": course_id, "name": own["name"], "credits": own.get("credits"), "mapped": bool(own.get("topics"))}
    c = kb.courses.get(course_id)
    return {"course_id": course_id, "name": c.name if c else course_id, "credits": c.credits if c else None, "mapped": bool(kb.course_topics.get(course_id))}


def rules(record: dict[str, Any]) -> list[dict[str, Any]]:
    cgpa = record.get("cgpa")
    ok = None if cgpa is None else cgpa >= CGPA_MIN
    detail = f"yours is {cgpa:.2f}" if cgpa is not None else f"no CGPA yet: {eligibility.OFFICE}"
    return [{"label": f"CGPA {CGPA_MIN:.1f} or higher", "pass": ok, "met": ok is True, "detail": detail}]


def card(kb: KB, programme: dict[str, Any], record: dict[str, Any], goal_fit: dict[str, Any] | None) -> dict[str, Any]:
    """A minor or double major: its rule checked against the record today (met, not met, or unknown when the record
    can't say yet), eligible only when it is met, and its goal fit with the courses it was worked out from."""
    checks = rules(record)
    source = eligibility.provenance(kb.sources.get("minors"), programme.get("source"), meta={**kb.source_meta.get("minors", {}), **programme})
    result = eligibility.gate(eligibility.all_of(r["pass"] for r in checks), source)  # a stale rule never makes you eligible
    ids, basis = courses_of(kb, programme)
    listed = [_course(kb, c) for c in ids]
    return {
        "id": programme["id"],
        "kind": programme.get("kind", "minor"),
        "name": programme["name"],
        "department": programme.get("department", ""),
        "description": programme.get("description", ""),
        "credits": programme.get("credits"),
        "rules": checks,
        # True only when the rule is met; None when the record can't say
        "eligible": result,
        "status": eligibility.verdict(result),
        "source": source,
        "fit": goal_fit,
        # its courses: all of them when the programme lists them, else the department's that have a syllabus
        "fit_courses": listed if basis == "listed" else [c for c in listed if c["mapped"]],
        "fit_basis": basis,
    }
