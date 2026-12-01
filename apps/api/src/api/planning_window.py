"""When Semester Planning is open: each term's registration window from the academic calendar.

calendar.json gives a term `registration: [opens, closes]`, both days included. Planning for a term is open inside
that window, which ends before teaching starts, so electives and overloads are chosen before the semester begins.
Outside every window the page names the next one. A term without registration dates is never open. "Today" is the
app's clock for the student (engine.today_for), as on the roadmap.
"""

from __future__ import annotations

import json
from datetime import date
from functools import cache
from pathlib import Path
from typing import Any

from api.config import get_settings


@cache
def registration() -> dict[str, tuple[date, date]]:
    """term_id -> (opens, closes) for each term that has registration dates (read once per process)."""
    path = Path(get_settings().engine_seed_dir) / "calendar.json"
    if not path.exists():
        return {}
    out = {}
    for term in json.loads(path.read_text()).get("terms", []):
        span = term.get("registration")
        if span:
            out[term["term_id"]] = (date.fromisoformat(span[0]), date.fromisoformat(span[1]))
    return out


def window(today: date, windows: dict[str, tuple[date, date]] | None = None) -> dict[str, Any]:
    """The window open today, else the next one to open, else none.

    {open, term_id, opens, closes, days_left (open) or days_until (not yet open)}; term_id is None when no window lies
    ahead."""
    spans = sorted((windows if windows is not None else registration()).items(), key=lambda kv: kv[1][0])
    for term_id, (opens, closes) in spans:
        if opens <= today <= closes:
            return {"open": True, "term_id": term_id, "opens": opens, "closes": closes, "days_left": (closes - today).days}
    for term_id, (opens, closes) in spans:
        if opens > today:
            return {"open": False, "term_id": term_id, "opens": opens, "closes": closes, "days_until": (opens - today).days}
    return {"open": False, "term_id": None, "opens": None, "closes": None}
