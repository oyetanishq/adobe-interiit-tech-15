"""B12: a backlog taken again this semester (an overload) is part of the term: it gets study time and its credits
count. Before, the record listed it but the roadmap never enrolled it."""

from __future__ import annotations

from api.engine import kb
from api.eligibility import overload_precheck
from api.roadmap.build import build_plan
from api.roadmap.enrol import courses_in, credit_checks
from api.roadmap.verify import verify
from tests.test_roadmap_readme import TODAY, s001

RETAKE = "CH4-01"  # Material Science, a semester-4 core course, taken again in semester 5


def semester_minutes(plan: dict, course_id: str) -> int:
    return sum(e["minutes"] for d in plan["days"] for e in d["entries"] if e["kind"] == "semester" and course_id in str(e))


def test_a_retake_is_enrolled_in_the_current_semester_only() -> None:
    k, p = kb(), {**s001(), "retakes": [RETAKE]}
    assert (RETAKE, "Material Science (taken again)", 11) in courses_in(k, p, 5)
    assert all(c[0] != RETAKE for c in courses_in(k, p, 6))
    assert credit_checks(k, p, TODAY)[0]["credits"] == credit_checks(k, s001(), TODAY)[0]["credits"] + 11


def test_a_retake_gets_study_time() -> None:
    k, p = kb(), {**s001(), "retakes": [RETAKE]}
    plan = build_plan(k, p, [], TODAY)
    assert semester_minutes(build_plan(k, s001(), [], TODAY), RETAKE) == 0 < semester_minutes(plan, RETAKE)
    assert verify(k, p, [], plan) == []


def test_running_in_the_other_parity_is_unknown_not_a_fail() -> None:
    """S1011 retook every backlog in the next semester, of the other parity; the assumed rule called each impossible."""
    args = {"in_term": False, "cgpa": 7.5, "credits_after": 60, "limit": {"max": 75}, "rule": None}
    offered = lambda sem, season: next(c for c in overload_precheck(semester=sem, season=season, **args)["checks"] if c["key"] == "offered")  # noqa: E731
    assert offered(6, "even")["pass"] is True
    assert offered(6, "odd")["pass"] is None and "usually runs in even terms" in offered(6, "odd")["detail"]
