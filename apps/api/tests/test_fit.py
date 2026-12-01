"""Strategy B10 (api/fit.py): elective goal fit weighted by the remaining gap (handoff F-041), the semester workload
ratio (F-042), and Studio's "For you" order, which uses the same fit as the Opportunities page."""

from datetime import date

import pytest

from api import fit, opportunity_fit
from api.engine import kb
from api.routes.acads import draft_workload
from api.routes.studio import _by_goal


def skills(*rows):
    """(id, necessity, gap, mapped) rows, weights normalised as goals.json necessities are."""
    total = sum(r[1] for r in rows)
    return [fit.Skill(r[0], r[0].upper(), r[1] / total, r[2], r[3] if len(r) > 3 else True) for r in rows]


# ---------------------------------------------------------------- F-041


def test_handoff_example_weights_6_4_coverage_8_3_gives_060_medium():
    out = fit.elective_fit(skills(("a", 60, None), ("b", 40, None)), {"a": 0.8, "b": 0.3}, has_syllabus=True)
    assert out["score"] == pytest.approx(0.60)
    assert out["band"] == "MEDIUM"
    assert [r["skill_id"] for r in out["reasons"]] == ["a", "b"]
    assert [r["share"] for r in out["reasons"]] == [0.48, 0.12]  # each skill's part of the score


@pytest.mark.parametrize(("score", "band"), [(0.75, "HIGH"), (0.7499, "MEDIUM"), (0.45, "MEDIUM"), (0.4499, "LOW")])
def test_bands(score, band):
    assert fit.band(score) == band


def test_only_two_reasons_largest_first():
    out = fit.elective_fit(skills(("a", 10, None), ("b", 50, None), ("c", 40, None)), {"a": 1, "b": 1, "c": 1}, True)
    assert out["score"] == pytest.approx(1.0) and out["band"] == "HIGH"
    assert [r["skill_id"] for r in out["reasons"]] == ["b", "c"]


def test_more_than_a_fifth_of_the_goal_unmapped_is_insufficient_data():
    out = fit.elective_fit(skills(("a", 75, None), ("b", 25, None, False)), {"a": 1.0}, True)
    assert out["band"] == "INSUFFICIENT_DATA" and out["score"] is None and out["missing_weight"] == 0.25


def test_a_fifth_unmapped_is_still_scored_over_the_mapped_skills():
    out = fit.elective_fit(skills(("a", 80, None), ("b", 20, None, False)), {"a": 0.5}, True)
    assert out["band"] == "MEDIUM" and out["score"] == pytest.approx(0.5) and out["missing_weight"] == 0.2


def test_a_course_with_no_syllabus_is_insufficient_data():
    out = fit.elective_fit(skills(("a", 60, None), ("b", 40, None)), {}, has_syllabus=False)
    assert out["band"] == "INSUFFICIENT_DATA" and out["missing_weight"] == 1.0


def test_mastered_skills_are_discounted():
    # a is mastered (gap 0): a course on a closes nothing left; one on b closes all of it
    goal = skills(("a", 60, 0.0), ("b", 40, None))
    on_a = fit.elective_fit(goal, {"a": 1.0}, True)
    on_b = fit.elective_fit(goal, {"b": 1.0}, True)
    assert on_a["score"] == 0 and on_a["band"] == "LOW"
    assert on_b["score"] == pytest.approx(1.0) and on_b["band"] == "HIGH"
    # half mastered: the remaining gap weighs a at 0.6 x 0.5 = 0.3 against b's 0.4
    half = skills(("a", 60, 0.5), ("b", 40, 1.0))
    assert fit.elective_fit(half, {"a": 1.0}, True)["score"] == pytest.approx(0.3 / 0.7, abs=1e-3)


def test_everything_mastered_scores_zero_and_says_so():
    out = fit.elective_fit(skills(("a", 60, 0.0), ("b", 40, 0.0)), {"a": 1.0}, True)
    assert out["score"] == 0 and "already" in out["why"]


def test_coverage_gives_partial_credit_by_level():
    needed = {"a": {"t1": 2, "t2": 2}, "b": {"t3": 3}}
    assert fit.coverage({"t1": 2, "t2": 1, "t3": 3}, needed) == {"a": pytest.approx(0.75), "b": pytest.approx(1.0)}
    assert fit.coverage({"t1": 3}, needed) == {"a": pytest.approx(0.5), "b": 0.0}  # above the need counts as the need


def test_goal_weights_from_the_catalogue_sum_to_one():
    for vid in kb().variants:
        assert sum(k.weight for k in fit.goal_skills(vid, {})) == pytest.approx(1.0)


