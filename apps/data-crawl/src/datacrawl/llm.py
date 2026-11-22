from __future__ import annotations

import json
import re
import sys
import time
from typing import Any

from .cache import DiskCache
from .config import Settings

_REASONING = re.compile(r"<(reasoning|think|thinking)>.*?</\1>\s*", re.S | re.I)
_OPEN_REASONING = re.compile(r"^\s*<(reasoning|think|thinking)>.*?(?=\{)", re.S | re.I)


class LLM:
    """The only module that talks to a model. Everything goes through LiteLLM, model/key/base from env.

    Deterministic by construction: temperature 0, seeded, responses cached by (model, purpose, messages).
    If the model is not configured the caller must fall back to heuristics; see `enabled`.
    """

    def __init__(self, settings: Settings, cache: DiskCache, enabled: bool = True):
        self.s = settings
        self.cache = cache
        self.enabled = enabled and settings.llm_configured
        self.calls = 0
        self.cache_hits = 0
        self.json_mode = True  # switched off for the session the first time a provider garbles JSON-mode output
        self.model = settings.llm_model_resolved
        if self.enabled and self.model != settings.llm_model:
            print(f"    llm: routing {settings.llm_model!r} as {self.model!r} (OpenAI-compatible endpoint)", file=sys.stderr)
        if self.enabled:
            import litellm  # imported lazily so --no-llm runs never load it

            litellm.suppress_debug_info = True
            litellm.drop_params = True  # silently drop params a provider does not support
            self._litellm = litellm

    def json(self, purpose: str, system: str, user: str, max_tokens: int | None = None) -> dict[str, Any]:
        if not self.enabled:
            raise RuntimeError("LLM not configured; set LLM_MODEL and LLM_API_KEY or run with --no-llm")
        max_tokens = max_tokens or self.s.llm_max_tokens
        key = DiskCache.key(self.model, purpose, system, user)
        hit = self.cache.get_json("llm", key)
        if hit is not None:
            self.cache_hits += 1
            return hit
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        text = self._complete(messages, max_tokens, json_mode=self.json_mode)
        data = self._parse(text)
        if data is None and self.json_mode:
            # Some OpenAI-compatible gateways (Bedrock /openai/v1 with gpt-oss, for one) corrupt JSON-mode output.
            # Retry plain once; if plain parses, stop asking for JSON mode for the rest of this run.
            text = self._complete(messages, max_tokens, json_mode=False)
            data = self._parse(text)
            if data is not None:
                self.json_mode = False
                print("    llm: provider garbles response_format=json_object, continuing without it", file=sys.stderr)
        if data is None:  # one repair round, then give up on this item
            messages.append({"role": "assistant", "content": text})
            messages.append({"role": "user", "content": "That was not valid JSON. Reply with only the JSON object, no reasoning, no prose."})
            text = self._complete(messages, max_tokens, json_mode=False)
            data = self._parse(text)
        if data is None:
            raise ValueError(f"LLM returned non-JSON for purpose={purpose}: {text[:200]!r}")
        self.cache.put_json("llm", key, data)
        return data

    def _complete(self, messages: list[dict[str, str]], max_tokens: int, json_mode: bool) -> str:
        kwargs: dict[str, Any] = dict(
            model=self.model,
            messages=messages,
            temperature=0,
            seed=7,
            max_tokens=max_tokens,
            timeout=self.s.llm_timeout,
            api_key=self.s.llm_api_key,
        )
        if self.s.llm_api_base:
            kwargs["api_base"] = self.s.llm_api_base
        if self.s.llm_reasoning_effort:
            kwargs["reasoning_effort"] = self.s.llm_reasoning_effort
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        delay = 2.0
        for attempt in range(4):
            try:
                self.calls += 1
                resp = self._litellm.completion(**kwargs)
                return resp.choices[0].message.content or ""
            except Exception as e:  # noqa: BLE001 - provider errors are many and varied
                name = type(e).__name__
                retryable = any(k in name for k in ("RateLimit", "Timeout", "APIConnection", "ServiceUnavailable", "InternalServer"))
                if "response_format" in kwargs and ("response_format" in str(e) or "json_object" in str(e)):
                    kwargs.pop("response_format")  # provider lacks JSON mode; parse from text instead
                    continue
                if not retryable or attempt == 3:
                    raise
                print(f"    llm {name}, retrying in {delay:.0f}s", file=sys.stderr)
                time.sleep(delay)
                delay *= 2
        return ""

    @staticmethod
    def _parse(text: str) -> dict[str, Any] | None:
        """Tolerant JSON extraction: drops <reasoning>/<think> blocks and code fences, then takes the first
        balanced top-level {...} that parses. Never guesses beyond that."""
        text = (text or "").strip()
        text = _REASONING.sub("", text)
        text = _OPEN_REASONING.sub("", text)  # unterminated reasoning tag: drop everything before the first '{'
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.S).strip()
        try:
            data = json.loads(text)
            return data if isinstance(data, dict) else {"items": data}
        except json.JSONDecodeError:
            pass
        for start in (i for i, ch in enumerate(text) if ch == "{"):
            end = _balanced_end(text, start)
            if end is None:
                continue
            try:
                data = json.loads(text[start : end + 1])
                if isinstance(data, dict):
                    return data
            except json.JSONDecodeError:
                continue
        return None


def _balanced_end(s: str, start: int) -> int | None:
    depth, in_str, esc = 0, False, False
    for i in range(start, len(s)):
        ch = s[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i
    return None
