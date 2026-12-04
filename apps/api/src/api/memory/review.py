"""The student's own view of buddy memory, for "What Kibo knows" (strategy B8, handoff F-081).

Read helpers list each live fact with the date it was first noted and where it came from; edit helpers change
one fact or one profile section as a dated revision with actor "student", or soft-delete a fact the way
`forget_this` removes a note. Nothing here changes how consolidation works.

- A fact's date is the "stated on YYYY-MM-DD" in its text when there is one (the consolidation prompt's
  convention), else the day of the first revision that holds it, else the note's last update.
- A student's correction is saved as "<text>; stated on <today>." and marked `source_session = 'student'`, so the
  page can say "You corrected this" and consolidation keeps the fact (it only drops facts it rewrites).
"""

from __future__ import annotations

import json
import re
from dataclasses import replace
from typing import Any

from api import clock

from .base import DEFAULT_PROFILE, PROFILE_SECTIONS
from .pg_store import PgStore

STUDENT = "student"
FACT_MAX = 400
SECTION_MAX = 1200
_SUFFIX = re.compile(r"[;,.]?\s*\(?stated on \d{4}-\d{2}-\d{2}\)?\.?\s*$", re.IGNORECASE)
HIDDEN_TYPES = {"session", "daily", "weekly"}  # transcripts and day logs, not facts about the student


def plain(text: str) -> str:
    """A fact without its trailing "stated on" date, which the page shows on its own."""
    return _SUFFIX.sub("", text).strip() or text.strip()


def _first_seen(store: PgStore, pk: int) -> dict[str, tuple[str, str | None]]:
    """For each fact text of a note: the day of the first revision that holds it, and that revision's actor."""
    seen: dict[str, tuple[str, str | None]] = {}
    for r in store._q("SELECT state, actor, created_at FROM memory.note_revisions WHERE note_pk = %s AND state IS NOT NULL ORDER BY version", (pk,)):
        for fact in json.loads(r["state"]).get("facts", []):
            seen.setdefault(fact, (str(r["created_at"])[:10], r["actor"]))
    return seen


def facts(store: PgStore) -> list[dict[str, Any]]:
    """Every live memory note with its live facts, newest note first."""
    store.ensure()
    notes = store._q(
        "SELECT pk, note_id, type, created_at, updated_at, archived_at FROM memory.notes "
        "WHERE user_id = %s AND deleted_at IS NULL AND NOT (type = ANY(%s)) ORDER BY updated_at DESC, note_id",
        (store.user_id, list(HIDDEN_TYPES)),
    ).fetchall()
    out = []
    for n in notes:
        rows = store._q(
            "SELECT id, content, stated_on, source_session FROM memory.note_facts WHERE note_pk = %s AND deleted_at IS NULL ORDER BY position, id",
            (n["pk"],),
        ).fetchall()
        if not rows:
            continue
        seen = _first_seen(store, n["pk"])
        items = []
        for r in rows:
            first_day, actor = seen.get(r["content"], (str(n["updated_at"])[:10], None))
            day = r["stated_on"].isoformat() if r["stated_on"] else first_day
            if r["source_session"] == STUDENT or actor == STUDENT:
                source = "student"
            elif actor == "chat":
                source = "asked"  # remember_this: the student asked the buddy to remember it
            else:
                source = "buddy"  # consolidation, from a conversation
            items.append({"id": r["id"], "text": plain(r["content"]), "date": day, "source": source})
        out.append({"note_id": n["note_id"], "type": n["type"], "archived": n["archived_at"] is not None, "facts": items})
    return out


def _fact_row(store: PgStore, fact_id: int):
    row = store._q(
        "SELECT f.id, f.content, n.note_id FROM memory.note_facts f JOIN memory.notes n ON n.pk = f.note_pk "
        "WHERE f.id = %s AND n.user_id = %s AND f.deleted_at IS NULL AND n.deleted_at IS NULL AND NOT (n.type = ANY(%s))",
        (fact_id, store.user_id, list(HIDDEN_TYPES)),
    ).fetchone()
    if row is None:
        raise KeyError(f"no memory fact {fact_id}")
    return row


