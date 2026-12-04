"""B10: one rule for a week of study time. Onboarding, Profile and the chat each had their own limits, an all-zero
week got through two of them, and onboarding's last step saved a roadmap that didn't fit."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest

from api import engine, tools
from api.hours import MAX_DAY_MINUTES, week_problem
from tests.test_plan_consent import _db, student  # noqa: F401 - the fixture is used by name


def test_the_rule() -> None:
    assert week_problem([60] * 7) is None and week_problem([MAX_DAY_MINUTES] * 7) is None
    assert week_problem([0] * 7) == "Give at least one day some time"
    assert week_problem([MAX_DAY_MINUTES + 5] + [0] * 6) == "Each day is between 0 and 8 hours"
    assert week_problem([-5] + [60] * 6) and week_problem([60] * 6)


def test_every_way_in_uses_it(student: dict[str, Any]) -> None:
    c, uid = student["client"], student["id"]
    for path in ("/api/me/onboarding/settings", "/api/me/profile/week/preview"):
        method = c.put if path.endswith("settings") else c.post
        assert method(path, json={"weekday_minutes": [0] * 7}).status_code == 422, path
        assert method(path, json={"weekday_minutes": [600] + [60] * 6}).status_code == 422, path
    with _db() as db:
        engine.update_settings(db, uid, weekday_minutes=[60, 0, 0, 0, 0, 0, 0])
        with pytest.raises(tools.ToolError, match="at least one day"):
            tools.propose(db, uid, "set_hours", {"mon": 0})
        with pytest.raises(tools.ToolError, match="between 0 and 8"):
            tools.propose(db, uid, "set_hours", {"mon": 10})


def test_onboarding_does_not_save_a_roadmap_that_does_not_fit(student: dict[str, Any]) -> None:
    c, uid = student["client"], student["id"]
    with _db() as db:
        db.execute("DELETE FROM plans WHERE user_id = %s", (uid,))
        engine.update_settings(db, uid, hard_date=engine.today_for(db, uid) + timedelta(days=10), mode="full", weekday_minutes=[30] * 7)
    r = c.post("/api/me/onboarding/finish")
    assert r.status_code == 409 and "doesn't fit" in r.json()["detail"]
    with _db() as db:
        assert engine.current_plan(db, uid) is None
        engine.update_settings(db, uid, mode="compress", hard_date=engine.today_for(db, uid) + timedelta(days=400), weekday_minutes=[180] * 7)
    assert c.post("/api/me/onboarding/finish").status_code == 200
