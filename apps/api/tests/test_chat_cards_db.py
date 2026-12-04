"""B14, B15 and B22 against the throwaway database (skipped without one; see conftest.py)."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest
from psycopg.types.json import Jsonb

from api import answers, bank, difficulty, engine, tools
from tests.test_plan_consent import _db, student  # noqa: F401 - the fixture is used by name


def test_turning_down_a_topic_as_already_known_offers_the_check(student: dict[str, Any]) -> None:
    """B14: the clearest signal we get ("I already know it") did nothing."""
    with _db() as db:
        pid = tools.propose(db, student["id"], "add_test", {"topic_id": "dsa.trees_bst", "count": 3})["proposal_id"]
    r = student["client"].post(f"/api/me/proposals/{pid}", json={"accept": False, "reason": "already_know"})
    assert r.status_code == 200 and r.json()["check_offer"]["topic_id"] == "dsa.trees_bst"
    card = student["client"].post("/api/me/knows/propose", json={"tool": "claim_known", "args": {"topic_id": "dsa.trees_bst"}})
    assert card.status_code == 200 and card.json()["status"] == "pending"


def test_a_change_that_does_not_fit_takes_one_of_its_fixes(student: dict[str, Any]) -> None:
    """B15: the chat's "not possible" card showed no way out."""
    uid, c = student["id"], student["client"]
    with _db() as db:
        soon = engine.today_for(db, uid) + timedelta(days=20)
        out = tools.propose(db, uid, "change_deadline", {"date": soon.isoformat(), "mode": "full"})
    assert out["status"] == "impossible"
    later = out["alternatives"]["fit_options"]["later_date"]
    assert later
    card = c.post(f"/api/me/proposals/{out['proposal_id']}/fit", json={"kind": "later_date", "date": later})
    assert card.status_code == 200, card.text
    assert card.json()["status"] == "pending" and card.json()["label"].endswith(f"+ target date {later}")
    # a card that fits already has nothing to fix
    assert c.post(f"/api/me/proposals/{card.json()['id']}/fit", json={"kind": "compress"}).status_code == 409


def test_item_difficulty_learns_only_from_answers_that_count(student: dict[str, Any]) -> None:
    """B22: rapid guesses and answers after the worked example trained the Elo, so items looked easier."""
    uid = student["id"]
    qs = [q for t in engine.kb().topics for q in bank.topic_questions(t, "mcq")][:3]
    fast, after_example, fine = qs
    with _db() as db:
        db.execute("DELETE FROM attempts WHERE user_id = %s", (uid,))
        at = "2025-08-04T10:00:00"
        for q, ms in ((fast, 300), (after_example, 20_000), (fine, 20_000)):
            db.execute(
                "INSERT INTO attempts (user_id, question_id, kind, topic_id, context, answer, correct, score, response_ms, at) VALUES (%s, %s, 'mcq', %s, 'practice', 'A', true, 1, %s, %s)",
                (uid, q.id, q.topic_id, ms, at),
            )
        db.execute(
            "INSERT INTO dashboard_state (user_id, data) VALUES (%s, %s) ON CONFLICT (user_id) DO UPDATE SET data = dashboard_state.data || EXCLUDED.data",
            (uid, Jsonb({"examples": {after_example.id: "2025-08-04T09:00:00"}})),
        )
        mine = {r["question_id"] for r in difficulty.first_answers(db) if r["user_id"] == uid}
    assert mine == {fine.id}
    assert answers.MIN_RESPONSE_MS > 300


def test_picking_an_alternative_in_chat_keeps_the_change(student: dict[str, Any]) -> None:
    """The model, given "any" after a "not possible" card, often moved the date and dropped the change itself, or made
    up its own hours. make_it_fit builds the card from the stored change and the card's own numbers."""
    uid = student["id"]
    with _db() as db:
        with pytest.raises(tools.ToolError, match="no recent change"):
            tools.make_it_fit(db, uid, "later_date")
        soon = (engine.today_for(db, uid) + timedelta(days=20)).isoformat()
        out = tools.propose(db, uid, "change_deadline", {"date": soon, "mode": "full"})
        later = out["alternatives"]["fit_options"]["later_date"]
        card = tools.make_it_fit(db, uid, "later_date")
        row = db.execute("SELECT * FROM proposals WHERE id = %s", (card["proposal_id"],)).fetchone()
        assert row["status"] == "pending" and row["change"]["tool"] == "change_several"
        assert [c["args"]["date"] for c in row["change"]["args"]["changes"]] == [soon, later]
        assert card["this_card_contains_only"].endswith(f"+ target date {later}")


def test_the_history_remembers_the_cards(student: dict[str, Any]) -> None:
    """The model saw only the words of its earlier replies, so "any" had nothing to refer to."""
    from api import chat

    uid = student["id"]
    with _db() as db:
        soon = (engine.today_for(db, uid) + timedelta(days=20)).isoformat()
        out = tools.propose(db, uid, "change_deadline", {"date": soon, "mode": "full"})
        sid = db.execute("INSERT INTO chat_sessions (user_id) VALUES (%s) RETURNING id", (uid,)).fetchone()["id"]
        db.execute("INSERT INTO chat_messages (session_id, role, content) VALUES (%s, 'user', 'move my date')", (sid,))
        db.execute(
            "INSERT INTO chat_messages (session_id, role, content, proposal_id) VALUES (%s, 'assistant', 'That does not fit.', %s)",
            (sid, out["proposal_id"]),
        )
        h = chat.history(db, sid)
    assert [m["role"] for m in h] == ["user", "assistant"]
    assert '"status": "impossible"' in h[1]["content"] and out["alternatives"]["fit_options"]["later_date"] in h[1]["content"]
