"""The academic record, checked on the seeded students and a few hand-built cases."""

from datetime import date
from typing import Any

from api.record import build_record, expected_semester

TODAY = date(2026, 11, 22)  # odd term of 2026-27: the 2024 batch is in semester 5


def record(seeded, catalogue, scale, roll_no: str, today: date = TODAY) -> dict[str, Any]:
    return build_record(seeded[roll_no]["student"], catalogue, seeded[roll_no]["rows"], scale, today)


def lines(rec: dict[str, Any], semester: int) -> dict[str, list[dict[str, Any]]]:
    """A semester's lines by course id, or by slot id for a slot with nothing chosen."""
    out: dict[str, list[dict[str, Any]]] = {}
    for line in rec["semesters"][semester - 1]["courses"]:
        out.setdefault(line["course_id"] or line["slot_id"], []).append(line)
    return out


def test_expected_semester_follows_the_academic_year():
    assert expected_semester(2024, 8, date(2026, 11, 22)) == 5
    assert expected_semester(2024, 8, date(2027, 1, 10)) == 6  # even term of the same academic year
    assert expected_semester(2024, 8, date(2027, 7, 1)) == 7
    assert expected_semester(2026, 8, date(2026, 8, 1)) == 1


def test_expected_semester_stays_inside_the_programme():
    assert expected_semester(2019, 8, TODAY) == 8  # should have graduated
    assert expected_semester(2027, 8, TODAY) == 1  # not admitted yet


def test_on_track_student(seeded, catalogue, scale):
    # S1001 carries the roadmap engine's original sample student S001; the numbers are what the engine printed for it
    rec = record(seeded, catalogue, scale, "S1001")
    assert rec["cgpa"] == 7.37
    assert rec["credits_earned"] == 242
    assert [s["sgpa"] for s in rec["semesters"]] == [7.45, 7.63, 7.29, 7.11, None]  # cut to two places, not rounded (B24)
    assert [s["credits"] for s in rec["semesters"]] == [62, 58, 62, 60, 57]
    assert rec["active_backlogs"] == rec["total_backlogs"] == []
    assert (rec["year"], rec["expected_semester"], rec["semesters_behind"], rec["ungraded"]) == (3, 5, 0, 0)


def test_current_semester_lists_what_the_catalogue_expects(seeded, catalogue, scale):
    current = lines(record(seeded, catalogue, scale, "S1001"), 5)
    assert current["CH5-01"][0]["status"] == "in progress" and current["CH5-01"][0]["row_id"] is None  # core, nothing recorded
    assert current["CH5-DE1-B"][0]["slot_id"] == "CH5-DE1" and current["CH5-DE1-B"][0]["status"] == "in progress"  # a chosen elective
    assert current["CH5-OE1"][0]["course_id"] == "CH5-OE1"  # an open elective has no options, so it is its own line
    assert "CH5-DE1" not in current  # the slot itself is not listed once it is filled
    assert "CH5-H1" not in current  # honours project: not an honours student


def test_honours_student_gets_the_honours_course(seeded, catalogue, scale):
    assert "CH5-H1" in lines(record(seeded, catalogue, scale, "S1002"), 5)


def test_active_backlog(seeded, catalogue, scale):
    rec = record(seeded, catalogue, scale, "S1003")
    assert [b["course_id"] for b in rec["active_backlogs"]] == ["CH2-04"]
    assert [b["course_id"] for b in rec["total_backlogs"]] == ["CH2-04"]
    assert lines(rec, 2)["CH2-04"][0]["status"] == "failed"
    assert "CH1-04" in lines(rec, 1)  # the conditional course they took


def test_cleared_backlog_counts_in_the_total_only(seeded, catalogue, scale):
    rec = record(seeded, catalogue, scale, "S1004")
    assert rec["active_backlogs"] == []
    assert [b["course_id"] for b in rec["total_backlogs"]] == ["CH1-08"]
    # each attempt is listed in the semester it was taken
    assert [(line["attempt"], line["status"]) for line in lines(rec, 1)["CH1-08"]] == [(1, "failed")]
    assert [(line["attempt"], line["status"]) for line in lines(rec, 3)["CH1-08"]] == [(2, "passed")]


def test_retake_replaces_the_fail_in_cgpa(seeded, catalogue, scale):
    student, rows = seeded["S1004"]["student"], seeded["S1004"]["rows"]
    cleared = build_record(student, catalogue, rows, scale, TODAY)
    never_retaken = build_record(student, catalogue, [r for r in rows if r["attempt"] == 1], scale, TODAY)
    assert cleared["cgpa"] > never_retaken["cgpa"]
    assert cleared["credits_earned"] == never_retaken["credits_earned"] + 11  # Engineering Thermodynamics
    # the semester it was failed in keeps the fail
    assert cleared["semesters"][0]["sgpa"] == never_retaken["semesters"][0]["sgpa"]


