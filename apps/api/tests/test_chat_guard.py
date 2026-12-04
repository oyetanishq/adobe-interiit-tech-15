"""Strategy B19: the intent guard inside a real chat turn (api/chat.py). A CLARIFY answers with chips and never
calls the model; the tapped option then reaches the model with its hint, and is never asked about again.
Needs the throwaway database (skipped without one; see conftest.py)."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import pytest

from api import chat, intent
from tests.seeded import plain_students


def _db() -> Any:
    from api.db import connect

    return connect()


def _events(stream: Any) -> list[tuple[str, Any]]:
    out = []
    for block in stream:
        kind = block.split("\n", 1)[0].removeprefix("event: ")
        data = json.loads(block.split("data: ", 1)[1])
        out.append((kind, data))
    return out


@pytest.fixture
def uid(api_client: Any) -> int:
    p = plain_students()[6 % len(plain_students())]
    with _db() as db:
        u = db.execute("SELECT id FROM users WHERE email = %s", (p["email"],)).fetchone()["id"]
        db.execute("DELETE FROM chat_sessions WHERE user_id = %s", (u,))
        db.execute("DELETE FROM dashboard_state WHERE user_id = %s", (u,))
    return u


def test_clarify_returns_chips_without_the_model(uid: int, monkeypatch: pytest.MonkeyPatch) -> None:
    import api.memory.llm as mllm

    def no_model(*_a: Any, **_k: Any) -> Any:
        raise AssertionError("the model must not be called for a clarifying question")

    monkeypatch.setattr(mllm, "stream_turn", no_model)
    ev = _events(chat.turn(uid, "Test Student", "change my plan or compare goals"))
    kinds = [k for k, _ in ev]
    assert kinds == ["text", "clarify", "done"], ev
    payload = dict(ev)["clarify"]
    assert payload["question"] == intent.QUESTION
    assert {o["intent"] for o in payload["options"]} == {"plan", "compare"}
    with _db() as db:
        rows = db.execute(
            "SELECT m.role, m.content FROM chat_messages m JOIN chat_sessions s ON s.id = m.session_id WHERE s.user_id = %s ORDER BY m.id", (uid,)
        ).fetchall()
        assert [(r["role"], r["content"]) for r in rows] == [("user", "change my plan or compare goals"), ("assistant", intent.QUESTION)]
        logged = db.execute("SELECT data->'chat_intent_log' AS l FROM dashboard_state WHERE user_id = %s", (uid,)).fetchone()["l"]
        assert logged[-1]["decision"] == "clarify" and logged[-1]["asked"] and "p" in logged[-1]

    # the tapped option goes to the model with its hint, and no second question is asked
    seen: list[list[dict[str, Any]]] = []

    def fake_turn(msgs: list[dict[str, Any]], *_a: Any, on_text: Any = None, **_k: Any) -> Any:
        seen.append(msgs)
        on_text and on_text("Here are your options side by side.")
        return SimpleNamespace(tool_calls=[], content="Here are your options side by side.", truncated=False)

    monkeypatch.setattr(mllm, "stream_turn", fake_turn)
    monkeypatch.setattr(chat.llm, "settings", lambda: SimpleNamespace())
    label = next(o["label"] for o in payload["options"] if o["intent"] == "compare")
    ev = _events(chat.turn(uid, "Test Student", label))
    assert "clarify" not in [k for k, _ in ev] and ev[-1][0] == "done", ev
    hints = [m["content"] for m in seen[0] if m["role"] == "system" and "<intent_check>" in m["content"]]
    assert hints and "compare_goals" in hints[0]

    # the same ambiguous request right after a question is not asked about again either
    ev = _events(chat.turn(uid, "Test Student", "change my plan or compare goals"))
    assert "clarify" in [k for k, _ in ev]  # a fresh flow (the last message was an answer, not a question) may ask
    ev = _events(chat.turn(uid, "Test Student", "change my plan or compare goals"))
    assert "clarify" not in [k for k, _ in ev]  # but never twice in a row


def test_a_tool_call_written_as_text_is_taken_back_and_asked_again(uid: int, monkeypatch: pytest.MonkeyPatch) -> None:
    """The reply showed "Tool: set_college_courses / Args: ..." and no card came. Now the text is taken back and the
    model is asked once more, for the call itself."""
    import api.memory.llm as mllm

    seen: list[list[dict[str, Any]]] = []
    replies = ['Preview change\nTool: set_college_courses\nArgs: { "include": true }', "Sorry, try again in a moment."]

    def fake_turn(msgs: list[dict[str, Any]], *_a: Any, on_text: Any = None, **_k: Any) -> Any:
        seen.append(list(msgs))
        text = replies.pop(0)
        on_text and on_text(text)
        return SimpleNamespace(tool_calls=[], content=text, truncated=False, tools_dropped=False)

    monkeypatch.setattr(mllm, "stream_turn", fake_turn)
    monkeypatch.setattr(chat.llm, "settings", lambda: SimpleNamespace())
    ev = _events(chat.turn(uid, "Test Student", "hello there"))
    kinds = [k for k, _ in ev]
    assert "replace" in kinds and kinds.index("replace") < len(kinds) - 1
    assert len(seen) == 2 and seen[1][-1] == {"role": "system", "content": chat.FAKE_CALL_NOTE}
    with _db() as db:
        last = db.execute(
            "SELECT m.content FROM chat_messages m JOIN chat_sessions s ON s.id = m.session_id WHERE s.user_id = %s ORDER BY m.id DESC LIMIT 1", (uid,)
        ).fetchone()["content"]
    assert last == "Sorry, try again in a moment."
