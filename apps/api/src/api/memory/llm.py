"""Thin litellm layer.

Everything that is specific to "bring your own OpenAI-compatible endpoint" lives
here: the provider prefix, explicit api_base/api_key, streaming delta assembly,
and graceful degradation when the endpoint has no tool-calling support.
"""

from __future__ import annotations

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

OnText = Callable[[str], None]


@dataclass
class AssistantTurn:
    content: str = ""
    tool_calls: list[dict] = field(default_factory=list)

    def as_message(self) -> dict:
        message: dict = {"role": "assistant", "content": self.content or None}
        if self.tool_calls:
            message["tool_calls"] = self.tool_calls
        return message


def _base_kwargs(
    settings: Settings, messages: list[dict], temperature: float | None = None
) -> dict:
    return {
        "model": settings.litellm_model,
        "api_base": settings.base_url,
        "api_key": settings.api_key,
        "messages": messages,
        "temperature": settings.temperature if temperature is None else temperature,
        "max_tokens": settings.max_tokens,
    }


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

    for chunk in response:
        usage = getattr(chunk, "usage", None)
        if usage is not None:
            state["usage"] = usage
        choices = getattr(chunk, "choices", None) or []
        if not choices:
            continue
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

    return AssistantTurn(content="".join(content), tool_calls=tool_calls)


def stream_turn(
    messages: list[dict],
    settings: Settings,
    tools: list[dict] | None = None,
    on_text: OnText | None = None,
    tool_choice: str | None = None,
) -> AssistantTurn:
    """Stream one assistant turn, retrying around unsupported parameters."""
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
            return _consume_stream(kwargs, on_text, state)
        except Exception as exc:
            message = str(exc)
            if state["emitted"]:
                raise  # already printed text; a retry would duplicate it
            if want_tools and _looks_like_tool_error(message):
                settings.tools_supported = False
                want_tools = False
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
    except Exception:
        if not json_mode:
            raise
        kwargs.pop("response_format", None)
        response = litellm.completion(**kwargs)

    message = response.choices[0].message
    content = _text_of(getattr(message, "content", None))

    # Some endpoints accept response_format but return nothing usable.
    if json_mode and not content.strip() and "response_format" in kwargs:
        kwargs.pop("response_format")
        response = litellm.completion(**kwargs)
        message = response.choices[0].message
        content = _text_of(getattr(message, "content", None))

    return content


