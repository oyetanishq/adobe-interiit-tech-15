"""Thin litellm layer.

Everything that is specific to "bring your own OpenAI-compatible endpoint" lives
here: the provider prefix, explicit api_base/api_key, streaming delta assembly,
and graceful degradation when the endpoint has no tool-calling support.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Callable
from dataclasses import dataclass, field

# Avoid a network round-trip for the model price map on every start.
os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")

import litellm

from .config import Settings
from .jsonx import ReasoningStreamFilter

litellm.drop_params = True
litellm.suppress_debug_info = True

log = logging.getLogger(__name__)

# A reasoning model's thinking counts toward max_tokens. When a reply still comes back cut off
# (finish_reason "length"), it is asked for once more with this many times the room.
LENGTH_RETRY_FACTOR = 2

OnText = Callable[[str], None]


@dataclass
class AssistantTurn:
    content: str = ""
    tool_calls: list[dict] = field(default_factory=list)
    # True when the reply hit max_tokens and stopped part-way (finish_reason "length")
    truncated: bool = False
    # True when the provider refused the tools and this reply was made without them
    tools_dropped: bool = False

    def as_message(self) -> dict:
        message: dict = {"role": "assistant", "content": self.content or None}
        if self.tool_calls:
            message["tool_calls"] = self.tool_calls
        return message


NO_TOOLS_NOTE = (
    "Your tools are unavailable for this reply: you cannot make a card or change anything now. Say so in one line and "
    "ask the student to try again in a moment. Never write a tool call, its name or its arguments out as text."
)


def _base_kwargs(
    settings: Settings, messages: list[dict], temperature: float | None = None
) -> dict:
    kwargs = {
        "model": settings.litellm_model,
        "api_base": settings.base_url,
        "api_key": settings.api_key,
        "messages": messages,
        "temperature": settings.temperature if temperature is None else temperature,
        "max_tokens": settings.max_tokens,
    }
    if settings.timeout:
        kwargs["timeout"] = settings.timeout
        # The provider's client would retry a timed-out call twice, so a provider that never answers kept a turn
        # open for 3 x timeout (6 x with the retry in stream_turn): docs/stress-testing/README.md, F3. Retries here
        # are ours, once, and never after a timeout.
        kwargs["max_retries"] = 0
    return kwargs


def _timed_out(exc: Exception) -> bool:
    return isinstance(exc, litellm.Timeout) or "timeout" in type(exc).__name__.lower()


def _text_of(value) -> str:
    """Some providers stream content as a list of parts instead of a string."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        parts = []
        for item in value:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and item.get("text"):
                parts.append(item["text"])
            elif getattr(item, "text", None):
                parts.append(item.text)
        return "".join(parts)
    return str(value)


def _merge_tool_call(acc: dict[int, dict], delta_call) -> None:
    index = getattr(delta_call, "index", None) or 0
    slot = acc.setdefault(
        index,
        {
            "id": "",
            "type": "function",
            "function": {"name": "", "arguments": ""},
        },
    )
    call_id = getattr(delta_call, "id", None)
    if call_id:
        slot["id"] = call_id
    function = getattr(delta_call, "function", None)
    if function is None:
        return
    name = getattr(function, "name", None)
    if name and not slot["function"]["name"]:
        slot["function"]["name"] = name
    arguments = getattr(function, "arguments", None)
    if arguments:
        slot["function"]["arguments"] += arguments


def _looks_like_tool_error(message: str) -> bool:
    lowered = message.lower()
    return any(word in lowered for word in ("tool", "function", "tool_choice"))


def _looks_like_stream_options_error(message: str) -> bool:
    lowered = message.lower()
    return "stream_options" in lowered or "include_usage" in lowered


def _consume_stream(kwargs: dict, on_text: OnText | None, state: dict) -> AssistantTurn:
    response = litellm.completion(**kwargs, stream=True)
    content: list[str] = []
    calls: dict[int, dict] = {}
    stream_filter = ReasoningStreamFilter()
    finish_reason = None

    for chunk in response:
        usage = getattr(chunk, "usage", None)
        if usage is not None:
            state["usage"] = usage
        choices = getattr(chunk, "choices", None) or []
        if not choices:
            continue
        finish_reason = getattr(choices[0], "finish_reason", None) or finish_reason
        delta = getattr(choices[0], "delta", None)
        if delta is None:
            continue

        text = _text_of(getattr(delta, "content", None))
        if text:
            content.append(text)
            visible = stream_filter.feed(text)
            if visible:
                state["emitted"] = True
                if on_text:
                    on_text(visible)

        for delta_call in getattr(delta, "tool_calls", None) or []:
            _merge_tool_call(calls, delta_call)

    tail = stream_filter.flush()
    if tail:
        state["emitted"] = True
        if on_text:
            on_text(tail)

    tool_calls = []
    for index in sorted(calls):
        call = calls[index]
        if not call["function"]["name"]:
            continue
        if not call["id"]:
            call["id"] = f"call_{index}"
        tool_calls.append(call)

    return AssistantTurn(content="".join(content), tool_calls=tool_calls, truncated=finish_reason == "length")


