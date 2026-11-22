import json
from pathlib import Path

import pytest

from conftest import COURSES, write_kb
from recmodel.kb import load_kb
from recmodel.record import academic_record

ROOT = Path(__file__).resolve().parents[1]

GRADES = {"P1": "A", "S1": "B", "S2": "C", "S5": "D"}


@pytest.fixture
def fifth(profile):
    """The test student moved to semester 5, with every earlier course graded."""
    profile["semester"] = 5
    profile["grades"] = dict(GRADES)
    return profile


def test_spi_and_cpi_are_worked_out_from_grades_and_credits(kb, fifth):
    record = academic_record(kb, fifth)
    assert record["year"] == 3
    assert [(s["semester"], s["credits"], s["spi"]) for s in record["semesters"]] == [
        (1, 12, 10.0),
        (2, 0, None),  # the test catalogue has no semester 2
        (3, 19, 7.16),  # (8 x 11 + 6 x 8) / 19
        (4, 11, 4.0),
        (5, 18, None),  # in progress: the core course and the elective slot, not the activity course
    ]
    assert record["cpi"] == 7.14  # (120 + 136 + 44) / 42
    assert record["credits_earned"] == 42
    assert (record["ungraded"], record["backlogs"], record["problems"]) == ([], [], [])


def test_an_earlier_course_without_a_grade_is_listed_and_this_semesters_are_not(kb, fifth):
    del fifth["grades"]["S2"]
    record = academic_record(kb, fifth)
    assert record["ungraded"] == ["S2"]
    assert {c["course_id"]: c["status"] for c in record["semesters"][-1]["courses"]} == {"C5": "in progress", "E5": "in progress", "A5": "in progress"}
    assert record["semesters"][2]["spi"] == 8.0  # only the graded course


def test_a_failed_course_is_a_backlog_and_earns_no_credits(kb, fifth):
    fifth["grades"]["S5"] = "F"
    record = academic_record(kb, fifth)
    assert record["backlogs"] == ["S5"]
    assert record["credits_earned"] == 31
    assert record["cpi"] == 6.1  # the failed course still counts in the average: (120 + 136 + 0) / 42


def test_an_activity_course_is_recorded_but_stays_out_of_credits_and_cpi(kb, fifth):
    fifth["semester"] = 6
    fifth["electives"] = {"E5": "E5-A"}
    fifth["grades"].update({"C5": "B", "E5-A": "A", "A5": "S"})
    record = academic_record(kb, fifth)
    sem5 = record["semesters"][4]
    assert (sem5["credits"], sem5["spi"]) == (18, 9.0)
    assert {"course_id": "A5", "name": "Sports", "credits": 5, "counts": False, "grade": "S", "status": "passed"} in sem5["courses"]
    assert record["credits_earned"] == 60
    fifth["grades"]["A5"] = "X"
    assert academic_record(kb, fifth)["backlogs"] == ["A5"]


def test_what_does_not_add_up_is_reported(kb, fifth):
    fifth["semester"] = 6
    fifth["electives"] = {"E5": "E5-A", "S1": "E5-B"}
    fifth["grades"].update({"C5": "Q", "E5-B": "A", "ZZ": "A"})
    record = academic_record(kb, fifth)
    assert record["problems"] == [
        "S1 is not an elective slot of x",
        "C5: grade Q is not in the grade scale",
        "E5-B has a grade but is not a course this student has taken",
        "ZZ has a grade but is not in the catalogue",
    ]
    assert record["ungraded"] == ["E5-A", "A5"]  # the elective taken and the activity course, both without a grade


def test_an_earlier_elective_slot_with_no_choice_is_reported(kb, fifth):
    fifth["semester"] = 6
    record = academic_record(kb, fifth)
    assert "semester 5: no course is recorded for the elective slot E5" in record["problems"]
    assert "E5" in record["ungraded"]


def test_one_course_cannot_fill_two_elective_slots(tmp_path, fifth):
    flexi = COURSES + "F4,x,4,Flexi core,3-0-0,9,slot,,\nF5,x,5,Flexi core,3-0-0,9,slot,,\nFX-A,x,4,Equipment design,3-0-0,9,option,F4;F5,\n"
    kb = load_kb(write_kb(tmp_path / "kb", files={"courses.csv": flexi}))
    fifth["electives"] = {"F4": "FX-A", "F5": "FX-A"}
    assert "FX-A is chosen for more than one elective slot" in academic_record(kb, fifth)["problems"]


def test_a_programme_outside_the_catalogue_has_no_record(kb, fifth):
    fifth["programme"] = "not-in-the-catalogue"
    record = academic_record(kb, fifth)
    assert record["semesters"] == [] and record["cpi"] is None
    assert record["problems"] == ["programme not-in-the-catalogue is not in the catalogue, so there is no record to work out"]


def test_without_a_grade_scale_the_courses_are_listed_and_no_average_is_given(tmp_path, fifth):
    kb = load_kb(write_kb(tmp_path / "kb", rules={"grades": {}}))
    record = academic_record(kb, fifth)
    assert record["cpi"] is None and record["semesters"][0]["spi"] is None
    assert record["semesters"][0]["courses"][0]["status"] == "graded"
    assert record["problems"] == ["rules.json has no grade scale, so SPI and CPI are not worked out"]


# ---- the real seed ----


def test_the_seed_student_is_in_semester_5_with_every_earlier_course_graded():
    kb = load_kb(ROOT / "seed")
    profile = json.loads((ROOT / "seed" / "students" / "S001.json").read_text())
    record = academic_record(kb, profile)
    assert (record["semester"], record["year"]) == (5, 3)
    assert (record["problems"], record["ungraded"], record["backlogs"]) == ([], [], [])
    # the four finished semesters, at the credits the course structure publishes (62 includes the 6-credit values course)
    assert [s["credits"] for s in record["semesters"]] == [62, 58, 62, 60, 57]
    assert [s["spi"] for s in record["semesters"]] == [7.45, 7.64, 7.29, 7.12, None]
    assert (record["cpi"], record["credits_earned"]) == (7.37, 242)
    graded = [c for s in record["semesters"][:4] for c in s["courses"]]
    assert len(graded) == len(profile["grades"]) == 31
    assert profile["grades"]["CH2-03"] == "B"  # the roadmap tests rely on the first programming course being passed
