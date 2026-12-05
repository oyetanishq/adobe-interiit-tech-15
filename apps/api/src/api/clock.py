"""The app's clock (B20 in docs/personalisation/tradeoffs_and_adaptation.md). The server runs in UTC (Cloud Run) while the students
are in India, so date.today() on the server turned over at 5:30 in the morning there, and a "today" counted on
Postgres' now() did the same. Every today and now goes through here instead: on the student's own timezone when it
is known (the browser reports it, learner_settings.routine.tz), else APP_TZ (Asia/Kolkata unless set).
APP_TODAY pins the date for the tests; real_today() ignores it, for dates that must match row timestamps."""

from __future__ import annotations

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from api.config import get_settings


def zone(name: str | None = None) -> ZoneInfo:
    """The named IANA zone when it is valid, else the app's."""
    for n in (name, get_settings().app_tz):
        if isinstance(n, str) and n:
            try:
                return ZoneInfo(n)
            except (ZoneInfoNotFoundError, ValueError):
                continue
    return ZoneInfo("UTC")


def now(tz: str | None = None) -> datetime:
    return datetime.now(UTC).astimezone(zone(tz))


def real_today(tz: str | None = None) -> date:
    return now(tz).date()


def today(tz: str | None = None) -> date:
    """The app's today: APP_TODAY when the tests pin it, else the real date on the zone's clock."""
    raw = get_settings().app_today.strip()
    return date.fromisoformat(raw) if raw else real_today(tz)
