"""Streak rewards and skill trophies (docs/achievements/README.md).

Streak rewards: the longest learning run ever (`best`) earns five collectibles, at 10, 21, 45, 90 and 150 days. Each
learning day pays 100 EXP and each collectible adds a bonus. EXP buys a Streak Shield (covers one missed day that
could still be saved, like a repair), a frame for the profile photo, or Otto the Otter as the buddy. Two collectibles
and two shop items can be worn ("equipped").

Nothing here is a stored balance: EXP and `best` are worked out from the learning days on record every time, so an
admin edit to scores changes them at once (docs/data-control/README.md), and a day learned anywhere is paid, not
only a day the student saw on Home. What is stored, in dashboard_state, is what the student did with them:
`rewards.redeemed`, `rewards.equipped`, `rewards.trophies` (the day each trophy was first earned) and `shields`
(missed day -> the day the shield was used), which `routes/dashboard._streak` counts like a repaired day.

Skill trophies are read off the Mastery view (`api.mastery.mastery`), so they follow the evidence.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

EXP_PER_LEARNING_DAY = 100

# The collectibles of the `Madhavan` branch (apps/web/src/lib/streak-rewards.ts there). `equip`: what it puts on the buddy
AWARDS: list[dict[str, Any]] = [
    {"id": "golden-lotus", "day": 10, "exp": 1000, "name": "Golden Lotus", "detail": "A gold-paper collectible for reaching a 10-day learning streak.", "tone": "gold"},
    {"id": "sky-scarf", "day": 21, "exp": 1500, "name": "Sky Scarf", "detail": "A folded blue scarf your buddy can wear.", "tone": "sky", "equip": "scarf"},
    {"id": "crystal-fox", "day": 45, "exp": 2500, "name": "Foxie the Crystal Fox", "detail": "An ice-blue origami fox for reaching 45 learning days in a row.", "tone": "lilac"},
    {"id": "victory-spark", "day": 90, "exp": 4000, "name": "Victory Spark", "detail": "A cheerful expression and greeting for your buddy.", "tone": "lilac", "equip": "victory"},
    {"id": "paper-phoenix", "day": 150, "exp": 6000, "name": "Fenix the Paper Phoenix", "detail": "A folded paper phoenix rising for a 150-day streak.", "tone": "peach"},
]

SHOP: list[dict[str, Any]] = [
    {"id": "shield", "art": "streak-shield", "exp": 1200, "name": "Streak Shield", "detail": "Cover one missed day that can still be saved.", "tone": "sky"},
    {"id": "frame", "art": "prism-id-frame", "exp": 2500, "name": "Prism ID Frame", "detail": "A pearlescent frame around your profile photo.", "tone": "lilac", "equip": "frame"},
    {"id": "scout", "art": "scout-otter", "exp": 5000, "name": "Otto the Otter", "detail": "Otto joins you as your buddy.", "tone": "peach", "equip": "scout"},
]
SHOP_BY_ID = {item["id"]: item for item in SHOP}
ONCE = {"frame", "scout"}  # cosmetics are bought once; shields any number of times
WEARABLES = ("scarf", "victory", "frame", "scout")


def stored(data: dict[str, Any]) -> dict[str, Any]:
    """dashboard_state's `rewards`, with every field present and nothing that isn't a count or a flag."""
    raw = data.get("rewards") or {}
    redeemed = raw.get("redeemed") or {}
    count = lambda v: v if isinstance(v, int) and v >= 0 else 0
    return {
        "redeemed": {"shield": count(redeemed.get("shield")), "frame": min(1, count(redeemed.get("frame"))), "scout": min(1, count(redeemed.get("scout")))},
        "equipped": {k: True for k in WEARABLES if (raw.get("equipped") or {}).get(k) is True},
        "trophies": {k: v for k, v in (raw.get("trophies") or {}).items() if isinstance(v, str)},
    }


def longest_run(active: set[str]) -> int:
    """The longest run of consecutive days in `active` (ISO dates)."""
    best = 0
    for d in active:
        prev = (date.fromisoformat(d) - timedelta(days=1)).isoformat()
        if prev in active:
            continue  # not the start of a run
        n, k = 0, date.fromisoformat(d)
        while k.isoformat() in active:
            n += 1
            k += timedelta(days=1)
        best = max(best, n)
    return best


def owns(state: dict[str, Any], best: int, item: str) -> bool:
    if item in ONCE:
        return state["redeemed"][item] > 0
    award = next((a for a in AWARDS if a.get("equip") == item), None)
    return award is not None and best >= award["day"]


def balance(state: dict[str, Any], learned: set[str], best: int) -> tuple[int, int]:
    """(EXP earned, EXP spent)."""
    earned = len(learned) * EXP_PER_LEARNING_DAY + sum(a["exp"] for a in AWARDS if best >= a["day"])
    spent = sum(item["exp"] * state["redeemed"][item["id"]] for item in SHOP)
    return earned, spent


def shield_plan(learned: set[str], protected: set[str], streak: dict[str, Any], today: str, available: int) -> dict[str, Any]:
    """Which missed day a shield can cover now (`target`), and why not when there is none.

    A day the streak can save on its own (the day a repair would cover) comes first. Otherwise, when the student
    missed several days in a row right up to yesterday, the first of them is offered, as long as their shields, an
    unused grace day (for a day this week) and an unused repair can cover the whole gap: once it is covered, the next
    day is a single missed day, which a second shield, the grace day or the repair can take. `missed`: the days in
    that gap (None: the last active day is more than a week back); `covers`: how many of them can be covered."""
    if streak["repair"]["eligible"]:
        return {"target": streak["repair"]["eligible"] if available else None, "missed": 1, "covers": available}
    active = learned | protected
    t = date.fromisoformat(today)
    gap: list[str] = []
    k = t - timedelta(days=1)
    while k.isoformat() not in active and len(gap) < 7:
        gap.append(k.isoformat())
        k -= timedelta(days=1)
    if not gap:
        return {"target": None, "missed": 0, "covers": available}
    if k.isoformat() not in active:
        return {"target": None, "missed": None, "covers": available}
    grace = streak["grace"]["used"] is None and any(d >= streak["grace"]["period"] for d in gap)
    covers = available + int(grace) + int(streak["repair"]["used"] is None)
    return {"target": gap[-1] if available and len(gap) <= covers else None, "missed": len(gap), "covers": covers}


def wallet(data: dict[str, Any], learned: set[str], streak: dict[str, Any], today: str) -> dict[str, Any]:
    """What Streak Rewards shows. `learned`: every learning day on record; `streak`: dashboard._streak() for today,
    which already counts grace, repaired and shielded days."""
    state = stored(data)
    shields: dict[str, str] = data.get("shields") or {}
    protected = {*(data.get("grace") or {}).values(), *(data.get("repairs") or {}).values(), *shields}
    best = max(longest_run(learned | protected), streak["learning"])
    earned, spent = balance(state, learned, best)
    available = max(0, state["redeemed"]["shield"] - len(shields))
    nxt = next((a for a in AWARDS if a["day"] > best), None)
    return {
        "best": best,
        "current": streak["learning"],
        "learning_days": len(learned),
        "exp_per_day": EXP_PER_LEARNING_DAY,
        "earned": earned,
        "spent": spent,
        "balance": max(0, earned - spent),
        "next": {"id": nxt["id"], "day": nxt["day"], "remaining": nxt["day"] - streak["learning"]} if nxt else None,
        "awards": [{**a, "earned": best >= a["day"]} for a in AWARDS],
        "shop": [{**item, "count": state["redeemed"][item["id"]]} for item in SHOP],
        "equipped": {k: state["equipped"].get(k, False) and owns(state, best, k) for k in WEARABLES},
        "shields": {"available": available, "used": sorted(shields), **shield_plan(learned, protected, streak, today, available)},
    }


class Refused(Exception):
    """An action the rules don't allow right now; the message is for the student."""


