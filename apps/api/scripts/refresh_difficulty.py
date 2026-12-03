"""Recompute every item's measured difficulty now (api/difficulty.py), instead of waiting for the first check
started after the last run went a day stale.

Run from apps/api:  uv run python scripts/refresh_difficulty.py
"""

from datetime import datetime

from api import difficulty
from api.db import connect


def main() -> None:
    with connect() as db:
        version = difficulty.refresh(db, datetime.now().replace(microsecond=0))
        rows = db.execute("SELECT count(*) AS n, count(*) FILTER (WHERE n >= %s) AS used FROM item_difficulty", (difficulty.MIN_ANSWERS,)).fetchone()
    if not version:
        print("another refresh is running")
    else:
        print(f"version {version}: {rows['n']} items answered, {rows['used']} with {difficulty.MIN_ANSWERS}+ first answers (their measured difficulty is used)")


if __name__ == "__main__":
    main()
