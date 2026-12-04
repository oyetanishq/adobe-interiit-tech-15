"""B20: "today" and "now" on the app's clock (India unless the student's own zone is known), never the server's UTC."""

from __future__ import annotations

from datetime import UTC, date, datetime

from api import clock, engine


def test_the_zone_falls_back_to_the_apps() -> None:
    assert clock.zone().key == "Asia/Kolkata"
    assert clock.zone("Europe/London").key == "Europe/London"
    assert clock.zone("Not/AZone").key == "Asia/Kolkata"


def test_today_is_pinned_in_tests_and_real_today_is_not() -> None:
    assert engine.base_today() == clock.today() == date(2025, 8, 4)  # APP_TODAY, tests/conftest.py
    assert clock.real_today() == datetime.now(UTC).astimezone(clock.zone()).date()
