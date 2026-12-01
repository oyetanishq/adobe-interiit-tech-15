"""The profile one-pager injected at the start of every conversation."""

from __future__ import annotations

import re
from pathlib import Path

from .jsonx import extract_json_object
from .llm import chat_once
from .prompts import PROFILE_PROMPT
from .base import DEFAULT_PROFILE_BODY, PROFILE_SECTIONS, default_store

PROFILE_BODY = DEFAULT_PROFILE_BODY

PROFILE_MAX_CHARS = 2500
INDEX_MAX_CHARS = 3000
RECAP_MAX_CHARS = 2000

SECTION_RE = re.compile(r"^##\s+(.+)$", re.MULTILINE)
PROFILE_ALIASES = ["profile", "me", "user", "identity"]


def _clip(text: str, limit: int) -> str:
    text = text.strip()
    if len(text) <= limit:
        return text
    return text[: limit - 20].rstrip() + "\n… (truncated)"


def system_block(recap: str = "", root: Path | None = None, store=None) -> str:
    """Assemble the profile + index + recap block for the system prompt."""
    store = store or default_store(root)
    parts = [
        "<profile>",
        _clip(store.profile_text(), PROFILE_MAX_CHARS),
        "</profile>",
        "",
        "<memory_index>",
        _clip(store.index_text(), INDEX_MAX_CHARS),
        "</memory_index>",
    ]
    if recap.strip():
        parts += ["", "<recap>", _clip(recap, RECAP_MAX_CHARS), "</recap>"]
    return "\n".join(parts)


def update_profile(
    *,
    life_context: str | None = None,
    communication_style: str | None = None,
    autonomy: str | None = None,
    root: Path | None = None,
    store=None,
) -> bool:
    """Replace individual profile sections. Returns True when anything changed."""
    store = store or default_store(root)
    return store.update_profile(
        life_context=life_context,
        communication_style=communication_style,
        autonomy=autonomy,
    )


def notes_digest(root: Path | None = None, limit: int = 4000, store=None) -> str:
    """One line per durable note, used as input for profile regeneration."""
    store = store or default_store(root)
    lines = []
    for note in store.all_notes():
        if note.type in {"session", "daily", "weekly"}:
            continue
        lines.append(f"- {note.id} [{note.type}]: {note.summary(140)}")
    text = "\n".join(lines)
    return text[:limit]


def profile_patch(data) -> dict:
    if not isinstance(data, dict):
        return {}
    return {
        key: data[key].strip() for key in PROFILE_SECTIONS
        if isinstance(data.get(key), str) and data[key].strip()
    }


def propose_profile(settings, digest: str, current: str) -> dict:
    if not digest.strip():
        return {}

    messages = [
        {"role": "system", "content": PROFILE_PROMPT},
        {
            "role": "user",
            "content": (
                f"CURRENT PROFILE:\n{current}\n\n"
                f"NOTES:\n{digest}\n\nReturn the JSON object now."
            ),
        },
    ]

    try:
        raw = chat_once(
            messages,
            settings,
            temperature=0.2,
            json_mode=True,
            max_tokens=settings.profile_max_tokens,
        )
    except Exception:  # noqa: BLE001 - profile refresh is best-effort
        return {}
    return profile_patch(extract_json_object(raw))


def refresh_from_notes(settings, root: Path | None = None, store=None) -> bool:
    """Rewrite the profile sections from the note store. Returns True on change."""
    store = store or default_store(root)
    patch = propose_profile(settings, notes_digest(store=store), store.profile_text())
    return store.update_profile(**patch) if patch else False


__all__ = [
    "PROFILE_BODY",
    "notes_digest",
    "refresh_from_notes",
    "system_block",
    "update_profile",
]
