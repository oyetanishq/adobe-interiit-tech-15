"""Minors and double majors (api/pathways.py): applied for between semester 4 and 5 only, one rule, and a goal fit
from the programme's courses. The window is checked on a calendar of known dates (the real one's): 2025-even ends 8
May 2026 and 2026-odd's teaching starts 17 July 2026."""

from __future__ import annotations

from datetime import date
from types import SimpleNamespace

import pytest

from api import fit, pathways
from api.engine import kb
from api.roadmap.kb import Term


def _term(term_id: str, start: date, end_from: date, end: date) -> Term:
    return Term(term_id, start, end_from, (start, start), (end_from, end), (), frozenset(), "odd" if term_id.endswith("odd") else "even")


CAL = SimpleNamespace(terms=[
    _term("2025-odd", date(2025, 7, 18), date(2025, 11, 14), date(2025, 11, 25)),
    _term("2025-even", date(2025, 12, 19), date(2026, 4, 27), date(2026, 5, 8)),
    _term("2026-odd", date(2026, 7, 17), date(2026, 11, 13), date(2026, 11, 24)),
    _term("2026-even", date(2027, 1, 8), date(2027, 5, 17), date(2027, 5, 28)),
])


def win(semester: int | None, today: date) -> dict:
    profile = {"programme": "btech_chemical"} if semester is None else {"programme": "btech_chemical", "semester": semester}
    return pathways.window(CAL, profile, today)


@pytest.mark.parametrize("semester", [4, 5])
def test_open_from_the_day_after_semester_4_ends_to_the_day_before_semester_5_starts(semester: int) -> None:
    """The profile may still say 4 in the break, or already 5: the same window either way."""
    assert win(semester, date(2026, 5, 9)) == {"open": True, "state": "open", "opens": date(2026, 5, 9), "closes": date(2026, 7, 16), "days_left": 68}
    assert win(semester, date(2026, 7, 16))["days_left"] == 0
    assert win(semester, date(2026, 7, 17))["state"] == "passed"
    if semester == 4:  # still in semester 4's end-sem exams
        assert win(semester, date(2026, 5, 8)) == {"open": False, "state": "not yet", "opens": date(2026, 5, 9), "closes": date(2026, 7, 16), "days_until": 1}


def test_closed_in_other_semesters() -> None:
    today = date(2026, 12, 5)
    assert win(3, today)["state"] == "not yet" and win(3, today)["opens"] == date(2027, 5, 29)
    assert win(5, today)["state"] == "passed"
    # semester 4 or 5 outside the calendar: the same season's term a whole number of years on, or back
    assert win(7, today) == {"open": False, "state": "passed", "opens": date(2025, 5, 9), "closes": date(2025, 7, 17)}
    assert win(2, today) == {"open": False, "state": "not yet", "opens": date(2028, 5, 29), "closes": date(2028, 7, 16), "days_until": 541}
    assert win(5, date(2025, 6, 1))["open"] is True
    assert win(None, today) == {"open": False, "state": "unknown", "opens": None, "closes": None}


def test_the_fit_is_the_courses_taken_together(monkeypatch: pytest.MonkeyPatch) -> None:
    """Each goal topic counts at the highest level any of the programme's courses teaches it (F-041, api/fit.py)."""
    goal = next(iter(kb().variants))
    monkeypatch.setattr(fit, "_needed_by_skill", lambda _v: {"a": {"t1": 2, "t2": 2}, "b": {"t3": 1}})
    monkeypatch.setitem(kb().course_topics, "X1", {"t1": 1, "t3": 1})
    monkeypatch.setitem(kb().course_topics, "X2", {"t1": 2})
    skills = [fit.Skill("a", "A", 0.5, None), fit.Skill("b", "B", 0.5, None)]
    assert fit.programme_fit(["X1"], goal, skills)["score"] == 0.625  # a: (1/2 + 0) / 2, b: 1
    assert fit.programme_fit(["X2"], goal, skills)["score"] == 0.25  # a: (1 + 0) / 2
    both = fit.programme_fit(["X1", "X2"], goal, skills)
    assert both["score"] == 0.75 and both["band"] == "HIGH" and both["why"].startswith("Covers 75% of what's left for your goal")
    # a skill already shown adds nothing: what is left is b
    assert fit.programme_fit(["X1", "X2"], goal, [fit.Skill("a", "A", 0.5, 0.0), fit.Skill("b", "B", 0.5, None)])["score"] == 1.0


def test_a_skill_no_course_on_file_teaches_counts_as_not_covered(monkeypatch: pytest.MonkeyPatch) -> None:
    """Scored over the whole goal, unlike one elective, which isn't scored when over 20% of the goal is unmapped."""
    goal = next(iter(kb().variants))
    monkeypatch.setattr(fit, "_needed_by_skill", lambda _v: {"a": {"t1": 1}, "c": {"t9": 1}})
    monkeypatch.setitem(kb().course_topics, "X1", {"t1": 1})
    skills = [fit.Skill("a", "A", 0.5, None), fit.Skill("c", "C", 0.5, None, mapped=False)]
    out = fit.programme_fit(["X1"], goal, skills)
    assert out["score"] == 0.5 and out["missing_weight"] == 0.5
    assert out["why"] == "Covers 50% of what's left for your goal, mostly through A. 50% of your goal is in skills no course on file teaches, counted as not covered."
    assert fit.elective_fit(skills, {"a": 1.0}, True)["band"] == "INSUFFICIENT_DATA"


def test_a_programmes_courses_are_its_own_list_else_its_departments() -> None:
    cse = next(m for m in kb().minors if m["department"] == "Computer Science and Engineering")
    ids, basis = pathways.courses_of(kb(), cse)
    assert basis == "department" and ids and all(kb().course_meta[c]["department"] == cse["department"] for c in ids)
    assert pathways.courses_of(kb(), {**cse, "courses": ids[:1]}) == (ids[:1], "listed")


def test_a_programme_with_no_course_in_the_catalogue_cant_be_scored() -> None:
    skills = fit.goal_skills("aiml:@data_scientist", {})
    out = fit.programme_fit([], "aiml:@data_scientist", skills)
    assert out["score"] is None and out["band"] == "INSUFFICIENT_DATA" and "can't be worked out" in out["why"]
    m = {"id": "x", "name": "X", "department": "Nowhere"}
    v = pathways.card(kb(), m, {"cgpa": 8.2}, out)
    assert v["fit_courses"] == [] and v["fit_basis"] == "department" and v["eligible"] is True