# ---------------------------------------------------------------- F-042


def test_handoff_workload_example_is_over_capacity():
    out = fit.workload([("x", 3.0), ("y", 4.0)], 8.0)
    assert out["ratio"] == 1.05 and out["status"] == "OVER CAPACITY" and out["hours"] == 8.4


@pytest.mark.parametrize(("hours", "status"), [(8.0, "LOW LOAD"), (8.4, "WATCH"), (10.0, "WATCH"), (10.1, "OVER CAPACITY")])
def test_workload_bands(hours, status):
    assert fit.workload([("x", hours)], 12.0)["status"] == status  # 1.2 x 8 / 12 = 0.80, 1.2 x 10 / 12 = 1.0


def test_workload_unknown_and_zero_capacity():
    assert fit.workload([("x", 3.0), ("y", None)], 8.0)["status"] == "UNKNOWN"
    assert fit.workload([("x", 3.0)], None)["status"] == "UNKNOWN"
    assert fit.workload([("x", 3.0)], 0)["status"] == "OVER CAPACITY"
    assert fit.workload([("x", 0.0)], 0)["status"] == "NONE"


def test_weekly_hours_from_ltp():
    assert fit.weekly_hours("3-0-0") == 6
    assert fit.weekly_hours("3-1-2") == 7
    assert fit.weekly_hours("0-0-10") == 0
    assert fit.weekly_hours("") is None and fit.weekly_hours("x-y-z") is None


def test_the_catalogue_credit_rule_holds_for_every_course():
    """The weekly-hours estimate rests on credits = 3L + 2T + P: the hours in class plus 2L + T outside it."""
    for c in kb().courses.values():
        if c.ltp:
            lec, tut, lab = (int(x) for x in c.ltp.split("-"))
            assert c.credits == 3 * lec + 2 * tut + lab, c.course_id


def test_draft_workload_counts_the_draft_pick_overloads_and_no_shortlist():
    view = {
        "courses": [
            {"course_id": "CH5-01", "slot_id": None, "ltp": "3-1-0"},
            {"course_id": "SLOT", "slot_id": "SLOT", "ltp": "3-0-0"},
            {"course_id": "REG", "slot_id": "REG-SLOT", "ltp": "2-1-0"},
        ],
        "electives": {"this_term": [{"slot_id": "SLOT", "source": None}, {"slot_id": "REG-SLOT", "source": "registered"}]},
        "backlogs": [{"course_id": "BACK", "weekly_hours": 4.0}],
        "capacity_hours": 25.0,
    }
    pick = next(c for c in kb().courses.values() if c.kind == "option" and c.ltp == "2-1-0")
    out = draft_workload(view, [(pick.course_id, "SLOT"), ("SHORTLISTED", None)], ["BACK"])
    ids = [c["course_id"] for c in out["courses"]]
    assert ids == ["CH5-01", pick.course_id, "REG", "BACK"]
    assert out["course_hours"] == fit.weekly_hours(kb().courses["CH5-01"].ltp) + 5 + 5 + 4


# ---------------------------------------------------------------- Studio


def test_item_fit_is_the_opportunities_goal_fit():
    goal = skills(("a", 60, 0.2), ("b", 30, None), ("c", 10, 0.9))
    s = opportunity_fit.Student(
        today=date(2026, 1, 5),
        goal_name="Goal",
        goal_domain="d",
        skills={k.skill_id: opportunity_fit.GoalSkill(k.skill_id, k.name, k.weight, k.gap, []) for k in goal},
    )
    for uses in (["a"], ["b", "c"], ["a", "b", "c"], ["z"]):
        theirs = opportunity_fit.score({"domain": "d", "exercises": uses}, s)["fit"]
        assert fit.item_fit(goal, uses)["score"] == pytest.approx(theirs, abs=1e-3)


def test_studio_orders_by_remaining_gap_not_by_count():
    goal = skills(("a", 60, 0.0), ("b", 30, None), ("c", 10, None))
    items = [
        {"id": "two-mastered", "goal_skills": 2, "fit": fit.item_fit(goal, ["a", "c"])},
        {"id": "one-open", "goal_skills": 1, "fit": fit.item_fit(goal, ["b"])},
        {"id": "none", "goal_skills": 0, "fit": fit.item_fit(goal, [])},
        {"id": "no-goal", "goal_skills": 0, "fit": None},
    ]
    assert [x["id"] for x in _by_goal(items)] == ["one-open", "two-mastered", "none", "no-goal"]