def edit_fact(store: PgStore, fact_id: int, text: str) -> dict[str, Any]:
    """Replace one fact with the student's wording, as a dated revision of its note (actor "student")."""
    text = " ".join(str(text).split())[:FACT_MAX].rstrip(" .;")
    if not text:
        raise ValueError("Write the fact, or delete it instead")
    row = _fact_row(store, fact_id)
    note = store.get_note(row["note_id"])
    assert note is not None
    today = clock.real_today().isoformat()
    new = f"{text}; stated on {today}."
    if any(f == new for f in note.facts):
        return {"status": "unchanged"}
    facts = [new if f == row["content"] else f for f in note.facts]
    store.save_note(replace(note, facts=facts, updated=today), op="update", actor=STUDENT, session_id=STUDENT)
    fresh = store._q(
        "SELECT f.id FROM memory.note_facts f JOIN memory.notes n ON n.pk = f.note_pk WHERE n.user_id = %s AND n.note_id = %s AND f.content = %s AND f.deleted_at IS NULL",
        (store.user_id, row["note_id"], new),
    ).fetchone()
    return {"status": "saved", "id": fresh["id"] if fresh else None, "text": text, "date": today}


def delete_fact(store: PgStore, fact_id: int) -> dict[str, Any]:
    """Soft-delete one fact (a revision of its note). The last fact of a note removes the note, like forget_this."""
    row = _fact_row(store, fact_id)
    note = store.get_note(row["note_id"])
    assert note is not None
    left = [f for f in note.facts if f != row["content"]]
    if left:
        store.save_note(replace(note, facts=left, updated=clock.real_today().isoformat()), op="update", actor=STUDENT)
        return {"status": "deleted", "note_removed": False}
    with store.change(STUDENT, f"remove {note.id}"):
        pk = store._q("SELECT pk FROM memory.notes WHERE user_id = %s AND note_id = %s", (store.user_id, note.id)).fetchone()["pk"]
        store._remove_note(pk, "delete", STUDENT)  # removed, not archived, even for a workstream: the student asked
    return {"status": "deleted", "note_removed": True}


def profile(store: PgStore) -> list[dict[str, Any]]:
    """The three summary sections the buddy reads first, each with when and by whom it was last written."""
    store.ensure()
    values = store._profile_values()
    row = store._q("SELECT generated_at FROM memory.profiles WHERE user_id = %s", (store.user_id,)).fetchone()
    last = store._q(
        "SELECT e.kind, e.created_at, p.before_state, p.after_state FROM memory.profile_revisions p JOIN memory.events e ON e.id = p.event_id "
        "WHERE e.user_id = %s ORDER BY e.id DESC",
        (store.user_id,),
    ).fetchall()
    out = []
    for key, title in PROFILE_SECTIONS.items():
        value = values.get(key) or ""
        who, when = "default", None
        for r in last:  # the newest event that changed this section
            if json.loads(r["before_state"]).get(key) != json.loads(r["after_state"]).get(key):
                who, when = ("student" if r["kind"] == STUDENT else "buddy"), str(r["created_at"])[:10]
                break
        if who == "default" and value != DEFAULT_PROFILE[key] and row and row["generated_at"]:
            who, when = "buddy", str(row["generated_at"])[:10]
        out.append({"key": key, "label": title, "text": value, "is_default": value == DEFAULT_PROFILE[key], "source": who, "date": when})
    return out


def edit_profile(store: PgStore, key: str, text: str | None) -> bool:
    """Set one section in the student's words, or put back its default (text None). A dated profile revision."""
    if key not in PROFILE_SECTIONS:
        raise KeyError(key)
    value = DEFAULT_PROFILE[key] if text is None else " ".join(str(text).split())[:SECTION_MAX]
    if not value:
        raise ValueError("Write something, or reset it instead")
    store.ensure()
    with store.change(STUDENT, f"student edit {key}"):
        current = store._profile_values()
        desired = current | {key: value}
        if current == desired:
            return False
        store._q(
            "UPDATE memory.profiles SET life_context = %s, communication_style = %s, autonomy = %s, generated_at = now() WHERE user_id = %s",
            (*[desired[k] for k in PROFILE_SECTIONS], store.user_id),
        )
        store._profile_revision(store._event_id, current, desired)
        return True


__all__ = ["delete_fact", "edit_fact", "edit_profile", "facts", "plain", "profile"]
