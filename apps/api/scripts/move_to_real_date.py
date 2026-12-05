"""Move saved roadmaps onto the real date (docs/roadmap/one-clock.md). Run once per database after the switch.

Roadmaps saved while the app ran on its demo date (4 Aug 2025) start in the past, so on the real date they would
show months of missed work. For each student whose roadmap starts before today:
- a target date already past moves forward by the same number of days the clock moved (so the same time is left);
- the roadmap is rebuilt from today, as a new version (the old ones stay in the history).
Answers, mastery, settings and everything else stay as they are.

    uv run python scripts/move_to_real_date.py          # show what would change
    uv run python scripts/move_to_real_date.py --apply  # do it
"""

from __future__ import annotations

import argparse
from datetime import date, timedelta

from api import engine
from api.db import connect


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--apply", action="store_true", help="make the changes (without it, only show them)")
    args = ap.parse_args()
    today = engine.base_today()
    with connect() as db:
        rows = db.execute(
            "SELECT DISTINCT ON (p.user_id) p.user_id, u.email, p.plan->>'today' AS starts, s.hard_date "
            "FROM plans p JOIN users u ON u.id = p.user_id JOIN learner_settings s ON s.user_id = p.user_id "
            "ORDER BY p.user_id, p.version DESC"
        ).fetchall()
        moved = 0
        for r in rows:
            starts = date.fromisoformat(r["starts"]) if r["starts"] else None
            if starts is None or starts >= today:
                continue
            hard = r["hard_date"]
            new_hard = hard + timedelta(days=(today - starts).days) if hard and hard <= today else hard
            print(f"{r['email']}: roadmap from {starts} -> {today}; target {hard} -> {new_hard}")
            if args.apply:
                with db.transaction():
                    if new_hard != hard:
                        engine.update_settings(db, r["user_id"], hard_date=new_hard)
                    engine.rebuild_and_save(db, r["user_id"], "Moved to the real date: roadmap rebuilt from today")
            moved += 1
        print(("Moved" if args.apply else "Would move") + f" {moved} of {len(rows)} roadmaps." + ("" if args.apply else " Run with --apply to do it."))


if __name__ == "__main__":
    main()
