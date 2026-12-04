"""A chat reply that showed "Tool: set_college_courses / Args: {...}" as text and made no card: the provider's tool
refusal was silent, and nothing caught a call written out as text. Without a database."""

from __future__ import annotations

from types import SimpleNamespace as NS

import pytest

from api.chat import fake_call
from api.memory import llm
from api.memory.config import Settings


def test_a_tool_call_written_as_text_is_caught() -> None:
    assert fake_call('Preview change\nTool: set_college_courses\nArgs: { "include": true }')
    assert fake_call("I'll use make_it_fit with the later date.")
    assert not fake_call("I can add your college courses: tap Accept on the card below.")
    assert not fake_call("Set college courses is ready to review.")


def test_a_tool_refusal_is_not_silent(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    seen: list[dict] = []

    def completion(**kw):
        seen.append(kw)
        if "tools" in kw:
            raise RuntimeError("this model does not support tool_choice")
        return [NS(usage=None, choices=[NS(delta=NS(content="Sorry, I can't change that right now.", tool_calls=None), finish_reason="stop")])]

    monkeypatch.setattr(llm.litellm, "completion", completion)
    tool = {"type": "function", "function": {"name": "x", "parameters": {"type": "object", "properties": {}}}}
    turn = llm.stream_turn([{"role": "user", "content": "add my courses"}], Settings(base_url="http://x", api_key="k", model="m"), tools=[tool])
    assert turn.tools_dropped and "tools" not in seen[-1]
    assert seen[-1]["messages"][-1] == {"role": "system", "content": llm.NO_TOOLS_NOTE}
    assert "provider refused the tools" in caplog.text
