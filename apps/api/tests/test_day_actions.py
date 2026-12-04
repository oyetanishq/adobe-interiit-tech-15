"""Home's "Lighter today" and "Day off": one-tap previews, the same as the chat's. Needs the throwaway database."""

from __future__ import annotations

from typing import Any

from api import engine
from tests.test_plan_consent import _db, student  # noqa: F401 - the fixture is used by name


def test_a_day_off_is_a_card_then_a_quiet_day(student: dict[str, Any]) -> None:
    c = student["client"]
    with _db() as db:
        engine.update_settings(db, student["id"], breaks=[])  # the seeded student may keep one from an earlier run
        today = engine.today_for(db, student["id"]).isoformat()
    card = c.post("/api/me/knows/propose", json={"tool": "add_break", "args": {"from": today, "to": today, "reason": "day off"}})
    assert card.status_code == 200, card.text
    assert card.json()["status"] == "pending", card.json()
    assert c.get("/api/me/dashboard").json()["break_today"] is None  # nothing changes until it is accepted
    assert c.post(f"/api/me/proposals/{card.json()['id']}", json={"accept": True}).status_code == 200
    view = c.get("/api/me/dashboard").json()
    assert view["break_today"] == {"to": today, "reason": "day off"}
    again = c.post("/api/me/knows/propose", json={"tool": "add_break", "args": {"from": today, "to": today}})
    assert again.status_code == 409 and "already a day off" in again.json()["detail"]


def test_a_lighter_day_is_a_card_or_says_why_not(student: dict[str, Any]) -> None:
    r = student["client"].post("/api/me/knows/propose", json={"tool": "lighter_day", "args": {}})
    if r.status_code == 409:
        assert "optional" in r.json()["detail"]
    else:
        assert r.status_code == 200 and r.json()["status"] in ("pending", "impossible")
        assert r.json()["tool"] == "lighter_day"


def test_only_the_listed_changes_come_through_here(student: dict[str, Any]) -> None:
    assert student["client"].post("/api/me/knows/propose", json={"tool": "remove_track", "args": {}}).status_code == 422