def stream_turn(
    messages: list[dict],
    settings: Settings,
    tools: list[dict] | None = None,
    on_text: OnText | None = None,
    tool_choice: str | None = None,
) -> AssistantTurn:
    """Stream one assistant turn, retrying around unsupported parameters.

    A turn cut off by max_tokens before any text reached the student (the thinking used up the room, or a tool
    call's arguments were cut) is asked for once more with twice the room. Once text has been shown a retry would
    repeat it, so the turn comes back with `truncated` set instead."""
    base = _base_kwargs(settings, messages)
    want_tools = bool(tools) and settings.tools_supported
    want_usage = True
    state: dict = {"emitted": False}

    for _ in range(3):
        kwargs = dict(base)
        if want_tools:
            kwargs["tools"] = tools
            if tool_choice:
                kwargs["tool_choice"] = tool_choice
        if want_usage:
            kwargs["stream_options"] = {"include_usage": True}

        try:
            turn = _consume_stream(kwargs, on_text, state)
            if turn.truncated and not state["emitted"] and not state.get("length_retried"):
                state["length_retried"] = True
                base["max_tokens"] = kwargs["max_tokens"] * LENGTH_RETRY_FACTOR
                log.warning("reply cut off at max_tokens=%s before any text; retrying with %s", kwargs["max_tokens"], base["max_tokens"])
                kwargs = {**kwargs, "max_tokens": base["max_tokens"]}
                turn = _consume_stream(kwargs, on_text, state)
            if turn.truncated:
                log.warning("reply cut off at max_tokens=%s", kwargs["max_tokens"])
            turn.tools_dropped = bool(state.get("tools_dropped"))
            return turn
        except Exception as exc:
            message = str(exc)
            if state["emitted"] or _timed_out(exc):
                raise  # already printed text (a retry would duplicate it), or waited the whole timeout already
            if want_tools and _looks_like_tool_error(message):
                # Not silent: without tools the model can only write a tool call out as text, which looks like a
                # card that never comes. Log it, and tell the model it can't change anything in this reply.
                log.error("provider refused the tools; replying without them: %s", message[:500])
                settings.tools_supported = False
                want_tools = False
                base["messages"] = [*base["messages"], {"role": "system", "content": NO_TOOLS_NOTE}]
                state["tools_dropped"] = True
                continue
            if want_usage and _looks_like_stream_options_error(message):
                want_usage = False
                continue
            if want_usage:
                want_usage = False
                continue
            raise

    return _consume_stream(dict(base), on_text, state)


def chat_once(
    messages: list[dict],
    settings: Settings,
    *,
    temperature: float | None = None,
    json_mode: bool = False,
    max_tokens: int | None = None,
) -> str:
    """Non-streaming completion used for consolidation, compaction, profile."""
    kwargs = _base_kwargs(settings, messages, temperature)
    if max_tokens is not None:
        kwargs["max_tokens"] = max_tokens
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}

    try:
        response = litellm.completion(**kwargs)
    except Exception as exc:
        if not json_mode or _timed_out(exc):
            raise
        kwargs.pop("response_format", None)
        response = litellm.completion(**kwargs)

    content, finish = _reply_of(response)

    # Some endpoints accept response_format but return nothing usable.
    if json_mode and not content.strip() and finish != "length" and "response_format" in kwargs:
        kwargs.pop("response_format")
        content, finish = _reply_of(litellm.completion(**kwargs))

    # Cut off by max_tokens (often the model's thinking used the room): ask once more with twice the room
    if finish == "length":
        kwargs["max_tokens"] = kwargs["max_tokens"] * LENGTH_RETRY_FACTOR
        log.warning("reply cut off; retrying with max_tokens=%s", kwargs["max_tokens"])
        content, finish = _reply_of(litellm.completion(**kwargs))
        if finish == "length":
            log.warning("reply still cut off at max_tokens=%s", kwargs["max_tokens"])

    return content


def _reply_of(response) -> tuple[str, str | None]:
    """The reply's text and why it stopped ("stop", "length", ...)."""
    choice = response.choices[0]
    return _text_of(getattr(choice.message, "content", None)), getattr(choice, "finish_reason", None)


