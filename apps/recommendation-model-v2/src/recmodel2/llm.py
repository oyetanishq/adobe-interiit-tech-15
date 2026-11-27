"""The one place a language model is called from. Only the offline steps use it: proposing graph
edges, writing quiz questions, judging the quiz bank, and the LLM baselines in the evaluation.
Nothing that builds or replans a roadmap imports this module.

The configuration is the same as apps/data-crawl: LiteLLM, with the model named in the environment.

    LLM_MODEL=openai/gpt-4o-mini     provider/model
    LLM_API_KEY=...
    LLM_API_BASE=...                 optional
"""

from __future__ import annotations

import json
import os
from typing import Callable

# (system prompt, user prompt) -> the model's reply
Complete = Callable[[str, str], str]


class NoModel(RuntimeError):
    pass


def configured() -> bool:
    return bool(os.environ.get("LLM_MODEL"))


def from_env() -> Complete:
    """A completion function for the configured model. Raises NoModel when none is configured or
    the optional `llm` extra is not installed (`uv sync --extra llm`)."""
    model = os.environ.get("LLM_MODEL")
    if not model:
        raise NoModel("set LLM_MODEL (and LLM_API_KEY) to run this step")
    try:
        import litellm
    except ImportError as exc:  # the engine itself never needs it
        raise NoModel("install the model client first: uv sync --extra llm") from exc
    base = os.environ.get("LLM_API_BASE") or None
    if base and "/" not in model:
        model = f"openai/{model}"

    def complete(system: str, user: str) -> str:
        reply = litellm.completion(
            model=model,
            api_key=os.environ.get("LLM_API_KEY") or None,
            api_base=base,
            temperature=0,
            max_tokens=int(os.environ.get("LLM_MAX_TOKENS") or 8000),
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        )
        return reply.choices[0].message.content or ""

    return complete


def parse_json(reply: str):
    """The JSON value in a reply, also when the model wrapped it in a code fence or added a sentence."""
    text = reply.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else ""
        text = text.rsplit("```", 1)[0]
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    for opener, closer in (("{", "}"), ("[", "]")):
        start, end = text.find(opener), text.rfind(closer)
        if 0 <= start < end:
            try:
                return json.loads(text[start : end + 1])
            except json.JSONDecodeError:
                continue
    raise ValueError("the reply holds no JSON")