def test_year_back(seeded, catalogue, scale):
    rec = record(seeded, catalogue, scale, "S1005")
    assert (rec["expected_semester"], rec["semesters_behind"]) == (7, 2)  # 2023 batch, still in semester 5
    assert [b["course_id"] for b in rec["active_backlogs"]] == ["CH4-05"]
    assert sorted(b["course_id"] for b in rec["total_backlogs"]) == ["CH3-02", "CH3-03", "CH3-04", "CH4-05"]
    # a course repeated in the same semester is two lines but is registered once
    assert len(lines(rec, 3)["CH3-02"]) == 2
    assert rec["semesters"][2]["credits"] == 62
    assert lines(rec, 5)["CH5-DE1"][0]["status"] == "not chosen"


def test_first_year_with_no_grades(seeded, catalogue, scale):
    rec = record(seeded, catalogue, scale, "S1006")
    assert rec["cgpa"] is None and rec["credits_earned"] == 0 and rec["ungraded"] == 0
    assert len(rec["semesters"]) == 1
    assert {line["status"] for line in rec["semesters"][0]["courses"]} == {"in progress"}
    assert "CH1-04" not in lines(rec, 1)  # conditional: listed only once it is recorded


def test_missing_grades_of_earlier_semesters_are_counted(catalogue, scale):
    student = {"admission_year": 2025, "current_semester": 3, "honours": False, "semesters": 8}
    rec = build_record(student, catalogue, [], scale, TODAY)
    assert rec["ungraded"] == 9 + 7  # semester 1: nine courses; semester 2: six courses and the humanities slot
    assert lines(rec, 1)["CH1-05"][0]["status"] == "ungraded"
    assert lines(rec, 2)["CH2-HU"][0]["status"] == "not chosen"
    assert lines(rec, 3)["CH3-01"][0]["status"] == "in progress"


def test_activity_and_pass_fail_courses_stay_out_of_the_averages(catalogue, scale):
    student = {"admission_year": 2026, "current_semester": 1, "honours": False, "semesters": 8}

    def row(row_id: int, course_id: str, grade: str) -> dict[str, Any]:
        course = next(c for c in catalogue if c["id"] == course_id)
        return {"id": row_id, "course_id": course_id, "semester": 1, "attempt": 1, "slot_id": None, "grade": grade, "source": "admin", **course}

    rec = build_record(student, catalogue, [row(1, "CH1-02", "X"), row(2, "CH1-05", "B")], scale, TODAY)
    assert rec["cgpa"] == 8.0  # the failed activity course has no points
    assert rec["credits_earned"] == 13
    assert [b["course_id"] for b in rec["active_backlogs"]] == ["CH1-02"]  # but failing it is still a backlog


def test_rows_beyond_the_current_semester_are_still_shown(catalogue, scale):
    # The API refuses these, but a row edited straight into the database must not vanish from the record
    student = {"admission_year": 2026, "current_semester": 1, "honours": False, "semesters": 8}
    course = next(c for c in catalogue if c["id"] == "CH2-03")
    row = {"id": 1, "course_id": "CH2-03", "semester": 2, "attempt": 1, "slot_id": None, "grade": "A", "source": "admin", **course}
    rec = build_record(student, catalogue, [row], scale, TODAY)
    assert [line["course_id"] for line in rec["semesters"][1]["courses"]] == ["CH2-03"]  # nothing else is expected there yet
    assert rec["cgpa"] == 10.0


def test_cgpa_is_cut_to_two_places_never_rounded_up():
    """B24: rounded, 6.995 showed as 7.00 and passed a 7.0 CGPA floor."""
    from api.record import grade_point_average, two_places

    assert two_places(6.995) == 6.99 and two_places(6.9999) == 6.99
    assert two_places(7.0) == 7.0 and two_places(20 / 3) == 6.66
    assert two_places(0.7 * 10) == 7.0  # float noise is not cut down to 6.99
    scale = {"A": {"points": 7, "passes": True}, "B": {"points": 6.99, "passes": True}}
    rows = [{"course_id": "X", "grade": "A", "credits": 1, "kind": "core", "semester": 1, "attempt": 1},
            {"course_id": "Y", "grade": "B", "credits": 1, "kind": "core", "semester": 1, "attempt": 1}]
    gpa = grade_point_average(rows, scale)  # 6.995 exactly
    assert gpa == 6.99 and not gpa >= 7.0
