"""SQLite implementation of the memory store interface.

Facts, aliases and links are rows; ``memory_notes.body`` is a rendered cache
written in the same transaction as revisions and memory commits.
"""

from __future__ import annotations

import json
import re
import sqlite3
from contextlib import contextmanager
from dataclasses import replace
from datetime import date, datetime
from difflib import unified_diff
from pathlib import Path

from .base import DEFAULT_PROFILE, PROFILE_SECTIONS, SessionRef
from .store import (
    Note,
    _split_frontmatter,
    canonical_transcript,
    content_hash,
    render_index_text,
    slugify,
    strip_frontmatter,
)

SCHEMA_VERSION = 2
STATED_ON_RE = re.compile(r"stated on (\d{4}-\d{2}-\d{2})")

SCHEMA = """
CREATE TABLE IF NOT EXISTS owners (
  id         TEXT PRIMARY KEY,
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
INSERT OR IGNORE INTO owners (id) VALUES ('local');

CREATE TABLE IF NOT EXISTS memory_notes (
  pk          INTEGER PRIMARY KEY AUTOINCREMENT,
  owner_id    TEXT NOT NULL REFERENCES owners(id) ON DELETE CASCADE,
  note_id     TEXT NOT NULL,
  type        TEXT NOT NULL,
  body        TEXT NOT NULL,
  created_at  TEXT NOT NULL,
  updated_at  TEXT NOT NULL,
  deleted_at  TEXT,
  archived_at TEXT,
  UNIQUE (owner_id, note_id)
);

CREATE TABLE IF NOT EXISTS note_facts (
  id             INTEGER PRIMARY KEY AUTOINCREMENT,
  note_pk        INTEGER NOT NULL REFERENCES memory_notes(pk) ON DELETE CASCADE,
  content        TEXT NOT NULL,
  position       INTEGER NOT NULL DEFAULT 0,
  stated_on      TEXT,
  source_session TEXT,
  deleted_at     TEXT
);

CREATE TABLE IF NOT EXISTS note_aliases (
  note_pk  INTEGER NOT NULL REFERENCES memory_notes(pk) ON DELETE CASCADE,
  alias    TEXT NOT NULL,
  position INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (note_pk, alias)
);

CREATE TABLE IF NOT EXISTS note_links (
  from_note_pk INTEGER NOT NULL REFERENCES memory_notes(pk) ON DELETE CASCADE,
  to_note_id   TEXT NOT NULL,
  PRIMARY KEY (from_note_pk, to_note_id)
);

CREATE TABLE IF NOT EXISTS note_revisions (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  note_pk    INTEGER NOT NULL REFERENCES memory_notes(pk) ON DELETE CASCADE,
  version    INTEGER NOT NULL,
  op         TEXT NOT NULL,
  snapshot   TEXT NOT NULL,
  actor      TEXT NOT NULL,
  session_id TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  UNIQUE (note_pk, version)
);

CREATE TABLE IF NOT EXISTS profiles (
  owner_id            TEXT PRIMARY KEY REFERENCES owners(id) ON DELETE CASCADE,
  life_context        TEXT,
  communication_style TEXT,
  autonomy            TEXT,
  generated_at        TEXT
);

CREATE TABLE IF NOT EXISTS chat_sessions (
  id                TEXT PRIMARY KEY,
  owner_id          TEXT NOT NULL REFERENCES owners(id) ON DELETE CASCADE,
  started_at        TEXT NOT NULL,
  ended_at          TEXT,
  transcript        TEXT NOT NULL,
  consolidated_hash TEXT,
  consolidated_at   TEXT
);

CREATE TABLE IF NOT EXISTS events (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  owner_id   TEXT NOT NULL REFERENCES owners(id) ON DELETE CASCADE,
  kind       TEXT NOT NULL,
  message    TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_notes_owner   ON memory_notes(owner_id, note_id);
CREATE INDEX IF NOT EXISTS idx_aliases       ON note_aliases(lower(alias));
CREATE INDEX IF NOT EXISTS idx_facts_note    ON note_facts(note_pk) WHERE deleted_at IS NULL;
CREATE INDEX IF NOT EXISTS idx_links_to      ON note_links(to_note_id);
CREATE INDEX IF NOT EXISTS idx_sessions      ON chat_sessions(owner_id, started_at);
CREATE INDEX IF NOT EXISTS idx_events_owner  ON events(owner_id, created_at);
"""

