"""The storage interface. ``SqliteStore`` is the one implementation: one SQLite file,
scoped per owner (the Learning Buddy keeps one per student).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from .store import Note

PROFILE_SECTIONS = {
    "life_context": "Life context",
    "communication_style": "Communication style",
    "autonomy": "Autonomy",
}
DEFAULT_PROFILE = {
    "life_context": "(Not learned yet. Consolidation fills this in from memory notes.)",
    "communication_style": "(Not learned yet. Default: concise, plain language, no filler.)",
    "autonomy": "Ask before irreversible actions. Act without asking on read-only lookups.",
}
DEFAULT_PROFILE_BODY = "\n\n".join(
    f"## {title}\n{DEFAULT_PROFILE[key]}" for key, title in PROFILE_SECTIONS.items()
) + "\n"


@dataclass
class SessionRef:
    """A saved transcript that still needs consolidating."""

    id: str
    transcript: str
    consolidated_hash: str | None = None
    note: Note | None = None


@runtime_checkable
class MemoryStore(Protocol):
    label: str

    def ensure(self) -> None: ...
    def all_notes(self) -> list[Note]: ...
    def get_note(self, note_id: str) -> Note | None: ...
    def unique_id(self, base: str) -> str: ...
    def save_note(
        self,
        note: Note,
        *,
        op: str,
        actor: str,
        session_id: str | None = None,
    ) -> None: ...
    def delete_note(self, note_id: str, *, actor: str, session_id: str | None = None) -> None: ...

    def save_session(self, transcript: str, session_id: str) -> Note: ...
    def mark_consolidated(self, session_id: str, transcript: str) -> None: ...
    def pending_sessions(self) -> list[SessionRef]: ...
    def append_daily(self, summary: str) -> Note: ...

    def profile_text(self) -> str: ...
    def update_profile(
        self,
        *,
        life_context: str | None = None,
        communication_style: str | None = None,
        autonomy: str | None = None,
    ) -> bool: ...
    def index_text(self) -> str: ...
    def refresh_index(self) -> None: ...
    def render_note(self, note: Note) -> str: ...

    def record(self, kind: str, message: str) -> None: ...
    def recent_events(self, limit: int = 5) -> list[str]: ...
    def stats(self) -> dict: ...


def default_store(root=None) -> MemoryStore:
    """There is no implicit store: callers pass the student's ``store=``."""
    raise TypeError("pass store=: build one with create_store(db_path=..., owner_id=...)")


def create_store(settings=None, *, db_path=None, owner_id: str = "local", **_):
    """A SQLite store at ``db_path`` (or ``settings.db_path``), scoped to ``owner_id``."""
    from .sqlite_store import SqliteStore

    path = db_path or getattr(settings, "db_path", None)
    if path is None:
        raise ValueError("create_store needs db_path")
    return SqliteStore(path, owner_id=owner_id)


__all__ = [
    "DEFAULT_PROFILE_BODY",
    "MemoryStore",
    "SessionRef",
    "create_store",
    "default_store",
]