def redeem(data: dict[str, Any], learned: set[str], streak: dict[str, Any], today: str, item_id: str) -> dict[str, Any]:
    """The new `rewards` after buying `item_id`, or Refused."""
    item = SHOP_BY_ID.get(item_id)
    if item is None:
        raise Refused("There is no such reward.")
    state = stored(data)
    if item_id in ONCE and state["redeemed"][item_id]:
        raise Refused(f"{item['name']} is already in your collection.")
    if wallet(data, learned, streak, today)["balance"] < item["exp"]:
        raise Refused(f"You need {item['exp']:,} EXP for {item['name']}.")
    state["redeemed"][item_id] += 1
    if item.get("equip"):
        state["equipped"][item["equip"]] = True  # a bought cosmetic goes on at once; it can be taken off
    return state


def equip(data: dict[str, Any], learned: set[str], streak: dict[str, Any], today: str, item: str, on: bool) -> dict[str, Any]:
    if item not in WEARABLES:
        raise Refused("That reward can't be worn.")
    state = stored(data)
    if on and not owns(state, wallet(data, learned, streak, today)["best"], item):
        raise Refused("You haven't unlocked that reward yet.")
    if on:
        state["equipped"][item] = True
    else:
        state["equipped"].pop(item, None)
    return state


def use_shield(data: dict[str, Any], learned: set[str], streak: dict[str, Any], day: str, today: str) -> dict[str, str]:
    """The new `shields` map after covering `day`, or Refused. Only the day `shield_plan` offers can be shielded."""
    w = wallet(data, learned, streak, today)
    if not w["shields"]["available"]:
        raise Refused("You have no Streak Shield. You can get one in the EXP Shop.")
    if day != w["shields"]["target"]:
        raise Refused("That day can't be covered by a shield.")
    return {**(data.get("shields") or {}), day: today}


