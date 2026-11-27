"""The write path: transcript -> LLM-proposed JSON ops -> validated store edits.

The chat agent never touches this module. Memory only changes here, in a separate
LLM call. The active store groups its changes into a memory commit.
"""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

from .config import Settings, load_settings
from .jsonx import extract_json_object, strip_reasoning
from .llm import chat_once
from .prompts import (
    CONSOLIDATION_PROMPT,
    build_consolidation_input,
)
from .base import create_store, default_store
from .profile import notes_digest, profile_patch, propose_profile, refresh_from_notes
from .search import tokenize
from .sqlite_store import SqliteStore
from .store import TYPE_DIRS, Note, slugify

MAX_OPS = 40
MAX_CANDIDATE_CHARS = 6000


def _extract_json(text: str) -> dict | None:
    """Tolerates <reasoning> blocks, code fences, and extra wrapping objects."""
    return extract_json_object(text)


def _as_list(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [str(item) for item in value if str(item).strip()]
    return [str(value)]


def _strip_bullet(fact: str) -> str:
    return re.sub(r"^\s*[-*]\s*", "", str(fact)).strip()


def _candidate_notes(transcript: str, store, limit: int = 10) -> list:
    text = transcript.lower()
    transcript_tokens = set(tokenize(transcript))
    scored = []
    for note in store.all_notes():
        if note.type in {"session", "daily", "weekly"}:
            continue
        hits = sum(1 for alias in note.aliases if alias.lower() in text)
        hits += sum(1 for token in transcript_tokens if token in note.id)
        if hits:
            scored.append((hits, note))
    scored.sort(key=lambda pair: (pair[0], pair[1].updated), reverse=True)
    return [note for _, note in scored[:limit]]


def _render_candidates(notes: list, store) -> str:
    blocks = []
    for note in notes:
        if note is None:
            continue
        text = store.render_note(note).strip()
        if text:
            blocks.append(text)
    joined = "\n\n".join(blocks)
    if len(joined) > MAX_CANDIDATE_CHARS:
        joined = joined[:MAX_CANDIDATE_CHARS] + "\n… (truncated)"
    return joined


def _add_links(note, links: list[str]) -> None:
    wanted = [link for link in links if link]
    if not wanted:
        return
    for position, fact in enumerate(note.facts):
        if fact.lower().startswith("related:"):
            existing = re.findall(r"\[\[([^\]]+)\]\]", fact)
            new = [link for link in wanted if link not in existing]
            if new:
                note.facts[position] = fact.rstrip() + "".join(
                    f", [[{link}]]" for link in new
                )
            return
    note.facts.append("Related: " + ", ".join(f"[[{link}]]" for link in wanted))


def apply_ops(
    ops: list,
    root: Path | None = None,
    store=None,
    *,
    actor: str = "consolidation",
    session_id: str | None = None,
) -> tuple[int, list[str]]:
    """Apply validated ops. Returns (applied_count, errors)."""
    store = store or default_store(root)
    store.ensure()
    applied = 0
    errors: list[str] = []
    today = date.today().isoformat()

    for op in ops[:MAX_OPS]:
        if not isinstance(op, dict):
            errors.append("op is not an object")
            continue
        kind = str(op.get("op", "")).lower()

        if kind == "create":
            note_type = str(op.get("type", "fact")).lower()
            if note_type not in TYPE_DIRS or note_type == "session":
                note_type = "fact"
            raw_id = str(op.get("id") or "").strip() or "note"
            facts = [_strip_bullet(f) for f in _as_list(op.get("facts")) if f.strip()]
            if not facts:
                errors.append(f"create {raw_id}: no facts")
                continue

            aliases = [a.lower().strip() for a in _as_list(op.get("aliases"))]
            aliases = [a for a in dict.fromkeys(aliases) if a]

            # A create for an id we already know is really an update; merging
            # avoids the duplicate notes a small model tends to produce.
            existing = store.get_note(slugify(raw_id))
            if existing is not None:
                changed = False
                for fact in facts:
                    if fact not in existing.facts:
                        existing.facts.append(fact)
                        changed = True
                for alias in aliases:
                    if alias not in existing.aliases:
                        existing.aliases.append(alias)
                        changed = True
                if changed:
                    existing.updated = today
                    store.save_note(
                        existing,
                        op="update",
                        actor=actor,
                        session_id=session_id,
                    )
                    applied += 1
                continue

            note_id = store.unique_id(raw_id)
            if note_id not in aliases:
                aliases.insert(0, note_id)
            note = Note(
                id=note_id,
                type=note_type,
                aliases=aliases,
                facts=facts,
                created=today,
                updated=today,
            )
            store.save_note(note, op="create", actor=actor, session_id=session_id)
            applied += 1
            continue

        if kind == "update":
            note = store.get_note(str(op.get("id", "")))
            if note is None:
                errors.append(f"update: no note '{op.get('id')}'")
                continue
            changed = False

            for fact in _as_list(op.get("add_facts")):
                fact = _strip_bullet(fact)
                if fact and fact not in note.facts:
                    note.facts.append(fact)
                    changed = True

            removals = [_strip_bullet(f) for f in _as_list(op.get("remove_facts"))]
            if removals:
                kept = []
                for fact in note.facts:
                    if any(removal and removal in fact for removal in removals):
                        changed = True
                        continue
                    kept.append(fact)
                note.facts = kept

            for alias in _as_list(op.get("add_aliases")):
                alias = alias.lower().strip()
                if alias and alias not in note.aliases:
                    note.aliases.append(alias)
                    changed = True

            links = [str(link).strip() for link in _as_list(op.get("add_links"))]
            if links:
                previous = note.facts.copy()
                _add_links(note, links)
                changed = changed or note.facts != previous

            if changed:
                note.updated = today
                store.save_note(note, op="update", actor=actor, session_id=session_id)
                applied += 1
            continue

        if kind == "delete":
            note = store.get_note(str(op.get("id", "")))
            if note is None:
                errors.append(f"delete: no note '{op.get('id')}'")
                continue
            store.delete_note(note.id, actor=actor, session_id=session_id)
            applied += 1
            continue

        errors.append(f"unknown op '{kind}'")

    return applied, errors


def consolidate(
    transcript: str,
    session_id: str,
    settings: Settings | None = None,
    root: Path | None = None,
    session_note: Note | None = None,
    store=None,
    session_ref=None,
) -> str:
    """Save the transcript, then let the model propose ops and record the result."""
    settings = settings or load_settings()
    store = store or (default_store(root) if root is not None else create_store(settings))
    store.ensure()
    today = date.today().isoformat()

    if session_ref is not None:
        source_id = session_ref.id
    elif session_note is not None:
        source_id = session_note.id
    else:
        source_id = store.save_session(transcript, session_id).id
    sqlite = isinstance(store, SqliteStore)
    head = store.head() if sqlite else None
    if sqlite:
        if not store.check_session(source_id, transcript):
            return f"Session {source_id} is already consolidated."
        new_text = store.unconsolidated_text(source_id, transcript)
    else:
        new_text = transcript

    candidates = _candidate_notes(new_text, store)
    notes_text = _render_candidates(candidates, store)

    messages = [
        {"role": "system", "content": CONSOLIDATION_PROMPT},
        {
            "role": "user",
            "content": build_consolidation_input(new_text, notes_text, today),
        },
    ]

    raw = chat_once(
        messages,
        settings,
        temperature=0.2,
        json_mode=True,
        max_tokens=settings.consolidate_max_tokens,
    )
    data = _extract_json(raw)

    if data is None:
        messages += [
            {"role": "assistant", "content": raw[:6000]},
            {
                "role": "user",
                "content": (
                    "Return only the JSON object. No reasoning, no prose, "
                    "no code fences, no extra wrapping braces."
                ),
            },
        ]
        raw = chat_once(
            messages,
            settings,
            temperature=0.1,
            json_mode=True,
            max_tokens=settings.consolidate_max_tokens,
        )
        data = _extract_json(raw)

    if data is None:
        if not sqlite:
            store.record("consolidate", f"session: {source_id} (consolidation skipped)")
        tail = strip_reasoning(raw)[-300:].replace("\n", " ").strip()
        return (
            "Consolidation skipped: the model did not return valid JSON.\n"
            f"Raw output tail: …{tail}\n"
            f"Transcript kept at {source_id} — it will be retried next start."
        )

    ops = data.get("ops") or []
    if isinstance(ops, dict):
        ops = [ops]
    if not isinstance(ops, list):
        ops = []

    patch = profile_patch(data.get("profile_patch"))
    commit = None
    if sqlite:
        if ops and not patch:
            with store.change("preview", "preview consolidation", expected_head=head, preview=True):
                changed, _ = apply_ops(ops, store=store, session_id=source_id)
                digest = notes_digest(store=store) if changed else ""
                current = store.profile_text()
            patch = propose_profile(settings, digest, current)
        with store.change("consolidate", f"learn from {source_id}", expected_head=head) as event_id:
            if not store.check_session(source_id, transcript):
                return f"Session {source_id} is already consolidated."
            applied, errors = apply_ops(ops, store=store, session_id=source_id)
            profile_changed = store.update_profile(**patch) if patch else False
            store.mark_consolidated(source_id, transcript)
        if store.head() == event_id:
            commit = str(event_id)
    else:
        applied, errors = apply_ops(ops, store=store, session_id=source_id)
        profile_changed = store.update_profile(**patch) if patch else False
        if applied and not profile_changed:
            profile_changed = refresh_from_notes(settings, store=store)
        store.mark_consolidated(source_id, transcript)
        store.refresh_index()
        store.record("consolidate", f"consolidate: {applied} op(s) from {source_id}")
        commit = next(iter(store.recent_events(1)), None)

    lines = [f"Applied {applied} op(s) from {source_id}."]
    if profile_changed:
        lines.append("Profile updated.")
    if errors:
        lines.append("Skipped: " + "; ".join(errors[:5]))
    if commit:
        lines.append(f"Commit: {commit}")
    return "\n".join(lines)


