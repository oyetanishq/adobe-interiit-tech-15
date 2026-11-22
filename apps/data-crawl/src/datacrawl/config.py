from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

PROJECT_DIR = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_DIR / ".env")

LEVELS = {1: "intro", 2: "working", 3: "strong"}
KINDS = ("video_course", "book", "notes", "practice", "project")
FORMATS = ("video", "text", "interactive")
ACTIVITIES = ("watch", "read", "solve", "build")


@dataclass
class Settings:
    llm_model: str = field(default_factory=lambda: os.getenv("LLM_MODEL", ""))
    llm_api_key: str = field(default_factory=lambda: os.getenv("LLM_API_KEY", ""))
    llm_api_base: str = field(default_factory=lambda: os.getenv("LLM_API_BASE", ""))
    cache_dir: Path = field(default_factory=lambda: PROJECT_DIR / ".cache")
    http_timeout: float = 30.0
    llm_timeout: float = 90.0
    user_agent: str = "learning-buddy-datacrawl/0.1 (+open education resource indexer)"

    llm_reasoning_effort: str = field(default_factory=lambda: os.getenv("LLM_REASONING_EFFORT", ""))
    llm_max_tokens: int = field(default_factory=lambda: int(os.getenv("LLM_MAX_TOKENS", "8000")))

    @property
    def llm_configured(self) -> bool:
        return bool(self.llm_model and self.llm_api_key)

    @property
    def llm_model_resolved(self) -> str:
        """LiteLLM needs `provider/model`. A bare model id with an API base means an OpenAI-compatible endpoint
        (Bedrock's /openai/v1, Azure AI, vLLM, a LiteLLM proxy...), so we route it through the openai adapter.
        Without this, e.g. `openai.gpt-oss-120b-1:0` is mistaken for Bedrock-native and the reply fails to parse."""
        m = self.llm_model.strip()
        if m and "/" not in m and self.llm_api_base:
            return "openai/" + m
        return m
