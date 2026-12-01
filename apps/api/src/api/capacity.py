"""Observed weekly capacity (handoff F-026, strategy B7).

Declared hours are what the student said they have (learner_settings.weekday_minutes). Observed hours are the
active minutes the app measured: `spent_minutes` on `finished` events (a module's time on its activity, the
client counting only visible, non-idle time) and on `score` events (a quiz sitting, the sum of its answer times).

    x_t  active minutes in ISO week t, for weeks with any tracked time only
    E_1 = x_1,  E_t = 0.5 x_t + 0.5 E_(t-1)
    after >= 2 complete observed weeks: C = min(H, E_t), R = C / H
    R < 0.60 UNDER_CAPACITY, 0.60 <= R < 0.85 AT_RISK, R >= 0.85 SUSTAINABLE
    fewer than 2 complete weeks: LOW_CONFIDENCE, C = H

The current week is still running, so it never counts. Nothing here changes the plan: at UNDER_CAPACITY the
student is asked about constraints first, and only then offered a smaller week as a preview to accept
(routes/profile.py, /profile/capacity/preview). The declared hours are never cut silently.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import psycopg
from psycopg.rows import DictRow

Conn = psycopg.Connection[DictRow]

ALPHA = 0.5
MIN_WEEKS = 2
UNDER, AT_RISK = 0.60, 0.85


def ewma(weekly: list[float], alpha: float = ALPHA) -> float | None:
    """E_1 = x_1, E_t = alpha x_t + (1 - alpha) E_(t-1). None for no weeks."""
    e: float | None = None
    for x in weekly:
        e = x if e is None else alpha * x + (1 - alpha) * e
    return e


def band(ratio: float) -> str:
    if ratio < UNDER:
        return "UNDER_CAPACITY"
    if ratio < AT_RISK:
        return "AT_RISK"
    return "SUSTAINABLE"


def observed_capacity(weekly_minutes: list[float], declared_minutes: float) -> dict[str, Any]:
    """Pure F-026. `weekly_minutes`: active minutes of each complete observed week, oldest first (weeks without
    tracking left out). `declared_minutes`: H, the declared minutes per week. Example: H = 300, x = 180, 240,
    120 -> E = 165, C = 165, R = 0.55, UNDER_CAPACITY."""
    h = float(declared_minutes)
    e = ewma(weekly_minutes)
    if len(weekly_minutes) < MIN_WEEKS or e is None or h <= 0:
        return {"band": "LOW_CONFIDENCE", "declared_minutes": h, "ewma_minutes": e, "capacity_minutes": h, "ratio": 1.0 if h > 0 else None, "weeks": len(weekly_minutes)}
    c = min(h, e)
    r = c / h
    return {"band": band(r), "declared_minutes": h, "ewma_minutes": e, "capacity_minutes": c, "ratio": r, "weeks": len(weekly_minutes)}


def weekly_minutes(db: Conn, uid: int, today: date) -> list[dict[str, Any]]:
    """Active minutes per ISO week with tracking, complete weeks only (before this week's Monday), oldest first."""
    monday = today - timedelta(days=today.weekday())
    rows = db.execute(
        "SELECT date_trunc('week', at)::date AS monday, sum(LEAST(180, GREATEST(1, (payload->>'spent_minutes')::numeric))) AS minutes "
        "FROM learner_events WHERE user_id = %s AND type IN ('finished', 'score') AND jsonb_typeof(payload->'spent_minutes') = 'number' "
        "AND (payload->>'spent_minutes')::numeric > 0 AND at < %s GROUP BY 1 ORDER BY 1",
        (uid, monday),
    ).fetchall()
    return [{"monday": r["monday"].isoformat(), "week": "%d-W%02d" % r["monday"].isocalendar()[:2], "minutes": float(r["minutes"])} for r in rows]


def capacity(db: Conn, uid: int) -> dict[str, Any]:
    """The student's observed capacity against their declared week. Read-only.

    Returns {band, declared_minutes, ewma_minutes, capacity_minutes, ratio, weeks, observed: [{week, monday,
    minutes}], ask_first}. `ask_first` is True only at UNDER_CAPACITY: ask about constraints, then offer
    POST /api/me/profile/capacity/preview (a smaller week sized to capacity_minutes, accepted like any week change).
    """
    from api import engine  # here: engine imports the roadmap, which is heavier than this module

    today = engine.today_for(db, uid)
    declared = sum(int(m) for m in engine.settings_row(db, uid)["weekday_minutes"])
    observed = weekly_minutes(db, uid, today)
    out = observed_capacity([w["minutes"] for w in observed], declared)
    return {**out, "observed": observed, "ask_first": out["band"] == "UNDER_CAPACITY"}


def scale_week(weekday_minutes: list[int], target: float, step: int = 5) -> list[int]:
    """The declared week scaled to `target` minutes in total, in 5-minute steps (largest remainder, ties to the
    earlier day), so the same input always gives the same week."""
    total = sum(weekday_minutes)
    if total <= 0:
        return list(weekday_minutes)
    units = int(round(target / step))
    raw = [m * units / total for m in weekday_minutes]
    out = [int(r) for r in raw]
    order = sorted(range(len(raw)), key=lambda i: (-(raw[i] - out[i]), i))
    for i in order[: units - sum(out)]:
        out[i] += 1
    return [u * step for u in out]
