"""The memory store in Postgres: the `memory` schema (migration 0011), scoped to one student.

Facts, aliases and links are rows; `notes.body` is a rendered markdown cache written in the same
transaction as the revisions and the memory commit (`events`). The store borrows the caller's
connection (autocommit, dict rows) and opens its own transactions on it.
"""

from __future__ import annotations

import json
import re
import uuid
from contextlib import contextmanager
from dataclasses import replace
from difflib import unified_diff

import psycopg
from psycopg.rows import DictRow

from api import clock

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

STATED_ON_RE = re.compile(r"stated on (\d{4}-\d{2}-\d{2})")

Conn = psycopg.Connection[DictRow]


class PgStore:
    label = "postgres"

    def __init__(self, conn: Conn, user_id: int) -> None:
        self.conn = conn
        self.user_id = int(user_id)
        self._ready = False
        self._event_id: int | None = None

    # --------------------------------------------------------------- lifecycle
    def _q(self, sql: str, params: tuple = ()):
        return self.conn.execute(sql, params)

    @contextmanager
    def _write(self):
        # A transaction, or a savepoint inside one already open; one writer per student at a time
        with self.conn.transaction() as tx:
            self._q("SELECT pg_advisory_xact_lock(hashtext('memory'), %s::int)", (self.user_id,))
            yield tx

    def ensure(self) -> None:
        if self._ready:
            return
        self._q(
            "INSERT INTO memory.profiles (user_id, life_context, communication_style, autonomy) "
            "VALUES (%s, %s, %s, %s) ON CONFLICT (user_id) DO NOTHING",
            (self.user_id, *DEFAULT_PROFILE.values()),
        )
        self._ready = True

    def close(self) -> None:
        """The connection belongs to the caller."""

    # ------------------------------------------------------------------- notes
    def all_notes(self) -> list[Note]:
        self.ensure()
        rows = self._q(
            "SELECT * FROM memory.notes WHERE user_id = %s AND deleted_at IS NULL AND type <> 'session' ORDER BY note_id",
            (self.user_id,),
        ).fetchall()
        return [self._row_to_note(row) for row in rows]

    def _row_to_note(self, row) -> Note:
        facts = [
            r["content"]
            for r in self._q(
                "SELECT content FROM memory.note_facts WHERE note_pk = %s AND deleted_at IS NULL ORDER BY position, id",
                (row["pk"],),
            )
        ]
        aliases = [
            r["alias"] for r in self._q("SELECT alias FROM memory.note_aliases WHERE note_pk = %s ORDER BY position, alias", (row["pk"],))
        ]
        data, _ = _split_frontmatter(row["body"])
        extra = {key: str(value) for key, value in data.items() if key not in {"id", "type", "aliases", "created", "updated", "archived"}}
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
        row = self._q(
            "SELECT pk FROM memory.notes WHERE user_id = %s AND note_id = %s AND deleted_at IS NULL AND type <> 'session'",
            (self.user_id, wanted),
        ).fetchone()
        if row is not None:
            return self._note_by_pk(row["pk"])
        matches = self._q(
            "SELECT DISTINCT n.pk FROM memory.notes n JOIN memory.note_aliases a ON a.note_pk = n.pk "
            "WHERE n.user_id = %s AND n.deleted_at IS NULL AND n.type <> 'session' AND lower(a.alias) = lower(%s)",
            (self.user_id, wanted),
        ).fetchall()
        if len(matches) == 1:
            return self._note_by_pk(matches[0]["pk"])
        return None

    def _note_by_pk(self, pk: int) -> Note | None:
        row = self._q(
            "SELECT * FROM memory.notes WHERE pk = %s AND user_id = %s AND deleted_at IS NULL AND type <> 'session'",
            (pk, self.user_id),
        ).fetchone()
        return self._row_to_note(row) if row is not None else None

    def unique_id(self, base: str) -> str:
        self.ensure()
        existing = {r["note_id"] for r in self._q("SELECT note_id FROM memory.notes WHERE user_id = %s", (self.user_id,))}
        candidate = slugify(base)
        if candidate not in existing:
            return candidate
        for number in range(2, 100):
            if f"{candidate}-{number}" not in existing:
                return f"{candidate}-{number}"
        return f"{candidate}-{uuid.uuid4().hex[:6]}"

    def save_note(self, note: Note, *, op: str, actor: str, session_id: str | None = None) -> None:
        self.ensure()
        today = clock.real_today().isoformat()
        with self.change(actor, f"{op} {note.id}"):
            row = self._q(
                "SELECT pk, created_at, body, deleted_at FROM memory.notes WHERE user_id = %s AND note_id = %s",
                (self.user_id, note.id),
            ).fetchone()
            note = replace(note, path=None, extra=dict(note.extra))
            note.created = str(row["created_at"])[:10] if row else note.created or today
            note.updated = note.updated or today
            archived = note.extra.get("archived", "").lower() == "true"
            archived_at = note.updated if archived else None
            body = note.to_markdown()
            if row is None:
                pk = self._q(
                    "INSERT INTO memory.notes (user_id, note_id, type, body, created_at, updated_at, archived_at) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING pk",
                    (self.user_id, note.id, note.type, body, note.created, note.updated, archived_at),
                ).fetchone()["pk"]
            else:
                pk = row["pk"]
                if row["deleted_at"] is None and row["body"] == body:
                    return
                self._q(
                    "UPDATE memory.notes SET type = %s, body = %s, updated_at = %s, archived_at = %s, deleted_at = NULL WHERE pk = %s",
                    (note.type, body, note.updated, archived_at, pk),
                )
            self._sync_facts(pk, note.facts, session_id)
            self._sync_aliases(pk, note.aliases)
            self._sync_links(pk, note.links)
            # Record the state actually stored after normalising facts and aliases
            saved = self._note_by_pk(pk)
            self._revision(pk, op, actor, self._event_id, saved, session_id)

    @staticmethod
    def _note_state(note: Note) -> str:
        return json.dumps(
            {
                "id": note.id,
                "type": note.type,
                "aliases": note.aliases,
                "facts": note.facts,
                "created": note.created,
                "updated": note.updated,
                "extra": note.extra,
            },
            ensure_ascii=False,
            sort_keys=True,
        )

    def _revision(self, pk, op, actor, event_id, note, session_id=None) -> None:
        self._q(
            "INSERT INTO memory.note_revisions (note_pk, version, op, snapshot, actor, session_id, event_id, state) "
            "SELECT %s, COALESCE(MAX(version), 0) + 1, %s, %s, %s, %s, %s, %s FROM memory.note_revisions WHERE note_pk = %s",
            (pk, op, note.to_markdown() if note else "", actor, session_id, event_id, self._note_state(note) if note else None, pk),
        )

    def _sync_facts(self, pk: int, facts: list[str], session_id: str | None) -> None:
        desired = list(dict.fromkeys(fact for fact in facts if fact.strip()))
        existing = {r["content"]: r["id"] for r in self._q("SELECT id, content FROM memory.note_facts WHERE note_pk = %s AND deleted_at IS NULL", (pk,))}
        for content, fact_id in existing.items():
            if content not in desired:
                self._q("UPDATE memory.note_facts SET deleted_at = now() WHERE id = %s", (fact_id,))
        for position, content in enumerate(desired):
            stated = STATED_ON_RE.search(content)
            stated_on = stated.group(1) if stated else None
            if content in existing:
                self._q("UPDATE memory.note_facts SET position = %s, stated_on = %s WHERE id = %s", (position, stated_on, existing[content]))
            else:
                self._q(
                    "INSERT INTO memory.note_facts (note_pk, content, position, stated_on, source_session) VALUES (%s, %s, %s, %s, %s)",
                    (pk, content, position, stated_on, session_id),
                )

    def _sync_aliases(self, pk: int, aliases: list[str]) -> None:
        desired = list(dict.fromkeys(alias for alias in aliases if alias.strip()))
        existing = {r["alias"] for r in self._q("SELECT alias FROM memory.note_aliases WHERE note_pk = %s", (pk,))}
        for alias in existing - set(desired):
            self._q("DELETE FROM memory.note_aliases WHERE note_pk = %s AND alias = %s", (pk, alias))
        for position, alias in enumerate(desired):
            self._q(
                "INSERT INTO memory.note_aliases (note_pk, alias, position) VALUES (%s, %s, %s) "
                "ON CONFLICT (note_pk, alias) DO UPDATE SET position = excluded.position",
                (pk, alias, position),
            )

    def _sync_links(self, pk: int, links: list[str]) -> None:
        desired = list(dict.fromkeys(link.strip() for link in links if link.strip()))
        existing = {r["to_note_id"] for r in self._q("SELECT to_note_id FROM memory.note_links WHERE from_note_pk = %s", (pk,))}
        for link in existing - set(desired):
            self._q("DELETE FROM memory.note_links WHERE from_note_pk = %s AND to_note_id = %s", (pk, link))
        for link in desired:
            self._q("INSERT INTO memory.note_links (from_note_pk, to_note_id) VALUES (%s, %s) ON CONFLICT DO NOTHING", (pk, link))

    def delete_note(self, note_id: str, *, actor: str, session_id: str | None = None) -> None:
        self.ensure()
        with self.change(actor, f"remove {note_id}"):
            row = self._q(
                "SELECT pk, type FROM memory.notes WHERE user_id = %s AND note_id = %s AND deleted_at IS NULL AND type <> 'session'",
                (self.user_id, note_id),
            ).fetchone()
            if row is None:
                raise KeyError(f"no note with id {note_id!r}")
            if row["type"] == "workstream" and actor != "forget":
                note = self._note_by_pk(row["pk"])
                note.extra["archived"] = "true"
                note.updated = clock.real_today().isoformat()
                self.save_note(note, op="archive", actor=actor, session_id=session_id)
            else:
                self._remove_note(row["pk"], "delete", actor, session_id)

    def _remove_note(self, pk, op, actor, session_id=None) -> None:
        self._q("UPDATE memory.notes SET deleted_at = now() WHERE pk = %s", (pk,))
        self._revision(pk, op, actor, self._event_id, None, session_id)

    def render_note(self, note: Note) -> str:
        return note.to_markdown()

    # ---------------------------------------------------------------- sessions
    def save_session(self, transcript: str, session_id: str) -> Note:
        self.ensure()
        note_id = session_id if session_id.startswith("session-") else f"session-{session_id}"
        with self._write():
            self._q(
                "INSERT INTO memory.transcripts (user_id, id, transcript) VALUES (%s, %s, %s) "
                "ON CONFLICT (user_id, id) DO UPDATE SET transcript = excluded.transcript "
                "WHERE memory.transcripts.transcript <> excluded.transcript",
                (self.user_id, note_id, transcript),
            )
            row = self.get_session(note_id)
            if row is None:
                raise KeyError(note_id)
            return row.note

    def get_session(self, session_id: str) -> SessionRef | None:
        self.ensure()
        row = self._q("SELECT * FROM memory.transcripts WHERE user_id = %s AND id = %s", (self.user_id, session_id)).fetchone()
        return self._session_ref(row) if row else None

    @staticmethod
    def _session_ref(row) -> SessionRef:
        day = str(row["started_at"])[:10]
        marker = row["consolidated_hash"]
        note = Note(
            id=row["id"],
            type="session",
            created=day,
            updated=day,
            facts=[line for line in row["transcript"].splitlines() if line.strip()],
            extra={"consolidated_hash": marker} if marker else {},
        )
        return SessionRef(note.id, row["transcript"], marker, note)

    def mark_consolidated(self, session_id: str, transcript: str) -> None:
        self.ensure()
        with self._write():
            self.check_session(session_id, transcript)
            self._q(
                "UPDATE memory.transcripts SET consolidated_hash = %s, consolidated_chars = %s, consolidated_at = now() "
                "WHERE user_id = %s AND id = %s",
                (content_hash(transcript), len(canonical_transcript(transcript)), self.user_id, session_id),
            )

    def unconsolidated_text(self, session_id: str, transcript: str) -> str:
        self.ensure()
        row = self._q(
            "SELECT consolidated_hash, consolidated_chars FROM memory.transcripts WHERE user_id = %s AND id = %s",
            (self.user_id, session_id),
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
            raise RuntimeError("The saved transcript changed while consolidating.")
        return session.consolidated_hash != expected

    def pending_sessions(self) -> list[SessionRef]:
        self.ensure()
        rows = self._q("SELECT * FROM memory.transcripts WHERE user_id = %s ORDER BY started_at, id", (self.user_id,))
        return [
            self._session_ref(row)
            for row in rows
            if row["transcript"].strip() and row["consolidated_hash"] != content_hash(row["transcript"])
        ]

    def recent_sessions(self, limit: int = 20) -> list[str]:
        self.ensure()
        rows = self._q(
            "SELECT id, started_at, transcript, consolidated_hash FROM memory.transcripts WHERE user_id = %s "
            "ORDER BY started_at DESC, id DESC LIMIT %s",
            (self.user_id, limit),
        )
        return [
            f"{row['id']}  {str(row['started_at'])[:10]}  "
            + ("consolidated" if row["consolidated_hash"] == content_hash(row["transcript"]) else "pending")
            for row in rows
        ]

    def append_daily(self, summary: str) -> Note:
        today = clock.real_today().isoformat()
        with self.change("session", f"update daily note for {today}"):
            note = self.get_note(f"daily-{today}") or Note(id=f"daily-{today}", type="daily", aliases=["today", "daily", today])
            note.facts.append(f"{clock.now().strftime('%H:%M')} — {summary}")
            self.save_note(note, op="update", actor="session")
            return note

    # ----------------------------------------------------------------- profile
    @staticmethod
    def _render_profile(values: dict) -> str:
        return "\n\n".join(f"## {title}\n{values[key]}" for key, title in PROFILE_SECTIONS.items() if values[key])

    def _profile_values(self) -> dict:
        row = self._q("SELECT life_context, communication_style, autonomy FROM memory.profiles WHERE user_id = %s", (self.user_id,)).fetchone()
        return dict(row) if row else DEFAULT_PROFILE.copy()

    def profile_text(self) -> str:
        self.ensure()
        return self._render_profile(self._profile_values())

    def update_profile(self, *, life_context: str | None = None, communication_style: str | None = None, autonomy: str | None = None) -> bool:
        values = (life_context, communication_style, autonomy)
        patch = {key: value.strip() for key, value in zip(PROFILE_SECTIONS, values) if isinstance(value, str) and value.strip()}
        return self._set_profile(patch)

    def replace_profile(self, values: dict) -> bool:
        return self._set_profile(DEFAULT_PROFILE | values)

    def _set_profile(self, patch: dict) -> bool:
        self.ensure()
        with self.change("profile", "update profile"):
            current = self._profile_values()
            desired = current | patch
            if current == desired:
                return False
            self._q(
                "UPDATE memory.profiles SET life_context = %s, communication_style = %s, autonomy = %s, generated_at = now() WHERE user_id = %s",
                (*[desired[key] for key in PROFILE_SECTIONS], self.user_id),
            )
            self._profile_revision(self._event_id, current, desired)
            return True

    def _profile_revision(self, event_id, before, after) -> None:
        self._q(
            "INSERT INTO memory.profile_revisions (event_id, before_state, after_state) VALUES (%s, %s, %s) "
            "ON CONFLICT (event_id) DO UPDATE SET after_state = excluded.after_state",
            (event_id, json.dumps(before), json.dumps(after)),
        )

    def index_text(self) -> str:
        self.ensure()
        return strip_frontmatter(render_index_text(self.all_notes()))

    def refresh_index(self) -> None:
        """The index is generated on read; nothing to persist."""

    # ----------------------------------------------------------------- history
    @contextmanager
    def change(self, kind: str, message: str, *, expected_head=None, preview=False):
        """Group a batch under one memory commit (an `events` row), published with the transaction.

        `preview=True` runs the batch and rolls all of it back.
        """
        self.ensure()
        if self._event_id is not None:
            yield self._event_id
            return
        with self._write() as tx:
            if expected_head is not None and self.head() != expected_head:
                raise RuntimeError("Memory changed while preparing this update. Try again.")
            event_id = self._insert_event(kind, message)
            self._event_id = event_id
            try:
                yield event_id
                if preview:
                    raise psycopg.Rollback(tx)
                if not self._event_changed(event_id):
                    self._q("DELETE FROM memory.events WHERE id = %s", (event_id,))
            finally:
                self._event_id = None

    def _insert_event(self, kind, message) -> int:
        return self._q(
            "INSERT INTO memory.events (user_id, kind, message) VALUES (%s, %s, %s) RETURNING id", (self.user_id, kind, message)
        ).fetchone()["id"]

    def _event_changed(self, event_id: int) -> bool:
        return self._q(
            "SELECT EXISTS (SELECT 1 FROM memory.note_revisions WHERE event_id = %s) "
            "OR EXISTS (SELECT 1 FROM memory.profile_revisions WHERE event_id = %s) AS changed",
            (event_id, event_id),
        ).fetchone()["changed"]

    def head(self) -> int:
        self.ensure()
        return self._q("SELECT COALESCE(MAX(id), 0) AS head FROM memory.events WHERE user_id = %s", (self.user_id,)).fetchone()["head"]

    def record(self, kind: str, message: str) -> None:
        self.ensure()
        with self._write():
            self._insert_event(kind, message)

    def recent_events(self, limit: int = 5) -> list[str]:
        return self.history(limit=limit)

    def history(self, note_id: str | None = None, *, limit: int = 20) -> list[str]:
        self.ensure()
        rows = self._q(
            """
            SELECT e.id, e.created_at, e.kind, e.message FROM memory.events e
            WHERE e.user_id = %(user)s AND (
                EXISTS (SELECT 1 FROM memory.note_revisions r JOIN memory.notes n ON n.pk = r.note_pk
                        WHERE r.event_id = e.id AND (%(note)s::text IS NULL OR n.note_id = %(note)s::text))
                OR (%(note)s::text IS NULL AND EXISTS (SELECT 1 FROM memory.profile_revisions WHERE event_id = e.id))
            )
            ORDER BY e.id DESC LIMIT %(limit)s
            """,
            {"user": self.user_id, "note": note_id, "limit": limit},
        )
        return [f"{row['id']:>5}  {row['created_at']:%Y-%m-%d %H:%M:%S}  {row['kind']}  {row['message']}" for row in rows]

    def _require_commit(self, commit: int) -> None:
        found = self._q("SELECT 1 FROM memory.events WHERE user_id = %s AND id = %s", (self.user_id, commit)).fetchone()
        if not found or not self._event_changed(commit):
            raise ValueError(f"Unknown memory commit {commit}.")

    @staticmethod
    def _diff(name: str, before: str, after: str) -> str:
        return "\n".join(unified_diff(before.splitlines(), after.splitlines(), fromfile=f"a/{name}", tofile=f"b/{name}", lineterm=""))

    def diff(self, commit: int) -> str:
        self.ensure()
        self._require_commit(commit)
        rows = self._q(
            """
            SELECT n.note_id,
                   (SELECT snapshot FROM memory.note_revisions WHERE note_pk = n.pk AND event_id < %(c)s
                    ORDER BY version DESC LIMIT 1) AS before,
                   (SELECT snapshot FROM memory.note_revisions WHERE note_pk = n.pk AND event_id = %(c)s
                    ORDER BY version DESC LIMIT 1) AS after
            FROM memory.notes n
            WHERE n.user_id = %(user)s AND EXISTS (SELECT 1 FROM memory.note_revisions WHERE note_pk = n.pk AND event_id = %(c)s)
            ORDER BY n.note_id
            """,
            {"c": commit, "user": self.user_id},
        )
        changes = [self._diff(f"{row['note_id']}.md", row["before"] or "", row["after"] or "") for row in rows]
        profile = self._q("SELECT before_state, after_state FROM memory.profile_revisions WHERE event_id = %s", (commit,)).fetchone()
        if profile:
            changes.append(
                self._diff(
                    "profile.md",
                    self._render_profile(json.loads(profile["before_state"])),
                    self._render_profile(json.loads(profile["after_state"])),
                )
            )
        return "\n\n".join(filter(None, changes))

    def restore(self, commit: int) -> int | None:
        """Restore notes and profile as of a commit, leaving saved transcripts intact."""
        self.ensure()
        with self.change("restore", f"restore memory to commit {commit}") as event_id:
            self._require_commit(commit)
            rows = self._q(
                """
                SELECT n.pk, n.deleted_at,
                       (SELECT state FROM memory.note_revisions WHERE note_pk = n.pk AND event_id <= %(c)s
                        ORDER BY version DESC LIMIT 1) AS target
                FROM memory.notes n WHERE n.user_id = %(user)s AND n.type <> 'session'
                """,
                {"c": commit, "user": self.user_id},
            ).fetchall()
            for row in rows:
                if row["target"] is not None:
                    self.save_note(Note(**json.loads(row["target"])), op="restore", actor="user")
                elif row["deleted_at"] is None:
                    self._remove_note(row["pk"], "restore", "user")
            profile = self._q(
                "SELECT after_state FROM memory.profile_revisions p JOIN memory.events e ON e.id = p.event_id "
                "WHERE e.user_id = %s AND p.event_id <= %s ORDER BY p.event_id DESC LIMIT 1",
                (self.user_id, commit),
            ).fetchone()
            self.replace_profile(json.loads(profile["after_state"]) if profile else DEFAULT_PROFILE)
            return event_id if self._event_changed(event_id) else None

    def stats(self) -> dict:
        notes = self.all_notes()
        by_type: dict[str, int] = {}
        for note in notes:
            by_type[note.type] = by_type.get(note.type, 0) + 1
        return {"user_id": self.user_id, "notes": len(notes), "by_type": by_type, "label": self.label}


__all__ = ["PgStore"]
