"""How the student feels (api/feelings.py), and what a chat turn does with it (api/chat.py): a `mood` event at once
from the words, the model's opening line steered by it, and the helpline with any crisis. The chat-turn tests need
the throwaway database (skipped without one; see conftest.py)."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import pytest

from api import chat, feelings
from tests.seeded import plain_students


@pytest.mark.parametrize(
    ("message", "feeling"),
    [
        ("I'm so sad today", "sad"),
        ("feeling really low after the result", "sad"),
        ("exams next week and I'm super stressed", "stressed"),
        ("bahut tension ho rahi hai", "stressed"),
        ("this is so frustrating, nothing works", "frustrated"),
        ("I'm exhausted", "tired"),
        ("aaj bahut thak gaya hu", "tired"),
        ("I don't understand recursion at all", "confused"),
        ("recursion samajh nahi aa raha", "confused"),
        ("yay I passed the quiz, so happy!", "happy"),
        ("I'm happy but also stressed about the deadline", "stressed"),  # a worry beside relief is still a worry
    ],
)
def test_words_find_the_feeling(message: str, feeling: str) -> None:
    assert feelings.from_words(message) == feeling


@pytest.mark.parametrize(
    "message",
    [
        "What should I learn next?",
        "I'm not sad anymore",
        "no longer stressed, thanks",
        "I am not tired at all",
    ],
)
def test_no_feeling_or_a_negated_one(message: str) -> None:
    assert feelings.from_words(message) is None


def test_crisis_is_never_negated() -> None:
    assert feelings.crisis("I want to die")
    assert feelings.crisis("sometimes I think about suicide")
    assert feelings.crisis("I don't want to live like this")
    assert feelings.crisis("I'm not suicidal, just tired")  # better a helpline shown once too often than missed
    assert not feelings.crisis("this deadline is killing me")


def test_hints() -> None:
    assert feelings.hint(None, False) is None and feelings.hint("neutral", False) is None
    assert "lighter_day" in feelings.hint("stressed", False)
    assert "lighter_day" not in feelings.hint("sad", False)
    crisis = feelings.hint(None, True)
    assert feelings.HELPLINE["phone"] in crisis and "Don't call tools" in crisis


# ---------------------------------------------------------------- inside a chat turn


def _events(stream: Any) -> list[tuple[str, Any]]:
    out = []
    for block in stream:
        kind = block.split("\n", 1)[0].removeprefix("event: ")
        out.append((kind, json.loads(block.split("data: ", 1)[1])))
    return out


@pytest.fixture
def uid(api_client: Any) -> int:
    from api.db import connect

    p = plain_students()[7 % len(plain_students())]
    with connect() as db:
        u = db.execute("SELECT id FROM users WHERE email = %s", (p["email"],)).fetchone()["id"]
        db.execute("DELETE FROM chat_sessions WHERE user_id = %s", (u,))
        db.execute("DELETE FROM dashboard_state WHERE user_id = %s", (u,))
    return u


@pytest.fixture
def model(monkeypatch: pytest.MonkeyPatch) -> list[list[dict[str, Any]]]:
    """A stand-in for the reply model that records what it was sent."""
    import api.memory.llm as mllm

    seen: list[list[dict[str, Any]]] = []

    def fake_turn(msgs: list[dict[str, Any]], *_a: Any, on_text: Any = None, **_k: Any) -> Any:
        seen.append(msgs)
        on_text and on_text("I hear you.")
        return SimpleNamespace(tool_calls=[], content="I hear you.", truncated=False)

    monkeypatch.setattr(mllm, "stream_turn", fake_turn)
    monkeypatch.setattr(chat.llm, "settings", lambda: SimpleNamespace())
    return seen


def test_a_feeling_reaches_the_page_first_and_steers_the_reply(uid: int, model: list[list[dict[str, Any]]]) -> None:
    ev = _events(chat.turn(uid, "Test Student", "I'm so stressed about the exams"))
    assert ev[0] == ("mood", {"feeling": "stressed", "source": "words"}), ev
    assert "support" not in [k for k, _ in ev] and ev[-1][0] == "done"
    steer = [m["content"] for m in model[0] if m["role"] == "system" and "<feeling_check>" in m["content"]]
    assert steer and "lighter_day" in steer[0]
    from api.db import connect

    with connect() as db:
        # the feeling itself is not stored anywhere: only the message, as every message is
        rows = db.execute("SELECT content FROM chat_messages m JOIN chat_sessions s ON s.id = m.session_id WHERE s.user_id = %s ORDER BY m.id", (uid,)).fetchall()
        assert [r["content"] for r in rows] == ["I'm so stressed about the exams", "I hear you."]


def test_a_crisis_brings_the_helpline_and_is_never_asked_about(uid: int, model: list[list[dict[str, Any]]]) -> None:
    # "change my plan or compare goals" alone would get a clarifying question; with a crisis it never does
    ev = _events(chat.turn(uid, "Test Student", "change my plan or compare goals, I want to die"))
    kinds = [k for k, _ in ev]
    assert kinds[:2] == ["support", "mood"] and "clarify" not in kinds, ev
    assert dict(ev)["support"]["phone"] == "14416" and dict(ev)["mood"]["feeling"] == "sad"
    steer = [m["content"] for m in model[0] if m["role"] == "system" and "<feeling_check>" in m["content"]]
    assert steer and "Tele-MANAS" in steer[0]


def test_a_plain_question_has_no_feeling(uid: int, model: list[list[dict[str, Any]]]) -> None:
    ev = _events(chat.turn(uid, "Test Student", "What should I learn next?"))
    assert not {"mood", "support"} & {k for k, _ in ev}
    assert not [m for m in model[0] if m["role"] == "system" and "<feeling_check>" in m["content"]]


def test_the_model_check_corrects_the_words(uid: int, model: list[list[dict[str, Any]]], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(chat.llm, "enabled", lambda: True)
    monkeypatch.setattr(feelings, "from_model", lambda _m: ("neutral", False))
    ev = _events(chat.turn(uid, "Test Student", "how do I fix the stressed syllable in my essay?"))
    moods = [d for k, d in ev if k == "mood"]
    assert moods == [{"feeling": "stressed", "source": "words"}, {"feeling": "neutral", "source": "model"}], ev
    assert ev[-1][0] == "done"