# ---------------------------------------------------------------- skill trophies

# Each reads the Mastery view (api.mastery.mastery): (id, title, art, criterion, how far along, target)
TROPHIES: list[tuple[str, str, str, str, Any, Any]] = [
    ("first", "First steps", "first", "Master your first topic.",
     lambda v: sum(s["topics_mastered"] for s in v["skills"]), lambda v: 1),
    ("depth", "Deep dive", "inquiry", "Master a whole skill.",
     lambda v: sum(1 for s in v["skills"] if s["status"] == "mastered"), lambda v: 1),
    ("breadth", "Connected knowledge", "branch", "Master a topic in four different skills.",
     lambda v: sum(1 for s in v["skills"] if s["topics_mastered"]), lambda v: 4),
    ("recheck", "Kept it fresh", "materials", "Master a skill and keep it fresh: no re-check due and nothing to refresh.",
     lambda v: int(any(s["status"] == "mastered" for s in v["skills"]) and not v["counts"]["rechecks_due"] and all(s["status"] != "refresh" for s in v["skills"])), lambda v: 1),
    ("toolkit", "Builder’s toolkit", "prototype", "Master five skills.",
     lambda v: sum(1 for s in v["skills"] if s["status"] == "mastered"), lambda v: 5),
    ("must", "Core covered", "mastery", "Master every skill your goal must have.",
     lambda v: sum(1 for s in v["skills"] if s["importance"] == "MUST" and s["status"] == "mastered"),
     lambda v: max(1, sum(1 for s in v["skills"] if s["importance"] == "MUST"))),
    ("judge", "Sharp judgement", "computation", "Be right on 80% of the answers you mark “certain” (20 or more).",
     lambda v: round(100 * v["confidence"]["right"] / v["confidence"]["certain"]) if v["confidence"]["certain"] >= 20 else 0, lambda v: 80),
    ("ready", "Goal ready", "transfer", "Pass every readiness check for your goal.",
     lambda v: v["ready"]["passed"], lambda v: max(1, v["ready"]["total"])),
]


def trophies(view: dict[str, Any] | None, first_earned: dict[str, str]) -> list[dict[str, Any]]:
    """Each trophy with how far along it is. `earned_on` is kept from the first time it was earned, so a trophy whose
    evidence later drops below the target still shows when it was won (and that it is no longer held)."""
    out = []
    for ident, title, art, criterion, current, target in TROPHIES:
        goal = target(view) if view else 1
        now = min(current(view), goal) if view else 0
        out.append({"id": ident, "title": title, "art": art, "criterion": criterion, "current": now, "target": goal,
                    "unit": "%" if ident == "judge" else "", "earned": now >= goal, "earned_on": first_earned.get(ident)})
    return out
