"""One rule for a week of study time (B10 in docs/personalisation/tradeoffs_and_adaptation.md). Onboarding, Profile and the chat each
had their own: up to 16 hours a day in the API, 8 in the day editor, 80 a week in onboarding's custom box, and only
Profile refused a week with no time at all. The web app's day editors use the same 8 hours (lib/short-days.ts)."""

from __future__ import annotations

MAX_DAY_MINUTES = 8 * 60


def week_problem(minutes: list[int]) -> str | None:
    """Why this week of minutes (Monday to Sunday) can't be saved, or None."""
    if len(minutes) != 7:
        return "Give seven days, Monday to Sunday"
    if any(m < 0 or m > MAX_DAY_MINUTES for m in minutes):
        return f"Each day is between 0 and {MAX_DAY_MINUTES // 60} hours"
    if not any(minutes):
        return "Give at least one day some time"
    return None
