"""The database seed (api/seed.py): data/seed/<schema>/<table>.csv, loaded into a new database at startup."""

from __future__ import annotations

import os
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from api import seed

SEED = Path(os.environ["SEED_DIR"])
pytestmark = pytest.mark.skipif(not (SEED / "public" / "users.csv").exists(), reason="no seed in data/seed (data/ is not in git)")


def test_dates_move_in_whole_weeks_so_weekdays_stay() -> None:
    assert seed.shift_days(seed.SEED_AS_OF) == 0
    assert seed.shift_days(date(2026, 12, 10)) == 0  # six days on: not a whole week yet
    assert seed.shift_days(date(2026, 12, 11)) == 7
    assert seed.shift_days(date(2025, 8, 4)) % 7 == 0 and seed.shift_days(date(2025, 8, 4)) < 0


def test_dates_inside_json_move_as_values_and_keys_and_nothing_else_does() -> None:
    before = {"2026-12-01": [{"day": "2026-11-30", "at": "2026-11-30T21:05:00+05:30", "id": "2026-1", "n": 3, "title": "Week of 2026-11-30"}]}
    assert seed.shift_json(before, 7) == {"2026-12-08": [{"day": "2026-12-07", "at": "2026-12-07T21:05:00+05:30", "id": "2026-1", "n": 3, "title": "Week of 2026-11-30"}]}


def test_every_file_is_a_table_and_users_carry_no_password() -> None:
    found = seed.files()
    assert {"public.users", "public.students", "public.student_courses", "public.course_reviews", "memory.notes"} <= set(found)
    assert not {"public.courses", "public.grade_scale", "public.questions"} & set(found)  # from data/knowledge_base, one copy
    header = found["public.users"].read_text(encoding="utf-8").split("\n", 1)[0].split(",")
    assert "password_hash" not in header


def test_every_row_is_one_line() -> None:
    """A line break inside a text cell is written \\n, so a file reads (and diffs) a row per line."""
    import csv
    import sys

    csv.field_size_limit(sys.maxsize)
    for path in seed.files().values():
        with path.open(encoding="utf-8", newline="") as f:
            rows = list(csv.reader(f))
        assert path.read_text(encoding="utf-8").count("\n") == len(rows), path
        assert len({len(r) for r in rows}) == 1, path


def test_loading_again_adds_nothing_and_seeded_students_log_in(api_client: Any) -> None:
    """The app loaded the seed on start (an empty database). Loading it again only puts back what is gone (other tests
    change the seeded students), and a second time adds nothing."""
    from api.config import get_settings
    from api.db import connect

    with connect() as db:
        students = db.execute("SELECT count(*) AS n FROM students").fetchone()["n"]
        seed.load(db)
        added = seed.load(db)
    assert students >= 150
    assert {t: n for t, n in added.items() if n} == {}
    email = next(line.split(",")[1] for line in (SEED / "public" / "users.csv").read_text(encoding="utf-8").splitlines()[1:])
    r = api_client.post("/api/auth/login", json={"email": email, "password": get_settings().seed_student_password})
    assert r.status_code == 200
    api_client.post("/api/auth/logout")
