"""LLM and memory settings. The Kibo api builds ``Settings`` itself from its own env."""

from __future__ import annotations

import os
from dataclasses import dataclass

REQUIRED = ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL")


class ConfigError(RuntimeError):
    """Raised when the endpoint is not configured."""


@dataclass
class Settings:
    base_url: str
    api_key: str
    model: str
    temperature: float = 0.7
    max_tokens: int = 2000
    context_budget: int = 12_000
    consolidate_max_tokens: int = 4096
    profile_max_tokens: int = 1200
    auto_consolidate: bool = True
    # Seconds to wait for the provider (connecting, and between streamed chunks); None = the library's default.
    # Without it a provider that never answers holds a chat turn, its thread and its database connection
    # (docs/stress-testing/README.md, F3).
    timeout: float | None = None
    # Flipped to False the first time an endpoint rejects tool calling, so we
    # degrade to injected search results instead of crashing every turn.
    tools_supported: bool = True

    @property
    def litellm_model(self) -> str:
        """litellm needs a provider prefix when api_base is passed explicitly."""
        return self.model if "/" in self.model else f"openai/{self.model}"


def load_settings() -> Settings:
    """Settings from the process environment."""
    missing = [name for name in REQUIRED if not os.environ.get(name)]
    if missing:
        raise ConfigError(
            "Missing required environment variable(s): "
            + ", ".join(missing)
        )

    def _float(name: str, default: float) -> float:
        try:
            return float(os.environ.get(name, default))
        except ValueError:
            return default

    def _int(name: str, default: int) -> int:
        try:
            return int(os.environ.get(name, default))
        except ValueError:
            return default

    def _bool(name: str, default: bool) -> bool:
        raw = os.environ.get(name)
        if raw is None:
            return default
        return raw.strip().lower() not in {"0", "false", "no", "off"}

    return Settings(
        base_url=os.environ["LLM_BASE_URL"].rstrip("/"),
        api_key=os.environ["LLM_API_KEY"],
        model=os.environ["LLM_MODEL"],
        temperature=_float("LLM_TEMPERATURE", 0.7),
        max_tokens=_int("LLM_MAX_TOKENS", 2000),
        context_budget=_int("CONTEXT_BUDGET", 12_000),
        consolidate_max_tokens=_int("CONSOLIDATE_MAX_TOKENS", 4096),
        profile_max_tokens=_int("PROFILE_MAX_TOKENS", 1200),
        auto_consolidate=_bool("AUTO_CONSOLIDATE", True),
    )
