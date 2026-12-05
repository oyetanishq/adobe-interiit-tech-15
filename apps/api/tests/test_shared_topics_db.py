"""Shared topics against the database (docs/roadmap/shared-skills.md, 3.2): rows saved before a merge move to the new ids
at startup, once per set of aliases. Skipped without TEST_DATABASE_URL (see conftest.py)."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest
from psycopg.types.json import Jsonb

from api.engine import kb
from api.roadmap import tracks as T
from tests.seeded import plain_students

OLD_SQL = "aiml_python_data.sql_databases"
SQL = "core_data.sql_querying"


@pytest.fixture
def db(api_client: Any) -> Any:
    from api.db import connect

    if "core" not in kb().shared_domains:
        pytest.skip("the seed has no core folder")
    with connect() as conn:
        yield conn


def test_old_ids_in_stored_rows_move_once(db: Any) -> None:
    from api import shared_topics

    p = plain_students()[0]
    uid = db.execute("SELECT id FROM users WHERE email = %s", (p["email"],)).fetchone()["id"]
    goal = f"aiml:foundations;add={OLD_SQL}"  # a goal id saved before the merge (not canonical any more)
    db.execute("DELETE FROM attempts WHERE user_id = %s", (uid,))
    db.execute("DELETE FROM weekly_checks WHERE user_id = %s", (uid,))
    db.execute("DELETE FROM circle_skill_overrides WHERE user_id = %s", (uid,))
    db.execute(
        "INSERT INTO attempts (user_id, question_id, kind, topic_id, context, correct) VALUES (%s, 'q1', 'mcq', %s, 'practice', true)",
        (uid, OLD_SQL),
    )
    monday = date(2026, 11, 30)
    for topic, right in ((OLD_SQL, 2), (SQL, 1)):  # a week with both ids: added up
        db.execute(
            "INSERT INTO weekly_checks (user_id, monday, topic_id, correct, total, answers, at) VALUES (%s, %s, %s, %s, 3, '[]', now())",
            (uid, monday, topic, right),
        )
    db.execute("INSERT INTO circle_skill_overrides (user_id, item, side, action) VALUES (%s, %s, 'need', 'add')", (uid, f"topic:{OLD_SQL}"))
    db.execute(
        "INSERT INTO learner_settings (user_id, goal_variant_id, goals) VALUES (%s, %s, %s) "
        "ON CONFLICT (user_id) DO UPDATE SET goal_variant_id = EXCLUDED.goal_variant_id, goals = EXCLUDED.goals",
        (uid, goal, Jsonb([{"variant_id": f"sde:foundations;add={OLD_SQL}", "rank": 1, "share": 0.3, "hard_date": "2027-01-01"}])),
    )
    db.execute("DELETE FROM shared_topic_runs")

    counts = shared_topics.apply(db)
    assert counts is not None and counts["attempts.topic_id"] >= 1

    assert db.execute("SELECT topic_id FROM attempts WHERE user_id = %s", (uid,)).fetchone()["topic_id"] == SQL
    weeks = db.execute("SELECT topic_id, correct, total FROM weekly_checks WHERE user_id = %s", (uid,)).fetchall()
    assert [(w["topic_id"], w["correct"], w["total"]) for w in weeks] == [(SQL, 3, 6)]
    items = db.execute("SELECT item FROM circle_skill_overrides WHERE user_id = %s", (uid,)).fetchall()
    assert [i["item"] for i in items] == [f"topic:{SQL}"]
    s = db.execute("SELECT goal_variant_id, goals FROM learner_settings WHERE user_id = %s", (uid,)).fetchone()
    assert s["goal_variant_id"] == T.upgrade(kb(), goal) and s["goal_variant_id"] in kb().variants
    assert s["goals"][0]["variant_id"] in kb().variants

    # the same aliases again: nothing to do
    assert shared_topics.apply(db) is None