HISTORY_SCHEMA = (
    "ALTER TABLE note_revisions ADD COLUMN event_id INTEGER REFERENCES events(id)",
    "ALTER TABLE note_revisions ADD COLUMN state TEXT",
    "CREATE INDEX idx_revisions_event ON note_revisions(event_id)",
    "CREATE TABLE profile_revisions (event_id INTEGER PRIMARY KEY REFERENCES events(id), "
    "before_state TEXT NOT NULL, after_state TEXT NOT NULL)",
    "ALTER TABLE chat_sessions ADD COLUMN consolidated_chars INTEGER",
)


class SqliteStore:
    label = "sqlite"
    owner_id = "local"

    def __init__(self, path: str | Path, *, owner_id: str = "local") -> None:
        # Every row is scoped by owner_id, so one database can hold several users' memories.
        if not owner_id or not owner_id.strip():
            raise ValueError("owner_id must be a nonempty string")
        self.owner_id = owner_id
        self.path = (
            Path(path).expanduser().resolve()
        )
        self._conn: sqlite3.Connection | None = None
        self._ready = False
        self._event_id: int | None = None

    # --------------------------------------------------------------- lifecycle
    def _connect(self) -> sqlite3.Connection:
        if self._conn is None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(
                self.path,
                isolation_level=None,
            )
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA busy_timeout = 5000")
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute("PRAGMA foreign_keys = ON")
            self._conn = conn
        return self._conn

    @contextmanager
    def _write(self):
        conn = self._connect()
        if conn.in_transaction:
            yield conn
            return
        conn.execute("BEGIN IMMEDIATE")
        try:
            yield conn
            conn.commit()
        except BaseException:
            conn.rollback()
            raise

    def ensure(self) -> None:
        if self._ready:
            return
        with self._write() as conn:
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            if version > SCHEMA_VERSION:
                raise RuntimeError(f"SQLite schema v{version} requires a newer api.memory")
            if version == 0:
                for statement in SCHEMA.strip().split(";"):
                    if statement.strip():
                        conn.execute(statement)
            if version < 2:
                for statement in HISTORY_SCHEMA:
                    conn.execute(statement)
            conn.execute("INSERT OR IGNORE INTO owners (id) VALUES (?)", (self.owner_id,))
            conn.execute(
                "INSERT OR IGNORE INTO profiles (owner_id, life_context, "
                "communication_style, autonomy) VALUES (?, ?, ?, ?)",
                (self.owner_id, *DEFAULT_PROFILE.values()),
            )
            if version == 1:
                self._baseline(conn)
            if version < SCHEMA_VERSION:
                conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        self._ready = True

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None
            self._ready = False

    # ------------------------------------------------------------------- notes
    def all_notes(self) -> list[Note]:
        self.ensure()
        rows = self._connect().execute(
            """
            SELECT * FROM memory_notes
            WHERE owner_id = ? AND deleted_at IS NULL AND type != 'session'
            ORDER BY note_id
            """,
            (self.owner_id,),
        ).fetchall()
        return [self._row_to_note(row) for row in rows]

    def _row_to_note(self, row: sqlite3.Row) -> Note:
        conn = self._connect()
        facts = [
            item["content"]
            for item in conn.execute(
                "SELECT content FROM note_facts "
                "WHERE note_pk = ? AND deleted_at IS NULL "
                "ORDER BY position, id",
                (row["pk"],),
            )
        ]
        aliases = [
            item["alias"]
            for item in conn.execute(
                "SELECT alias FROM note_aliases "
                "WHERE note_pk = ? ORDER BY position, alias",
                (row["pk"],),
            )
        ]
        data, _ = _split_frontmatter(row["body"])
        extra = {key: str(value) for key, value in data.items()
                 if key not in {"id", "type", "aliases", "created", "updated", "archived"}}
        if row["archived_at"]:
            extra["archived"] = "true"
        return Note(
            id=row["note_id"],
            type=row["type"],
            aliases=aliases,
            facts=facts,
            created=str(row["created_at"])[:10],
            updated=str(row["updated_at"])[:10],
            path=None,
            extra=extra,
        )

    def get_note(self, note_id: str) -> Note | None:
        self.ensure()
        wanted = (note_id or "").strip()
        if not wanted:
            return None
        conn = self._connect()
        row = conn.execute(
            "SELECT pk FROM memory_notes WHERE owner_id = ? AND note_id = ? "
            "AND deleted_at IS NULL AND type != 'session'",
            (self.owner_id, wanted),
        ).fetchone()
        if row is not None:
            return self._note_by_pk(row["pk"])
        matches = conn.execute(
            """
            SELECT DISTINCT n.pk
            FROM memory_notes n
            JOIN note_aliases a ON a.note_pk = n.pk
            WHERE n.owner_id = ? AND n.deleted_at IS NULL AND n.type != 'session'
              AND lower(a.alias) = lower(?)
            """,
            (self.owner_id, wanted),
        ).fetchall()
        if len(matches) == 1:
            return self._note_by_pk(matches[0]["pk"])
        return None

    def _note_by_pk(self, pk: int) -> Note | None:
        row = self._connect().execute(
            """
            SELECT * FROM memory_notes
            WHERE pk = ? AND owner_id = ? AND deleted_at IS NULL AND type != 'session'
            """,
            (pk, self.owner_id),
        ).fetchone()
        return self._row_to_note(row) if row is not None else None

    def unique_id(self, base: str) -> str:
        self.ensure()
        existing = {row[0] for row in self._connect().execute(
            "SELECT note_id FROM memory_notes WHERE owner_id = ?", (self.owner_id,)
        )}
        candidate = slugify(base)
        if candidate not in existing:
            return candidate
        for number in range(2, 100):
            if f"{candidate}-{number}" not in existing:
                return f"{candidate}-{number}"
        import uuid

        return f"{candidate}-{uuid.uuid4().hex[:6]}"

    def save_note(
        self,
        note: Note,
        *,
        op: str,
        actor: str,
        session_id: str | None = None,
    ) -> None:
        self.ensure()
        today = date.today().isoformat()
        with self.change(actor, f"{op} {note.id}"):
            conn = self._connect()
            row = conn.execute(
                "SELECT pk, created_at, body, deleted_at FROM memory_notes "
                "WHERE owner_id = ? AND note_id = ?",
                (self.owner_id, note.id),
            ).fetchone()
            note = replace(note, path=None, extra=dict(note.extra))
            note.created = str(row["created_at"])[:10] if row else note.created or today
            note.updated = note.updated or today
            archived = note.extra.get("archived", "").lower() == "true"
            archived_at = note.updated if archived else None
            body = note.to_markdown()
            if row is None:
                cursor = conn.execute(
                    "INSERT INTO memory_notes "
                    "(owner_id, note_id, type, body, created_at, updated_at, archived_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (self.owner_id, note.id, note.type, body, note.created, note.updated, archived_at),
                )
                pk = int(cursor.lastrowid)
            else:
                pk = int(row["pk"])
                if row["deleted_at"] is None and row["body"] == body:
                    return
                conn.execute(
                    "UPDATE memory_notes SET type = ?, body = ?, updated_at = ?, "
                    "archived_at = ?, deleted_at = NULL WHERE pk = ?",
                    (note.type, body, note.updated, archived_at, pk),
                )

            self._sync_facts(conn, pk, note.facts, session_id)
            self._sync_aliases(conn, pk, note.aliases)
            self._sync_links(conn, pk, note.links)
            # Record the state actually stored after normalizing facts and aliases.
            saved = self._note_by_pk(pk)
            self._revision(conn, pk, op, actor, self._event_id, saved, session_id)

    @staticmethod
    def _note_state(note: Note) -> str:
        return json.dumps({
            "id": note.id, "type": note.type, "aliases": note.aliases,
            "facts": note.facts, "created": note.created, "updated": note.updated,
            "extra": note.extra,
        }, ensure_ascii=False, sort_keys=True)

    @classmethod
    def _revision(cls, conn, pk, op, actor, event_id, note, session_id=None) -> None:
        conn.execute(
            "INSERT INTO note_revisions "
            "(note_pk, version, op, snapshot, actor, session_id, event_id, state) "
            "SELECT ?, COALESCE(MAX(version), 0) + 1, ?, ?, ?, ?, ?, ? "
            "FROM note_revisions WHERE note_pk = ?",
            (pk, op, note.to_markdown() if note else "", actor, session_id,
             event_id, cls._note_state(note) if note else None, pk),
        )

    def _sync_facts(
        self,
        conn: sqlite3.Connection,
        pk: int,
        facts: list[str],
        session_id: str | None,
    ) -> None:
        desired = list(dict.fromkeys(fact for fact in facts if fact.strip()))
        existing = {
            row["content"]: row["id"]
            for row in conn.execute(
                "SELECT id, content FROM note_facts "
                "WHERE note_pk = ? AND deleted_at IS NULL",
                (pk,),
            )
        }
        now = datetime.now().isoformat(timespec="seconds")
        for content, fact_id in existing.items():
            if content not in desired:
                conn.execute(
                    "UPDATE note_facts SET deleted_at = ? WHERE id = ?",
                    (now, fact_id),
                )
        for position, content in enumerate(desired):
            stated = STATED_ON_RE.search(content)
            stated_on = stated.group(1) if stated else None
            if content in existing:
                conn.execute(
                    "UPDATE note_facts SET position = ?, stated_on = ? WHERE id = ?",
                    (position, stated_on, existing[content]),
                )
            else:
                conn.execute(
                    "INSERT INTO note_facts "
                    "(note_pk, content, position, stated_on, source_session) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (pk, content, position, stated_on, session_id),
                )

    def _sync_aliases(
        self, conn: sqlite3.Connection, pk: int, aliases: list[str]
    ) -> None:
        desired = list(dict.fromkeys(alias for alias in aliases if alias.strip()))
        existing = {
            row["alias"]
            for row in conn.execute(
                "SELECT alias FROM note_aliases WHERE note_pk = ?", (pk,)
            )
        }
        for alias in existing - set(desired):
            conn.execute(
                "DELETE FROM note_aliases WHERE note_pk = ? AND alias = ?",
                (pk, alias),
            )
        for position, alias in enumerate(desired):
            conn.execute(
                "INSERT INTO note_aliases (note_pk, alias, position) "
                "VALUES (?, ?, ?) "
                "ON CONFLICT(note_pk, alias) DO UPDATE SET position = excluded.position",
                (pk, alias, position),
            )

    def _sync_links(
        self, conn: sqlite3.Connection, pk: int, links: list[str]
    ) -> None:
        desired = list(dict.fromkeys(link.strip() for link in links if link.strip()))
        existing = {
            row["to_note_id"]
            for row in conn.execute(
                "SELECT to_note_id FROM note_links WHERE from_note_pk = ?", (pk,)
            )
        }
        for link in existing - set(desired):
            conn.execute(
                "DELETE FROM note_links WHERE from_note_pk = ? AND to_note_id = ?",
                (pk, link),
            )
        for link in desired:
            conn.execute(
                "INSERT OR IGNORE INTO note_links (from_note_pk, to_note_id) "
                "VALUES (?, ?)",
                (pk, link),
            )

    def delete_note(self, note_id: str, *, actor: str, session_id: str | None = None) -> None:
        self.ensure()
        with self.change(actor, f"remove {note_id}"):
            conn = self._connect()
            row = conn.execute(
                "SELECT pk, type FROM memory_notes "
                "WHERE owner_id = ? AND note_id = ? AND deleted_at IS NULL AND type != 'session'",
                (self.owner_id, note_id),
            ).fetchone()
            if row is None:
                raise KeyError(f"no note with id {note_id!r}")
            if row["type"] == "workstream" and actor != "forget":
                note = self._note_by_pk(row["pk"])
                note.extra["archived"] = "true"
                note.updated = date.today().isoformat()
                self.save_note(note, op="archive", actor=actor, session_id=session_id)
            else:
                self._remove_note(conn, row["pk"], "delete", actor, session_id)

    def _remove_note(self, conn, pk, op, actor, session_id=None) -> None:
        conn.execute("UPDATE memory_notes SET deleted_at = datetime('now') WHERE pk = ?", (pk,))
        self._revision(conn, pk, op, actor, self._event_id, None, session_id)

    def render_note(self, note: Note) -> str:
        return note.to_markdown()

    # ---------------------------------------------------------------- sessions
    def save_session(self, transcript: str, session_id: str) -> Note:
        self.ensure()
        note_id = session_id if session_id.startswith("session-") else f"session-{session_id}"
        with self._write() as conn:
            conn.execute(
                "INSERT INTO chat_sessions (id, owner_id, started_at, transcript) "
                "VALUES (?, ?, datetime('now'), ?) "
                "ON CONFLICT(id) DO UPDATE SET transcript = excluded.transcript "
                "WHERE chat_sessions.owner_id = excluded.owner_id "
                "AND chat_sessions.transcript != excluded.transcript",
                (note_id, self.owner_id, transcript),
            )
            row = self.get_session(note_id)
            if row is None:
                raise KeyError(note_id)
            return row.note

    def get_session(self, session_id: str) -> SessionRef | None:
        self.ensure()
        row = self._connect().execute(
            "SELECT * FROM chat_sessions WHERE id = ? AND owner_id = ?",
            (session_id, self.owner_id),
        ).fetchone()
        return self._session_ref(row) if row else None

    @staticmethod
    def _session_ref(row) -> SessionRef:
        day = row["started_at"][:10]
        marker = row["consolidated_hash"]
        note = Note(
            id=row["id"], type="session", created=day, updated=day,
            facts=[line for line in row["transcript"].splitlines() if line.strip()],
            extra={"consolidated_hash": marker} if marker else {},
        )
        return SessionRef(note.id, row["transcript"], marker, note)

    def mark_consolidated(self, session_id: str, transcript: str) -> None:
        self.ensure()
        with self._write() as conn:
            self.check_session(session_id, transcript)
            conn.execute(
                "UPDATE chat_sessions SET consolidated_hash = ?, consolidated_chars = ?, "
                "consolidated_at = datetime('now') "
                "WHERE id = ? AND owner_id = ?",
                (content_hash(transcript), len(canonical_transcript(transcript)), session_id, self.owner_id),
            )

    def unconsolidated_text(self, session_id: str, transcript: str) -> str:
        self.ensure()
        row = self._connect().execute(
            "SELECT consolidated_hash, consolidated_chars FROM chat_sessions "
            "WHERE id = ? AND owner_id = ?", (session_id, self.owner_id),
        ).fetchone()
        if row and row["consolidated_chars"]:
            text = canonical_transcript(transcript)
            end = row["consolidated_chars"]
            if content_hash(text[:end]) == row["consolidated_hash"]:
                return text[end:].lstrip("\n")
        return transcript

    def check_session(self, session_id: str, transcript: str) -> bool:
        session = self.get_session(session_id)
        expected = content_hash(transcript)
        if session is None or content_hash(session.transcript) != expected:
            raise RuntimeError("The saved transcript changed. Run /dream again.")
        return session.consolidated_hash != expected

    def pending_sessions(self) -> list[SessionRef]:
        self.ensure()
        rows = self._connect().execute(
            "SELECT * FROM chat_sessions WHERE owner_id = ? ORDER BY started_at, id",
            (self.owner_id,),
        )
        return [self._session_ref(row) for row in rows if row["transcript"].strip()
                and row["consolidated_hash"] != content_hash(row["transcript"])]

    def recent_sessions(self, limit: int = 20) -> list[str]:
        self.ensure()
        rows = self._connect().execute(
            "SELECT id, started_at, transcript, consolidated_hash FROM chat_sessions "
            "WHERE owner_id = ? ORDER BY started_at DESC, id DESC LIMIT ?",
            (self.owner_id, limit),
        )
        return [
            f'{row["id"]}  {row["started_at"][:10]}  '
            + ("consolidated" if row["consolidated_hash"] == content_hash(row["transcript"]) else "pending")
            for row in rows
        ]

    def append_daily(self, summary: str) -> Note:
        today = date.today().isoformat()
        with self.change("session", f"update daily note for {today}"):
            note = self.get_note(f"daily-{today}") or Note(
                id=f"daily-{today}", type="daily", aliases=["today", "daily", today],
            )
            note.facts.append(f"{datetime.now().strftime('%H:%M')} — {summary}")
            self.save_note(note, op="update", actor="session")
            return note

    # ----------------------------------------------------------------- profile
    @staticmethod
    def _render_profile(values: dict) -> str:
        return "\n\n".join(
            f"## {title}\n{values[key]}"
            for key, title in PROFILE_SECTIONS.items() if values[key]
        )

    def _profile_values(self, conn) -> dict:
        row = conn.execute(
            "SELECT life_context, communication_style, autonomy FROM profiles WHERE owner_id = ?",
            (self.owner_id,),
        ).fetchone()
        return dict(row) if row else DEFAULT_PROFILE.copy()

    def profile_text(self) -> str:
        self.ensure()
        return self._render_profile(self._profile_values(self._connect()))

    def update_profile(
        self,
        *,
        life_context: str | None = None,
        communication_style: str | None = None,
        autonomy: str | None = None,
    ) -> bool:
        values = (life_context, communication_style, autonomy)
        patch = {key: value.strip() for key, value in zip(PROFILE_SECTIONS, values)
                 if isinstance(value, str) and value.strip()}
        return self._set_profile(patch)

    def replace_profile(self, values: dict) -> bool:
        return self._set_profile(DEFAULT_PROFILE | values)

    def _set_profile(self, patch: dict) -> bool:
        self.ensure()
        with self.change("profile", "update profile"):
            conn = self._connect()
            current = self._profile_values(conn)
            desired = current | patch
            if current == desired:
                return False
            conn.execute(
                "UPDATE profiles SET life_context = ?, communication_style = ?, autonomy = ?, "
                "generated_at = datetime('now') WHERE owner_id = ?",
                (*[desired[key] for key in PROFILE_SECTIONS], self.owner_id),
            )
            self._profile_revision(conn, self._event_id, current, desired)
            return True

    @staticmethod
    def _profile_revision(conn, event_id, before, after) -> None:
        conn.execute(
            "INSERT INTO profile_revisions (event_id, before_state, after_state) VALUES (?, ?, ?) "
            "ON CONFLICT(event_id) DO UPDATE SET after_state = excluded.after_state",
            (event_id, json.dumps(before), json.dumps(after)),
        )

    def index_text(self) -> str:
        self.ensure()
        return strip_frontmatter(render_index_text(self.all_notes()))

    def refresh_index(self) -> None:
        # The index is generated on read; nothing to persist.
        return None

    # ----------------------------------------------------------------- history
    @contextmanager
    def change(self, kind: str, message: str, *, expected_head=None, preview=False):
        """Group a batch under one event and publish it with the transaction."""
        self.ensure()
        if self._event_id is not None:
            yield self._event_id
            return
        with self._write() as conn:
            if expected_head is not None and self.head() != expected_head:
                raise RuntimeError("Memory changed while preparing this update. Try again.")
            event_id = self._insert_event(conn, kind, message)
            self._event_id = event_id
            try:
                yield event_id
                if preview:
                    conn.rollback()
                elif not self._event_changed(conn, event_id):
                    conn.execute("DELETE FROM events WHERE id = ?", (event_id,))
            finally:
                self._event_id = None

    def _insert_event(self, conn, kind, message) -> int:
        cursor = conn.execute(
            "INSERT INTO events (owner_id, kind, message) VALUES (?, ?, ?)",
            (self.owner_id, kind, message),
        )
        return cursor.lastrowid

    @staticmethod
    def _event_changed(conn, event_id: int) -> bool:
        return bool(conn.execute(
            "SELECT EXISTS(SELECT 1 FROM note_revisions WHERE event_id = ?) "
            "OR EXISTS(SELECT 1 FROM profile_revisions WHERE event_id = ?)",
            (event_id, event_id),
        ).fetchone()[0])

    def _baseline(self, conn) -> None:
        event_id = self._insert_event(conn, "migration", "capture existing SQLite memory")
        rows = conn.execute(
            "SELECT * FROM memory_notes WHERE owner_id = ? AND deleted_at IS NULL "
            "AND type != 'session'", (self.owner_id,),
        ).fetchall()
        for row in rows:
            self._revision(conn, row["pk"], "snapshot", "migration", event_id, self._row_to_note(row))
        self._profile_revision(conn, event_id, DEFAULT_PROFILE, self._profile_values(conn))

    def head(self) -> int:
        self.ensure()
        return self._connect().execute(
            "SELECT COALESCE(MAX(id), 0) FROM events WHERE owner_id = ?", (self.owner_id,),
        ).fetchone()[0]

    def record(self, kind: str, message: str) -> None:
        self.ensure()
        with self._write() as conn:
            self._insert_event(conn, kind, message)

    def recent_events(self, limit: int = 5) -> list[str]:
        return self.history(limit=limit)

    def history(self, note_id: str | None = None, *, limit: int = 20) -> list[str]:
        self.ensure()
        rows = self._connect().execute(
            """
            SELECT e.id, e.created_at, e.kind, e.message
            FROM events e
            WHERE e.owner_id = ?
              AND (
                EXISTS (
                    SELECT 1 FROM note_revisions r JOIN memory_notes n ON n.pk = r.note_pk
                    WHERE r.event_id = e.id AND (? IS NULL OR n.note_id = ?)
                )
                OR (? IS NULL AND EXISTS (SELECT 1 FROM profile_revisions WHERE event_id = e.id))
              )
            ORDER BY e.id DESC LIMIT ?
            """,
            (self.owner_id, note_id, note_id, note_id, limit),
        )
        return [f'{row["id"]:>5}  {row["created_at"]}  {row["kind"]}  {row["message"]}'
                for row in rows]

    def _require_commit(self, conn, commit: int) -> None:
        if not conn.execute(
            "SELECT 1 FROM events WHERE owner_id = ? AND id = ?", (self.owner_id, commit),
        ).fetchone() or not self._event_changed(conn, commit):
            raise ValueError(f"Unknown memory commit {commit}.")

    @staticmethod
    def _diff(name: str, before: str, after: str) -> str:
        return "\n".join(unified_diff(
            before.splitlines(), after.splitlines(),
            fromfile=f"a/{name}", tofile=f"b/{name}", lineterm="",
        ))

    def diff(self, commit: int) -> str:
        self.ensure()
        conn = self._connect()
        self._require_commit(conn, commit)
        rows = conn.execute(
            """
            SELECT n.note_id,
                   (SELECT snapshot FROM note_revisions
                    WHERE note_pk = n.pk AND event_id < ? ORDER BY version DESC LIMIT 1) AS before,
                   (SELECT snapshot FROM note_revisions
                    WHERE note_pk = n.pk AND event_id = ? ORDER BY version DESC LIMIT 1) AS after
            FROM memory_notes n
            WHERE n.owner_id = ? AND EXISTS (
                SELECT 1 FROM note_revisions WHERE note_pk = n.pk AND event_id = ?
            )
            ORDER BY n.note_id
            """,
            (commit, commit, self.owner_id, commit),
        )
        changes = [self._diff(f'{row["note_id"]}.md', row["before"] or "", row["after"] or "")
                   for row in rows]
        profile = conn.execute(
            "SELECT before_state, after_state FROM profile_revisions WHERE event_id = ?", (commit,),
        ).fetchone()
        if profile:
            changes.append(self._diff(
                "profile.md", self._render_profile(json.loads(profile["before_state"])),
                self._render_profile(json.loads(profile["after_state"])),
            ))
        return "\n\n".join(filter(None, changes))

    def restore(self, commit: int) -> int | None:
        """Restore notes and profile as of a commit, leaving saved chats intact."""
        self.ensure()
        with self.change("restore", f"restore memory to commit {commit}") as event_id:
            conn = self._connect()
            self._require_commit(conn, commit)
            rows = conn.execute(
                """
                SELECT n.pk, n.deleted_at,
                       (SELECT state FROM note_revisions WHERE note_pk = n.pk AND event_id <= ?
                        ORDER BY version DESC LIMIT 1) AS target
                FROM memory_notes n
                WHERE n.owner_id = ? AND n.type != 'session'
                """,
                (commit, self.owner_id),
            ).fetchall()
            for row in rows:
                if row["target"] is not None:
                    self.save_note(Note(**json.loads(row["target"])), op="restore", actor="user")
                elif row["deleted_at"] is None:
                    self._remove_note(conn, row["pk"], "restore", "user")
            profile = conn.execute(
                "SELECT after_state FROM profile_revisions JOIN events ON events.id = event_id "
                "WHERE owner_id = ? AND event_id <= ? ORDER BY event_id DESC LIMIT 1",
                (self.owner_id, commit),
            ).fetchone()
            self.replace_profile(json.loads(profile[0]) if profile else DEFAULT_PROFILE)
            return event_id if self._event_changed(conn, event_id) else None

    def stats(self) -> dict:
        notes = self.all_notes()
        by_type: dict[str, int] = {}
        for note in notes:
            by_type[note.type] = by_type.get(note.type, 0) + 1
        return {
            "root": str(self.path),
            "notes": len(notes),
            "by_type": by_type,
            "label": self.label,
        }


__all__ = ["SCHEMA_VERSION", "SqliteStore"]
