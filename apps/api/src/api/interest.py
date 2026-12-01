"""How much the student wants each goal: interest strength (strategy B15, handoff F-064).

    a_k  = sum over events about goal k of  w_i * exp(-age_days / 60)
    pi_k = (1 + a_k) / (K + sum_j a_j)

w = 3 when the student ranks k as their top choice, 1 for another ranked choice, 0.2 for a consented look at k
(opening its comparison or its opportunities; at most one a day per goal). K counts the student's active goals
and every goal they have shown interest in. The events are `interest` rows in learner_events.

Bands: PRIMARY when the goal is the one the student confirmed as primary (goal_variant_id, set only by onboarding
or an accepted change) and its pi is the largest and at least 0.50. Every other goal is EXPLORING. Kibo never
switches the primary itself: when another goal leads, `leader` names it, so the buddy may offer a change_goal
preview; it is a PIVOT only once the student accepts that preview (`last_pivot`).

Pure arithmetic in `strengths`; the rest reads and writes the database.
"""

from __future__ import annotations

import math
from datetime import date
from typing import Any

from api import engine
from api.engine import Conn, kb

WEIGHTS = {"ranked_top": 3.0, "ranked_other": 1.0, "explore": 0.2}
DECAY_DAYS = 60
PRIMARY_BAR = 0.50
EXPLORE_KINDS = ("comparison", "opportunities")


def strengths(active: list[str], primary: str | None, events: list[dict[str, Any]], today: date) -> dict[str, Any]:
    """active: the student's goals, primary first. events: {"variant_id", "kind", "at"} with kind in WEIGHTS.
    Exploration counts once a day per goal. Returns each goal's a, pi and band, in a fixed order."""
    a: dict[str, float] = {k: 0.0 for k in active}
    explored: set[tuple[str, str]] = set()
    for e in sorted(events, key=lambda e: (str(e["at"]), e["variant_id"], e["kind"])):
        w = WEIGHTS.get(e["kind"])
        if w is None:
            continue
        day = str(e["at"])[:10]
        if e["kind"] == "explore":
            if (e["variant_id"], day) in explored:
                continue
            explored.add((e["variant_id"], day))
        age = max(0, (today - date.fromisoformat(day)).days)
        a[e["variant_id"]] = a.get(e["variant_id"], 0.0) + w * math.exp(-age / DECAY_DAYS)
    order = list(active) + sorted(k for k in a if k not in active)
    total = sum(a.values())
    K = len(order)
    pi = {k: (1 + a[k]) / (K + total) for k in order}
    top = max(pi.values()) if pi else 0.0
    leader = min(order, key=lambda k: (-round(pi[k], 9), k != primary, order.index(k))) if order else None
    goals = [
        {
            "variant_id": k,
            "a": round(a[k], 3),
            "pi": round(pi[k], 3),
            "band": "PRIMARY" if k == primary and pi[k] >= PRIMARY_BAR and round(pi[k], 9) >= round(top, 9) else "EXPLORING",
            "primary": k == primary,
            "active": k in active,
        }
        for k in order
    ]
    return {"K": K, "goals": goals, "leader": leader if leader != primary and pi.get(leader, 0) >= PRIMARY_BAR else None}


# ---------------------------------------------------------------- the database


def _events(db: Conn, uid: int) -> list[dict[str, Any]]:
    rows = db.execute("SELECT payload, at FROM learner_events WHERE user_id = %s AND type = 'interest' ORDER BY id", (uid,)).fetchall()
    return [{**r["payload"], "at": r["at"].isoformat()} for r in rows]


def record_ranking(db: Conn, uid: int, primary: str, others: list[str], pivot_from: str | None = None) -> None:
    """The student ranked their goals (an accepted goal change or set of goals): weight 3 for the top, 1 for the rest."""
    top = {"variant_id": primary, "kind": "ranked_top", "what": "ranking"}
    if pivot_from and pivot_from != primary:
        top["pivot_from"] = pivot_from
    engine.add_event(db, uid, "interest", top, "student")
    for vid in others:
        engine.add_event(db, uid, "interest", {"variant_id": vid, "kind": "ranked_other", "what": "ranking"}, "student")


def record_explore(db: Conn, uid: int, variant_id: str, what: str) -> bool:
    """A look the student chose to take at a goal. Counted once a day per goal; returns False when already counted."""
    if variant_id not in kb().variants:
        raise LookupError("unknown goal")
    if what not in EXPLORE_KINDS:
        raise ValueError(f"what must be one of {', '.join(EXPLORE_KINDS)}")
    day = engine.today_for(db, uid)
    seen = db.execute(
        "SELECT 1 FROM learner_events WHERE user_id = %s AND type = 'interest' AND payload->>'kind' = 'explore' "
        "AND payload->>'variant_id' = %s AND at::date = %s",
        (uid, variant_id, day),
    ).fetchone()
    if seen is not None:
        return False
    engine.add_event(db, uid, "interest", {"variant_id": variant_id, "kind": "explore", "what": what}, "student")
    return True


def for_user(db: Conn, uid: int) -> dict[str, Any]:
    """Each goal's interest strength for this student. A student who never ranked their goals has still chosen
    their primary goal at onboarding: that choice counts as one top-choice ranking on the day of their first roadmap."""
    s = engine.settings_row(db, uid)
    primary = s["goal_variant_id"]
    others = [g["variant_id"] for g in sorted(s.get("goals") or [], key=lambda g: g.get("rank", 99)) if g.get("variant_id") != primary]
    active = ([primary] if primary else []) + others
    evs = [e for e in _events(db, uid) if e.get("variant_id") in kb().variants and e.get("kind") in WEIGHTS]
    if primary and not any(e["kind"] == "ranked_top" for e in evs):
        row = db.execute("SELECT min(created_at) AS at FROM plans WHERE user_id = %s", (uid,)).fetchone()
        if row and row["at"]:
            evs.append({"variant_id": primary, "kind": "ranked_top", "what": "onboarding", "at": row["at"].date().isoformat()})
    out = strengths(active, primary, evs, engine.today_for(db, uid))
    for g in out["goals"]:
        g["name"] = kb().variants[g["variant_id"]].name
    pivots = [e for e in evs if e.get("pivot_from")]
    out["last_pivot"] = {"from": pivots[-1]["pivot_from"], "to": pivots[-1]["variant_id"], "at": str(pivots[-1]["at"])[:10]} if pivots else None
    out["rules"] = {"weights": WEIGHTS, "decay_days": DECAY_DAYS, "primary_bar": PRIMARY_BAR}
    return out
