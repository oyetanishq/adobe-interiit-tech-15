"""Semester Planning's registration window (api/planning_window.py): open inside a term's registration dates, both
days included; otherwise the next window to open, or none."""

from datetime import date

from api import planning_window

WINDOWS = {"2025-odd": (date(2025, 6, 23), date(2025, 7, 17)), "2025-even": (date(2025, 11, 26), date(2025, 12, 18))}


def at(day: str):
    return planning_window.window(date.fromisoformat(day), WINDOWS)


def test_open_inside_the_window_both_days_included():
    assert at("2025-11-26")["open"] and at("2025-11-26")["term_id"] == "2025-even"
    last = at("2025-12-18")
    assert last["open"] and last["days_left"] == 0


def test_between_windows_it_names_the_next_one():
    w = at("2025-08-04")
    assert w == {"open": False, "term_id": "2025-even", "opens": date(2025, 11, 26), "closes": date(2025, 12, 18), "days_until": 114}


def test_after_the_last_window_there_is_none():
    assert at("2026-01-01") == {"open": False, "term_id": None, "opens": None, "closes": None}


def test_the_seed_calendar_has_registration_before_teaching():
    from api.engine import kb

    spans = planning_window.registration()
    assert spans, "calendar.json has no registration dates"
    for term in kb().terms:
        if term.term_id in spans:
            opens, closes = spans[term.term_id]
            assert opens <= closes < term.teaching_start, term.term_id


def test_a_ranking_holds_every_course_on_offer_once():
    from api.routes.acads import ranking_problem

    offer = ["A", "B", "C"]
    assert ranking_problem(offer, ["C", "A", "B"]) is None
    assert ranking_problem(offer, ["A", "B"]) == "Rank every course on offer: 1 still missing."
    assert ranking_problem(offer, ["A", "A", "B", "C"]) == "A course appears more than once in the ranking."
    assert ranking_problem(offer, ["A", "B", "C", "Z"]) == "Z isn't on offer for this slot."
