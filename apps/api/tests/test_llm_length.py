"""Replies cut off by max_tokens (api/memory/llm.py): a reasoning model's thinking counts toward the limit, so a
cut-off reply is asked for once more with twice the room. A fake litellm.completion stands in for the model."""

from types import SimpleNamespace as NS

import pytest

from api.memory import llm
from api.memory.config import Settings

SETTINGS = Settings(base_url="http://x", api_key="k", model="m", max_tokens=100)


def reply(text, finish):
    return NS(choices=[NS(message=NS(content=text), finish_reason=finish)])


def chunks(parts, finish):
    """A stream: one chunk per text part, the last one carrying the finish reason."""
    out = [NS(usage=None, choices=[NS(delta=NS(content=p, tool_calls=None), finish_reason=None)]) for p in parts]
    out.append(NS(usage=None, choices=[NS(delta=NS(content=None, tool_calls=None), finish_reason=finish)]))
    return out


@pytest.fixture
def calls(monkeypatch):
    seen: list[dict] = []
    script: list = []

    def completion(**kwargs):
        seen.append(kwargs)
        return script.pop(0)

    monkeypatch.setattr(llm.litellm, "completion", completion)
    return seen, script


def test_chat_once_retries_a_cut_off_reply_with_twice_the_room(calls):
    seen, script = calls
    script += [reply("<reasoning>long thinking", "length"), reply('{"ok": true}', "stop")]
    assert llm.chat_once([{"role": "user", "content": "hi"}], SETTINGS, max_tokens=300) == '{"ok": true}'
    assert [c["max_tokens"] for c in seen] == [300, 600]


def test_chat_once_retries_only_once(calls):
    seen, script = calls
    script += [reply("cut", "length"), reply("still cut", "length")]
    assert llm.chat_once([{"role": "user", "content": "hi"}], SETTINGS) == "still cut"
    assert [c["max_tokens"] for c in seen] == [100, 200]


def test_chat_once_leaves_a_finished_reply_alone(calls):
    seen, script = calls
    script += [reply("done", "stop")]
    assert llm.chat_once([{"role": "user", "content": "hi"}], SETTINGS) == "done"
    assert len(seen) == 1


def test_stream_retries_when_only_thinking_came_back(calls):
    seen, script = calls
    script += [chunks(["<reasoning>thinking and thinking"], "length"), chunks(["Hello ", "there."], "stop")]
    shown: list[str] = []
    turn = llm.stream_turn([{"role": "user", "content": "hi"}], SETTINGS, on_text=shown.append)
    assert "".join(shown) == "Hello there."
    assert not turn.truncated
    assert [c["max_tokens"] for c in seen] == [100, 200]


def test_stream_keeps_a_reply_already_shown_and_marks_it_cut(calls):
    seen, script = calls
    script += [chunks(["A long answer that goes on and "], "length")]
    shown: list[str] = []
    turn = llm.stream_turn([{"role": "user", "content": "hi"}], SETTINGS, on_text=shown.append)
    assert turn.truncated
    assert len(seen) == 1  # no retry: it would repeat what the student already saw
    assert "".join(shown).startswith("A long answer")
