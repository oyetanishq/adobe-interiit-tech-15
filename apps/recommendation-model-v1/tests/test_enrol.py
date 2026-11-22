import csv
import json
from datetime import date
from pathlib import Path

import pytest

from conftest import CALENDAR_TWO_TERMS, entries, write_kb
from recmodel.build import build_plan
from recmodel.enrol import courses_in, credit_checks, enrolment, semester_by_term
from recmodel.kb import load_kb
from recmodel.verify import verify

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def kb2(tmp_path):
    return load_kb(write_kb(tmp_path / "kb", calendar=CALENDAR_TWO_TERMS))


def ids(courses):
    return [c[0] for c in courses]


def test_the_profile_semester_is_anchored_to_the_term_of_the_same_season(kb2, profile):
    assert semester_by_term(kb2, profile, date(2025, 8, 20)) == {"T1": 3, "T2": 4}
    # a profile that still says 3 during the even term means semester 3 just ended
    assert semester_by_term(kb2, profile, date(2026, 1, 20)) == {"T1": 3, "T2": 4}
    # in the break between the terms, 3 is the term behind and 4 is the term ahead
    assert semester_by_term(kb2, profile, date(2025, 12, 1)) == {"T1": 3, "T2": 4}
    profile["semester"] = 4
    assert semester_by_term(kb2, profile, date(2025, 12, 1)) == {"T1": 3, "T2": 4}
    profile["semester"] = 5
    assert semester_by_term(kb2, profile, date(2025, 8, 20)) == {"T1": 5, "T2": 6}


def test_core_courses_come_from_the_catalogue(kb, profile):
    assert ids(courses_in(kb, profile, 3)) == ["S1", "S2"]
    assert ids(courses_in(kb, profile, 1)) == ["P1"]
    assert courses_in(kb, profile, 9) == []  # past the last semester
    profile["programme"] = "not-in-the-catalogue"
    assert courses_in(kb, profile, 3) is None


def test_an_elective_slot_shows_the_choice_or_itself_while_undecided(kb, profile):
    undecided = courses_in(kb, profile, 5)
    assert ("E5", "Elective (not chosen yet)", 9) in undecided
    profile["electives"] = {"E5": "E5-B"}
    chosen = courses_in(kb, profile, 5)
    assert ("E5-B", "Polymers", 9) in chosen and "E5" not in ids(chosen)
    assert "E5-A" not in ids(chosen)  # the option not taken never appears
    profile["electives"] = {"E5": "S1"}
    with pytest.raises(ValueError, match="not an option"):
        courses_in(kb, profile, 5)


def test_honours_conditional_and_activity_courses(kb, profile):
    assert ids(courses_in(kb, profile, 5)) == ["C5", "E5"]  # no honours project, no sports
    profile["honours"] = True
    assert "H5" in ids(courses_in(kb, profile, 5))
    assert "S3" not in ids(courses_in(kb, profile, 3))
    profile["extra_courses"] = ["S3"]
    assert ids(courses_in(kb, profile, 3)) == ["S1", "S2", "S3"]


def test_a_roadmap_over_two_terms_uses_each_semesters_courses(kb2, profile, today):
    profile["goal"]["hard_date"] = "2026-01-31"
    profile["hours"] = {"teaching_day_minutes": 60, "free_day_minutes": 60}  # slow enough to run into the next term
    plan = build_plan(kb2, profile, [], today)
    by_term = {"T1": set(), "T2": set()}
    for day, e in entries(plan, "semester"):
        by_term["T1" if day < "2025-12-01" else "T2"].add(e["course_id"])
    assert by_term == {"T1": {"S1", "S2"}, "T2": {"S5"}}
    assert verify(kb2, profile, [], plan) == []


def test_a_programme_outside_the_catalogue_still_keeps_semester_time(kb, profile, today):
    profile["programme"] = "not-in-the-catalogue"
    plan = build_plan(kb, profile, [], today)
    first = plan["days"][0]
    assert first["minutes"]["semester"] == 90
    assert {e["title"] for _, e in entries(plan, "semester")} == {"Semester courses (not in the catalogue): self-study"}
    assert verify(kb, profile, [], plan) == []


# ---- the real catalogue ----


