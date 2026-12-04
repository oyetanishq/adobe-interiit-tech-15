"""Which courses a student takes in each term.

The profile stores only the programme, the current semester and the electives chosen.
Everything else comes from the course catalogue: the core courses of that semester, and
for each elective slot either the chosen course or the slot itself while it is undecided.
`retakes` adds the backlogs the student takes again in the current semester (overloads).
"""

from __future__ import annotations

from datetime import date

from .kb import KB

# (course_id, name, credits). The id is "" for a block that stands for courses we cannot name.
Enrolment = dict[str, list[tuple[str, str, int]] | None]


def semester_by_term(kb: KB, profile: dict, today: date) -> dict[str, int]:
    """Semester number for every term in the calendar.

    The profile's semester is anchored to the term of the same season (odd or even) that
    contains today, or failing that the nearest one. So a profile that still says 3 during
    the even term that follows is read as "semester 3 just ended", not as semester 3 again.
    """
    semester = profile.get("semester")
    if semester is None:
        return {}
    season = "odd" if int(semester) % 2 else "even"
    same = [i for i, t in enumerate(kb.terms) if t.season == season]
    if not same:
        return {}

    def distance(i: int) -> int:
        t = kb.terms[i]
        if t.teaching_start <= today <= t.end:
            return 0
        return min(abs((t.teaching_start - today).days), abs((today - t.end).days))

    anchor = min(same, key=lambda i: (distance(i), i))
    return {t.term_id: int(semester) + (i - anchor) for i, t in enumerate(kb.terms)}


def courses_in(kb: KB, profile: dict, semester: int) -> list[tuple[str, str, int]] | None:
    """The courses of one semester. None when the programme is not in the catalogue."""
    programme = profile.get("programme")
    rows = [c for c in kb.courses.values() if c.programme == programme]
    if not rows:
        return None
    chosen = profile.get("electives", {})
    extra = set(profile.get("extra_courses", []))
    out = []
    for c in rows:
        if c.semester != semester:
            continue
        if c.kind == "core":
            out.append((c.course_id, c.name, c.credits))
        elif c.kind == "slot":
            pick = chosen.get(c.course_id)
            if pick is None:
                out.append((c.course_id, f"{c.name} (not chosen yet)", c.credits))
                continue
            option = kb.courses.get(pick)
            if option is None or c.course_id not in option.slots:
                raise ValueError(f"{pick} is not an option for the elective slot {c.course_id}")
            out.append((option.course_id, option.name, c.credits))
        elif c.kind == "honours" and profile.get("honours"):
            out.append((c.course_id, c.name, c.credits))
        elif c.kind == "conditional" and c.course_id in extra:
            out.append((c.course_id, c.name, c.credits))
    if semester == profile.get("semester"):
        have = {cid for cid, _, _ in out}
        for cid in profile.get("retakes", []):
            c = kb.courses.get(cid)
            if c is not None and cid not in have:
                out.append((cid, f"{c.name} (taken again)", c.credits))
    return out


def enrolment(kb: KB, profile: dict, today: date) -> Enrolment:
    """Courses per term: a list (possibly empty), or None when they cannot be derived."""
    semesters = semester_by_term(kb, profile, today)
    return {t.term_id: courses_in(kb, profile, semesters[t.term_id]) if t.term_id in semesters else None for t in kb.terms}


def credit_checks(kb: KB, profile: dict, today: date) -> list[dict]:
    """Credits registered in each term that has not ended, against the institute's limit.

    The limit is the first row of the programme's table in rules.json whose conditions the
    profile meets. With no row, or a row with no numbers, nothing is checked and the status says so.
    """
    table = kb.rules.get("programmes", {}).get(profile.get("programme"), {}).get("credits_per_semester", [])
    row = next((r for r in table if all(profile.get(k, False) == v for k, v in r.get("if", {}).items())), {})
    low, high = row.get("min"), row.get("max")
    enrolled = enrolment(kb, profile, today)
    out = []
    for term in kb.terms:
        courses = enrolled.get(term.term_id)
        if courses is None or term.end < today:
            continue
        credits = sum(c[2] for c in courses)
        if low is None and high is None:
            status = "no limit recorded"
        elif high is not None and credits > high:
            status = "over"
        elif low is not None and credits < low:
            status = "under"
        else:
            status = "ok"
        out.append({"term_id": term.term_id, "credits": credits, "min": low, "max": high, "status": status, "source": row.get("source")})
    return out
