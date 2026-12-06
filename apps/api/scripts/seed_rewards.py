"""Streak Rewards for the 20 onboarded seed students (docs/achievements/README.md): what each bought, wears and
shielded, written into data/seed/public/dashboard_state.csv, plus a few practice-quiz days for the showcase
students so their best streak reaches the Sky Scarf.

EXP and the best streak are never stored (api/rewards.py works them out from the learning days), so this only
writes what a student did with them: `rewards.redeemed`, `rewards.equipped` and `shields` (missed day -> the day
the shield was used). Everything is checked against api.rewards before it is written: a student never spends EXP
they don't have, wears what they don't own, or uses more shields than they bought.

The added days are `score` rows from a practice quiz on a topic the student had already studied: they count as
learning days for the streak and show in the history, but mastery doesn't read `score` rows (engine.events), so no
one's mastery changes. Run it again and it changes nothing (added rows are found by day, rewards are overwritten):

    uv run python scripts/seed_rewards.py
"""

from __future__ import annotations

import csv
import json
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from api import rewards as r

SEED = Path(__file__).resolve().parents[3] / "data" / "seed" / "public"
EVENTS = SEED / "learner_events.csv"
STATE = SEED / "dashboard_state.csv"
csv.field_size_limit(sys.maxsize)

# Who gets what. `add`: days to fill with a practice quiz; `shields`: missed days covered (each bought);
# `buy`: other shop items; `wear`: what is equipped; `spare`: shields bought and still unused.
PLAN: dict[int, dict[str, Any]] = {
    # Arnav: one missed Tuesday shielded joins his first 18 days to the next 6: a 25-day best, the Sky Scarf on
    3: {"shields": ["2026-11-10"], "wear": ["scarf"]},
    # Tanvi: practice quizzes in her two gaps make a 37-day best; she saved up for Otto the Otter and wears him
    2: {"add": ["2026-11-09", "2026-11-10", "2026-11-11", "2026-11-13", "2026-11-22", "2026-11-23"], "buy": ["scout"], "wear": ["scout"]},
    # Lavanya: a shield and three practice days make 21 in a row; she wears the scarf and the Prism ID Frame
    7: {"add": ["2026-11-09", "2026-11-10", "2026-11-11"], "shields": ["2026-11-03"], "buy": ["frame"], "wear": ["scarf", "frame"]},
    # Siddharth: a shield on his one missed Tuesday gives a 13-day best (the Golden Lotus); a frame he doesn't wear
    13: {"shields": ["2026-10-27"], "buy": ["frame"]},
    # Riya wears a frame; Nikhil and Sneha keep a shield for later; Fatima used hers on a missed Friday
    4: {"buy": ["frame"], "wear": ["frame"]},
    1: {"spare": 1},
    15: {"spare": 1},
    11: {"shields": ["2026-11-06"]},
}


def read(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(newline="") as f:
        rows = csv.DictReader(f)
        return list(rows.fieldnames or []), list(rows)


def write(path: Path, header: list[str], rows: list[dict[str, str]]) -> None:
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, header, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def learning_days(events: list[dict[str, str]], weekly: list[dict[str, str]], uid: int) -> set[str]:
    """dashboard._learning_days on the seed files: a finished module or a score, and a weekly check."""
    days = {e["at"][:10] for e in events if int(e["user_id"]) == uid and e["type"] in ("finished", "score")}
    return days | {w["at"][:10] for w in weekly if int(w["user_id"]) == uid}


def studied_topic(events: list[dict[str, str]], uid: int, before: str) -> str:
    """The topic the student last had a score on before `before`: what a practice quiz that day would revisit."""
    scored = [e for e in events if int(e["user_id"]) == uid and e["type"] == "score" and e["at"][:10] < before]
    return json.loads(max(scored, key=lambda e: e["at"])["payload"])["topic_id"]


def main() -> None:
    header, events = read(EVENTS)
    _, weekly = read(SEED / "weekly_checks.csv")
    state_header, states = read(STATE)
    added = 0
    next_id = max(int(e["id"]) for e in events) + 1
    for uid, plan in PLAN.items():
        have = learning_days(events, weekly, uid)
        for n, day in enumerate(plan.get("add", [])):
            if day in have:
                continue
            topic = studied_topic(events, uid, day)
            at = f"{day} 19:{30 + 7 * n % 25:02d}:00"
            # a short revision quiz: three questions, mostly right
            payload = {"score": 0.667 if n % 3 == 1 else 1.0, "source": "practice quiz", "topic_id": topic, "spent_minutes": 8 + n % 4}
            events.append({"id": str(next_id), "user_id": str(uid), "type": "score", "payload": json.dumps(payload), "at": at, "source": "student", "created_at": f"{at}+00"})
            next_id += 1
            added += 1
    events.sort(key=lambda e: int(e["id"]))
    write(EVENTS, header, events)

    for row in states:
        uid = int(row["user_id"])
        data = json.loads(row["data"])
        data.pop("rewards", None)
        data.pop("shields", None)
        plan = PLAN.get(uid)
        if plan:
            data = {**data, **rewards_for(uid, plan, data, learning_days(events, weekly, uid))}
        row["data"] = json.dumps(data, ensure_ascii=False)
    write(STATE, state_header, states)
    print(f"{added} practice-quiz days added; rewards for students {sorted(PLAN)}")


def rewards_for(uid: int, plan: dict[str, Any], data: dict[str, Any], learned: set[str]) -> dict[str, Any]:
    """`rewards` and `shields` for one student, bought and worn through api.rewards' own rules."""
    shielded = plan.get("shields", [])
    for day in shielded:
        before, after = (date.fromisoformat(day) + timedelta(days=n) for n in (-1, 1))
        if day in learned or before.isoformat() not in learned or after.isoformat() not in learned:
            raise SystemExit(f"student {uid}: {day} is not a single missed day between two learning days")
    shields = {day: (date.fromisoformat(day) + timedelta(days=1)).isoformat() for day in shielded}
    # the streak as of the seed's last day doesn't matter for these: best comes from the whole history
    streak = {"learning": 0, "repair": {"eligible": None, "used": None, "period": ""}, "grace": {"used": None, "period": ""}}
    today = "2026-12-04"
    data = {**data, "shields": shields}
    for item in ["shield"] * (len(shielded) + plan.get("spare", 0)) + plan.get("buy", []):
        data["rewards"] = r.redeem(data, learned, streak, today, item)
    data["rewards"] = data.get("rewards") or r.stored({})
    for item in plan.get("wear", []):
        data["rewards"] = r.equip(data, learned, streak, today, item, True)
    for item in plan.get("buy", []):  # redeem() puts a bought cosmetic on; only what the plan wears stays on
        if r.SHOP_BY_ID[item].get("equip") not in plan.get("wear", []):
            data["rewards"] = r.equip(data, learned, streak, today, r.SHOP_BY_ID[item]["equip"], False)
    w = r.wallet(data, learned, streak, today)
    print(f"student {uid:2}: best {w['best']:2}, {w['learning_days']} days, {w['balance']:,} EXP left, "
          f"earned {[a['name'] for a in w['awards'] if a['earned']]}, wears {[k for k, v in w['equipped'].items() if v]}, "
          f"shields {len(shields)} used / {w['shields']['available']} spare")
    return {"rewards": data["rewards"], "shields": shields}


if __name__ == "__main__":
    main()
