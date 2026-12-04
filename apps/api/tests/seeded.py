"""Students for the tests, of two kinds.

- record_students(), record_courses(): eleven hand-written academic records (tests/fixtures/students, S1001 to S1011,
  with retakes, honours, weak passes and the roadmap engine's sample student), for the record and engine tests. They
  are test data only: the database seed doesn't have them.
- plain_students(): students of the database seed (data/seed/public) with no sample history (never onboarded), a few
  from each semester, for the database tests that log in as a student and set them up.
"""

from __future__ import annotations

import os
from functools import cache
from pathlib import Path
from typing import Any

from api.seedfiles import read_csv

FIXTURES = Path(__file__).parent / "fixtures" / "students"


def _seed(name: str) -> list[dict[str, str]]:
    return read_csv(Path(os.environ["SEED_DIR"]) / "public" / name)


def programmes() -> dict[str, int]:
    """programme id -> its number of semesters, from the seed."""
    return {r["id"]: int(r["semesters"]) for r in _seed("programmes.csv")}


def record_students() -> list[dict[str, Any]]:
    return [
        {"email": r["email"].lower(), "roll_no": r["roll_no"], "programme_id": r["programme"], "admission_year": int(r["admission_year"]),
         "current_semester": int(r["semester"]), "honours": r["honours"] == "true"}
        for r in read_csv(FIXTURES / "students.csv")
    ]


def record_courses() -> list[dict[str, Any]]:
    return [
        {"roll_no": r["roll_no"], "course_id": r["course_id"], "semester": int(r["semester"]), "attempt": int(r["attempt"] or 1),
         "slot_id": r["slot"] or None, "grade": r["grade"] or None}
        for r in read_csv(FIXTURES / "student_courses.csv")
    ]


@cache
def _plain(count: int) -> tuple[dict[str, Any], ...]:
    users = {r["id"]: r for r in _seed("users.csv") if r["role"] == "student" and not r["onboarded_at"]}
    by_semester: dict[int, list[dict[str, Any]]] = {}
    for s in _seed("students.csv"):
        if s["user_id"] in users:
            by_semester.setdefault(int(s["current_semester"]), []).append({
                "email": users[s["user_id"]]["email"], "roll_no": s["roll_no"], "programme_id": s["programme_id"],
                "admission_year": int(s["admission_year"]), "current_semester": int(s["current_semester"]), "honours": s["honours"] == "t",
            })
    out: list[dict[str, Any]] = []
    while len(out) < count and any(by_semester.values()):
        for sem in sorted(by_semester):
            if by_semester[sem] and len(out) < count:
                out.append(by_semester[sem].pop(0))
    return tuple(out)


def plain_students(count: int = 11) -> list[dict[str, Any]]:
    """`count` seeded students who never onboarded, taking one from each semester in turn."""
    return list(_plain(count))
