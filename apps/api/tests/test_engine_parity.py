"""The API and the roadmap engine each work out the academic record. They must agree on the seeded students.

The engine (apps/recommendation-model-v1) takes one grade per course, so it is given each course's latest
grade. Skipped when the engine's source is not next to this app.
"""

import sys
from datetime import date
from typing import Any

import pytest

from api import seedfiles
from api.record import build_record

from .conftest import ENGINE

sys.path.insert(0, str(ENGINE / "src"))
kb_module = pytest.importorskip("recmodel.kb")
record_module = pytest.importorskip("recmodel.record")

ROLL_NOS = [p["roll_no"] for p in seedfiles.student_profiles()]


def engine_profile(student: dict[str, Any], rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The seeded student in the shape the engine reads (see seed/students/S001.json there)."""
    latest: dict[str, dict[str, Any]] = {}
    for row in sorted(rows, key=lambda r: r["attempt"]):
        latest[row["course_id"]] = row
    return {
        "programme": student["programme_id"],
        "semester": student["current_semester"],
        "honours": student["honours"],
        "electives": {row["slot_id"]: course_id for course_id, row in latest.items() if row["slot_id"]},
        "grades": {course_id: row["grade"] for course_id, row in latest.items() if row["grade"]},
        "extra_courses": [course_id for course_id, row in latest.items() if row["kind"] == "conditional"],
    }


@pytest.fixture(scope="module")
def kb():
    return kb_module.load_kb(ENGINE / "seed")


@pytest.mark.parametrize("roll_no", ROLL_NOS)
def test_api_and_engine_agree(roll_no, seeded, catalogue, scale, kb):
    student, rows = seeded[roll_no]["student"], seeded[roll_no]["rows"]
    ours = build_record(student, catalogue, rows, scale, date(2026, 11, 22))
    theirs = record_module.academic_record(kb, engine_profile(student, rows))

    assert theirs["problems"] == []  # the seed record fits the catalogue
    assert ours["cpi"] == theirs["cpi"]
    assert ours["credits_earned"] == theirs["credits_earned"]
    assert ours["year"] == theirs["year"]
    assert sorted(b["course_id"] for b in ours["active_backlogs"]) == sorted(theirs["backlogs"])
    if all(row["attempt"] == 1 for row in rows):
        # With a retake the per-semester numbers differ by design: the engine files the new grade under the
        # course's usual semester, the API under the semester it was retaken in (where it is also registered).
        assert [s["credits"] for s in ours["semesters"]] == [s["credits"] for s in theirs["semesters"]]
        assert [s["spi"] for s in ours["semesters"]] == [s["spi"] for s in theirs["semesters"]]