def test_seed_catalogue_matches_the_published_credit_totals():
    rows = list(csv.DictReader((ROOT / "seed" / "courses.csv").open()))
    assert {int(r["semester"]) for r in rows} == set(range(1, 9))
    slots = {r["course_id"] for r in rows if r["kind"] == "slot"}
    for r in rows:
        lecture, tutorial, practical = map(int, r["ltp"].split("-"))
        assert int(r["credits"]) == 3 * lecture + 2 * tutorial + practical, r["course_id"]
        for slot in filter(None, r["slots"].split(";")):
            assert slot in slots, r["course_id"]
    degree = sum(int(r["credits"]) for r in rows if r["kind"] in ("core", "slot", "summer"))
    honours = sum(int(r["credits"]) for r in rows if r["kind"] == "honours")
    assert (degree, degree + honours) == (460, 480)
    assert len({r["course_id"] for r in rows}) == len(rows)


def test_seed_student_stores_no_course_list_and_gets_the_right_courses():
    kb = load_kb(ROOT / "seed")
    profile = json.loads((ROOT / "seed" / "students" / "S001.json").read_text())
    assert "terms" not in profile
    enrolled = enrolment(kb, profile, date(2025, 8, 4))
    # semester 5: the core courses, the two electives chosen, and the open elective slot, which is still undecided
    assert ids(enrolled["2025-odd"]) == ["CH5-01", "CH5-02", "CH5-03", "CH5-04", "CH5-05", "CH-FX-A", "CH5-DE1-B", "CH5-OE1"]
    assert "CH6-FX" in ids(enrolled["2025-even"])  # next semester's flexi core slot, not chosen yet
    # the credits match the totals the course structure publishes for semesters 5 and 6
    assert [(c["term_id"], c["credits"]) for c in credit_checks(kb, profile, date(2025, 8, 4))] == [("2025-odd", 57), ("2025-even", 61)]
    for semester in range(1, 9):
        assert courses_in(kb, profile, semester)


# ---- credit limits ----

LIMITS = {
    "programmes": {
        "x": {
            "credits_per_semester": [
                {"if": {"honours": True}, "min": 15, "max": 30, "source": "test rule 2"},
                {"if": {}, "min": 15, "max": 20, "source": "test rule 1"},
            ]
        }
    }
}


def test_without_a_recorded_limit_the_check_says_so_and_passes(kb, profile, today):
    plan = build_plan(kb, profile, [], today)
    assert plan["rule_checks"] == [{"term_id": "T1", "credits": 19, "min": None, "max": None, "status": "no limit recorded", "source": None}]
    assert verify(kb, profile, [], plan) == []


def test_a_registration_over_the_limit_is_flagged(tmp_path, profile, today):
    kb = load_kb(write_kb(tmp_path / "kb", rules=LIMITS))
    plan = build_plan(kb, profile, [], today)  # S1 + S2 = 19 credits, limit 20
    assert plan["rule_checks"][0]["status"] == "ok" and plan["rule_checks"][0]["source"] == "test rule 1"
    assert verify(kb, profile, [], plan) == []
    profile["extra_courses"] = ["S3"]  # 22 credits
    over = build_plan(kb, profile, [], today)
    assert over["rule_checks"][0]["status"] == "over"
    assert verify(kb, profile, [], over) == ["T1: 22 credits registered, over the limit of 20"]


def test_the_limit_that_applies_depends_on_the_students_standing(tmp_path, profile, today):
    kb = load_kb(write_kb(tmp_path / "kb", rules=LIMITS))
    profile["extra_courses"] = ["S3"]
    profile["honours"] = True  # the honours row allows 30
    plan = build_plan(kb, profile, [], today)
    assert plan["rule_checks"][0] == {"term_id": "T1", "credits": 22, "min": 15, "max": 30, "status": "ok", "source": "test rule 2"}


def test_a_registration_under_the_minimum_is_flagged(tmp_path, profile, today):
    low = {"programmes": {"x": {"credits_per_semester": [{"if": {}, "min": 25, "max": 40}]}}}
    kb = load_kb(write_kb(tmp_path / "kb", rules=low))
    plan = build_plan(kb, profile, [], today)
    assert verify(kb, profile, [], plan) == ["T1: 19 credits registered, under the minimum of 25"]
