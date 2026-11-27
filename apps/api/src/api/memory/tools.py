"""Read-only memory tools exposed to the answering model.

There is deliberately no write tool in this module: the chat loop cannot mutate
memory even if the model asks it to.
"""

from __future__ import annotations

import json

from .base import default_store
from .search import search_text

MAX_READ_CHARS = 4000
MAX_LIST = 60

TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "memory_search",
            "description": (
                "Search long-term memory for notes about the user. Use short, literal "
                "keywords (e.g. 'pasta', 'dentist', 'sister'). If nothing matches, "
                "retry with different words; aliases are literal."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Keyword query"},
                    "limit": {
                        "type": "integer",
                        "description": "Max results (default 5)",
                        "minimum": 1,
                        "maximum": 10,
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "memory_read",
            "description": "Read one full memory note by its id.",
            "parameters": {
                "type": "object",
                "properties": {
                    "id": {"type": "string", "description": "Note id, e.g. 'dining'"}
                },
                "required": ["id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "memory_list",
            "description": (
                "List memory notes, optionally filtered by an id prefix or type "
                "(e.g. 'people', 'preference', 'workstream')."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "prefix": {"type": "string", "description": "Optional filter"}
                },
                "required": [],
            },
        },
    },
]

TOOL_NAMES = {schema["function"]["name"] for schema in TOOL_SCHEMAS}


def memory_search(query: str, limit: int = 5, store=None) -> str:
    store = store or default_store()
    return search_text(
        query,
        limit=max(1, min(int(limit), 10)),
        notes=store.all_notes(),
    )


def memory_read(note_id: str, store=None) -> str:
    store = store or default_store()
    note = store.get_note(note_id)
    if note is None:
        return f"No note with id '{note_id}'."
    text = store.render_note(note)
    if len(text) > MAX_READ_CHARS:
        text = text[:MAX_READ_CHARS] + "\n… (truncated)"
    return text


def memory_list(prefix: str = "", store=None) -> str:
    store = store or default_store()
    wanted = (prefix or "").lower().strip()
    notes = store.all_notes()

    if wanted:
        filtered = [
            note
            for note in notes
            if wanted in note.id.lower() or wanted in note.type.lower()
        ]
    else:
        filtered = notes

    if not filtered:
        return f"No notes matching '{prefix}'."

    filtered.sort(key=lambda note: note.updated, reverse=True)
    lines = [
        f"{note.id} [{note.type}] {note.summary(80)}" for note in filtered[:MAX_LIST]
    ]
    if len(filtered) > MAX_LIST:
        lines.append(f"… {len(filtered) - MAX_LIST} more")
    return "\n".join(lines)


def dispatch(name: str, arguments: str | dict, store=None) -> str:
    if isinstance(arguments, str):
        try:
            args = json.loads(arguments) if arguments.strip() else {}
        except json.JSONDecodeError:
            return f"Error: could not parse arguments for {name}: {arguments[:200]}"
    else:
        args = arguments or {}

    try:
        if name == "memory_search":
            return memory_search(
                str(args.get("query", "")), int(args.get("limit", 5) or 5), store=store
            )
        if name == "memory_read":
            return memory_read(str(args.get("id", "")), store=store)
        if name == "memory_list":
            return memory_list(str(args.get("prefix", "")), store=store)
    except Exception as exc:  # noqa: BLE001 - surface the error to the model
        return f"Error running {name}: {exc}"

    return f"Error: unknown tool '{name}'."
