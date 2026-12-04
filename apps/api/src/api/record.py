"""The academic record: every number on a student's profile, worked out from their course rows.

Nothing here is stored and nothing reads the database: the same rows always give the same record, so an
admin edit shows on the next read. The rules are the ones the roadmap engine was built with:

- A course row is one attempt. The outcome of a course is its latest graded attempt.
- Activity courses stay out of credits, SGPA and CGPA. Pass/fail grades (no points) stay out of SGPA and CGPA.
- A backlog is a course with a failed attempt. It is active until a later attempt passes.

A row is {id, course_id, semester, attempt, slot_id, grade, source} plus its course's name, credits and
kind. The scale maps each grade to {points, passes}.
"""

import math
from datetime import date
from typing import Any

Row = dict[str, Any]
Scale = dict[str, dict[str, Any]]


def expected_semester(admission_year: int, semesters: int, today: date) -> int:
    """The semester the student's batch is in today: odd semesters run July to December, even ones January to June."""
    odd = today.month >= 7
    academic_year = today.year if odd else today.year - 1
    return max(1, min(semesters, 2 * (academic_year - admission_year) + (1 if odd else 2)))


def _counts(kind: str) -> bool:
    """Whether a course of this kind counts towards credits, SGPA and CGPA."""
    return kind != "activity"


def _by_course(rows: list[Row]) -> dict[str, list[Row]]:
    """Each course's attempts, oldest first."""
    out: dict[str, list[Row]] = {}
    for row in sorted(rows, key=lambda r: (r["course_id"], r["attempt"])):
        out.setdefault(row["course_id"], []).append(row)
    return out


def _outcomes(rows: list[Row]) -> list[tuple[Row, list[Row]]]:
    """For each course with a grade: its latest graded attempt, and all its graded attempts."""
    out = []
    for attempts in _by_course(rows).values():
        graded = [r for r in attempts if r["grade"] is not None]
        if graded:
            out.append((graded[-1], graded))
    return out


def two_places(x: float) -> float:
    """Cut to two decimals, never rounded up: rounded, 6.995 showed as 7.00 and passed a 7.0 CGPA floor (B24). Cut,
    a comparison with a floor of two decimals is exact. The inner round drops float noise (6.9999999 is 7.00)."""
    return math.floor(round(x * 100, 6)) / 100


def grade_point_average(rows: list[Row], scale: Scale) -> float | None:
    """Credit-weighted grade points over the outcome of each course in `rows`: SGPA for one semester's rows, CGPA for all."""
    points = credits = 0
    for final, _ in _outcomes(rows):
        value = scale[final["grade"]]["points"]
        if value is not None and _counts(final["kind"]):
            points += value * final["credits"]
            credits += final["credits"]
    return two_places(points / credits) if credits else None


def summarise(rows: list[Row], scale: Scale) -> dict[str, Any]:
    """CGPA, credits earned and backlogs. Backlogs are {course_id, name}; the total includes the active ones."""
    earned = 0
    active, total = [], []
    for final, graded in _outcomes(rows):
        passed = scale[final["grade"]]["passes"]
        if passed and _counts(final["kind"]):
            earned += final["credits"]
        if any(not scale[r["grade"]]["passes"] for r in graded):
            backlog = {"course_id": final["course_id"], "name": final["name"]}
            total.append(backlog)
            if not passed:
                active.append(backlog)
    return {"cgpa": grade_point_average(rows, scale), "credits_earned": earned, "active_backlogs": active, "total_backlogs": total}


def build_record(student: dict[str, Any], catalogue: list[Row], rows: list[Row], scale: Scale, today: date) -> dict[str, Any]:
    """The full record of one student.

    `student` holds admission_year, current_semester, honours and the programme's number of semesters.
    `catalogue` is the courses of their programme. Each semester lists the courses the catalogue expects
    (core courses and elective slots, even with nothing recorded yet) followed by anything else taken then,
    such as a retake.
    """
    current = student["current_semester"]
    rows = sorted(rows, key=lambda r: (r["course_id"], r["attempt"]))
    recorded = {r["course_id"] for r in rows}
    filled = {r["slot_id"] for r in rows if r["slot_id"]}
    with_options = {slot for course in catalogue for slot in course["slots"]}
    names = {course["id"]: course["name"] for course in catalogue}

    def taken(row: Row) -> dict[str, Any]:
        if row["grade"] is None:
            status = "in progress" if row["semester"] >= current else "ungraded"
        else:
            status = "passed" if scale[row["grade"]]["passes"] else "failed"
        return {
            "row_id": row["id"],
            "course_id": row["course_id"],
            "name": row["name"],
            "credits": row["credits"],
            "counts": _counts(row["kind"]),
            "slot_id": row["slot_id"],
            "slot_name": names.get(row["slot_id"]),
            "attempt": row["attempt"],
            "grade": row["grade"],
            "status": status,
            "source": row["source"],
        }

    def expected(course: Row, semester: int, is_slot: bool) -> dict[str, Any]:
        """A course or elective slot of this semester with nothing recorded against it."""
        return {
            "row_id": None,
            "course_id": None if is_slot else course["id"],
            "name": course["name"],
            "credits": course["credits"],
            "counts": _counts(course["kind"]),
            "slot_id": course["id"] if is_slot else None,
            "slot_name": course["name"] if is_slot else None,
            "attempt": 1,
            "grade": None,
            "status": "not chosen" if is_slot else "in progress" if semester >= current else "ungraded",
            "source": None,
        }

    semesters = []
    ungraded = 0
    for semester in range(1, max([current, *(r["semester"] for r in rows)]) + 1):
        here = [r for r in rows if r["semester"] == semester]
        lines: list[dict[str, Any]] = []
        shown: set[int] = set()

        def place(found: list[Row]) -> None:
            for row in found:
                lines.append(taken(row))
                shown.add(row["id"])

        # Beyond the current semester nothing is expected yet
        for course in sorted((c for c in catalogue if c["semester"] == semester <= current), key=lambda c: c["id"]):
            kind = course["kind"]
            if kind == "slot" and course["id"] in with_options:
                found = [r for r in here if r["slot_id"] == course["id"]]
                place(found)
                if not found and course["id"] not in filled:
                    lines.append(expected(course, semester, is_slot=True))
            elif kind in ("core", "slot", "activity", "summer") or (kind == "honours" and student["honours"]):
                # A slot with no options in the catalogue (an open elective) is graded as the slot itself
                found = [r for r in here if r["course_id"] == course["id"]]
                place(found)
                if not found and course["id"] not in recorded:
                    lines.append(expected(course, semester, is_slot=False))
        # Retakes, conditional courses, and anything taken outside its usual semester
        place([r for r in here if r["id"] not in shown])

        if semester < current:
            ungraded += sum(1 for line in lines if line["grade"] is None)
        registered = {line["course_id"] or line["slot_id"]: line["credits"] for line in lines if line["counts"]}
        semesters.append({"semester": semester, "credits": sum(registered.values()), "sgpa": grade_point_average(here, scale), "courses": lines})

    batch_semester = expected_semester(student["admission_year"], student["semesters"], today)
    return {
        "year": (current + 1) // 2,
        "expected_semester": batch_semester,
        "semesters_behind": max(0, batch_semester - current),
        **summarise(rows, scale),
        "ungraded": ungraded,
        "semesters": semesters,
    }
