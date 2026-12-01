"""Minimal-change repair (strategy B2, handoff F-087): compress keeps each module's form from the student's
current plan where it can, and the disruption score J measures what a replan moves in the next 14 days.
The engine runs on the seed files, with a made-up student. No database."""

from datetime import date, timedelta

from api.engine import kb
from api.roadmap.build import build_plan, previous_forms
from api.roadmap.replan import disruption
from api.roadmap.verify import verify

from tests.test_evidence import TODAY, profile


def tight(hard: str = "2025-12-01") -> dict:
    p = profile()
    p["goal"]["hard_date"] = hard
    return p


def changed(a: dict, b: dict) -> int:
    fa, fb = previous_forms(a), previous_forms(b)
    return sum(fa.get(m) != fb.get(m) for m in set(fa) | set(fb))


def test_compress_keeps_the_forms_the_student_accepted() -> None:
    first = build_plan(kb(), tight(), [], TODAY, mode="compress")
    assert first["cuts"], "the date must be tight enough to force cuts"
    later = TODAY + timedelta(days=9)  # nine days lost: less time, so more has to go
    fresh = build_plan(kb(), tight(), [], later, mode="compress")
    stable = build_plan(kb(), tight(), [], later, mode="compress", previous=first)
    assert changed(first, stable) <= changed(first, fresh)
    assert verify(kb(), tight(), [], stable) == []


def test_same_day_rebuild_with_previous_changes_nothing() -> None:
    first = build_plan(kb(), tight(), [], TODAY, mode="compress")
    again = build_plan(kb(), tight(), [], TODAY, mode="compress", previous=first)
    assert changed(first, again) == 0
    assert disruption(first, again, TODAY) == {"score": 0.0, "band": "minor"}


def plan(modules: dict, cuts: list | None = None) -> dict:
    return {"modules": modules, "cuts": cuts or []}


def test_disruption_counts_weighted_days_and_drops_in_the_next_two_weeks() -> None:
    today = date(2026, 1, 5)
    before = plan(
        {
            "a": {"first_day": "2026-01-06", "weight": 1.0},
            "b": {"first_day": "2026-01-08", "weight": 0.5},
            "c": {"first_day": "2026-01-10", "weight": 0.6},
            "far": {"first_day": "2026-03-01", "weight": 1.0},  # past the 14-day horizon: not counted
        }
    )
    after = plan(
        {"a": {"first_day": "2026-01-07", "weight": 1.0}, "b": {"first_day": "2026-01-10", "weight": 0.5}, "far": {"first_day": "2026-03-20", "weight": 1.0}},
        cuts=[{"module_id": "c", "weight": 0.6, "action": "dropped"}],
    )
    # a moves 1 day (1.0), b moves 2 days (0.5 x 2 = 1.0), c is dropped (3 x 0.6 = 1.8)
    assert disruption(before, after, today) == {"score": 3.8, "band": "moderate"}
