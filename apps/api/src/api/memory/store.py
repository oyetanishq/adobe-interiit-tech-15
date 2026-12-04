"""The memory note model and the text helpers the Postgres store uses (ids, frontmatter, index)."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from api import clock

TYPE_DIRS = {
    "person": "entities/people",
    "organization": "entities/orgs",
    "fact": "knowledge/facts",
    "preference": "knowledge/preferences",
    "decision": "knowledge/decisions",
    "session": "comms/sessions",
    "daily": "timeline/daily",
    "weekly": "timeline/weekly",
    "workstream": "workstreams/active",
}

LINK_RE = re.compile(r"\[\[([^\]|]+)(?:\|[^\]]*)?\]\]")
FRONTMATTER_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*\n?(.*)\Z", re.DOTALL)


class MemoryError_(RuntimeError):
    """Memory store failure."""


@dataclass
class Note:
    id: str
    type: str = "fact"
    aliases: list[str] = field(default_factory=list)
    facts: list[str] = field(default_factory=list)
    created: str = field(default_factory=lambda: clock.real_today().isoformat())
    updated: str = field(default_factory=lambda: clock.real_today().isoformat())
    path: Path | None = None
    extra: dict[str, str] = field(default_factory=dict)

    @property
    def links(self) -> list[str]:
        found: list[str] = []
        for fact in self.facts:
            for link in LINK_RE.findall(fact):
                link = link.strip()
                if link and link not in found:
                    found.append(link)
        return found

    def summary(self, limit: int = 120) -> str:
        text = self.facts[0] if self.facts else ""
        text = re.sub(r"\s+", " ", LINK_RE.sub("", text)).strip()
        return text[:limit]

    def to_markdown(self) -> str:
        aliases = ", ".join(json.dumps(a, ensure_ascii=False) for a in self.aliases)
        lines = [
            "---",
            f"id: {self.id}",
            f"type: {self.type}",
            f"aliases: [{aliases}]",
            f"created: {self.created}",
            f"updated: {self.updated}",
        ]
        for key in sorted(self.extra):
            value = str(self.extra[key]).replace("\n", " ")
            lines.append(f"{key}: {value}")
        lines.append("---")
        body = "\n".join(f"- {fact}" for fact in self.facts)
        return "\n".join(lines) + "\n" + body + "\n"


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug or "note"


def _split_frontmatter(text: str) -> tuple[dict, str]:
    match = FRONTMATTER_RE.match(text)
    if not match:
        return {}, text
    raw, body = match.groups()
    try:
        data = yaml.safe_load(raw) or {}
    except yaml.YAMLError:
        data = {}
    return (data if isinstance(data, dict) else {}), body


def canonical_transcript(text: str) -> str:
    return "\n".join(line for line in text.splitlines() if line.strip())


def content_hash(text: str) -> str:
    return hashlib.sha256(canonical_transcript(text).encode("utf-8")).hexdigest()[:16]


def strip_frontmatter(text: str) -> str:
    """Return the body of a markdown note, without the YAML frontmatter."""
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) == 3:
            return parts[2].strip()
    return text.strip()


def render_index_text(notes: list[Note]) -> str:
    """Render the index for a set of notes. Pure: no file access."""
    today = clock.real_today().isoformat()

    lines = [
        "---",
        "id: index",
        "type: index",
        'aliases: ["index", "map", "contents", "what do you know"]',
        f"created: {today}",
        f"updated: {today}",
        "---",
        "",
        f"# Memory index — {len(notes)} notes",
        "",
    ]

    grouped: dict[str, list[Note]] = {}
    for note in notes:
        if note.type == "session":
            continue
        grouped.setdefault(note.type, []).append(note)

    for note_type in sorted(grouped):
        items = sorted(grouped[note_type], key=lambda n: n.updated, reverse=True)
        lines.append(f"## {note_type} ({len(items)})")
        for note in items[:10]:
            lines.append(f"- `{note.id}` — {note.summary() or note.type}")
        if len(items) > 10:
            lines.append(f"- … {len(items) - 10} more")
        lines.append("")

    sessions = [n for n in notes if n.type == "session"]
    if sessions:
        lines.append(f"## sessions ({len(sessions)})")
        for note in sorted(sessions, key=lambda n: n.updated, reverse=True)[:5]:
            lines.append(f"- `{note.id}`")
        lines.append("")

    return "\n".join(lines)


