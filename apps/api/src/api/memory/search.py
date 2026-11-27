"""Keyword retrieval over the store's notes.

No embeddings, no BM25 — literal token matching where
aliases carry most of the weight. A query like "Italian noodles I enjoy" is
expected to miss; the model is told to retry with different words.
"""

from __future__ import annotations

import re
from pathlib import Path

from .store import Note

STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "if", "then", "of", "to", "in", "on",
    "at", "for", "with", "about", "is", "are", "was", "were", "be", "been",
    "do", "does", "did", "have", "has", "had", "i", "me", "my", "mine", "we",
    "our", "you", "your", "it", "its", "this", "that", "these", "those", "what",
    "who", "whom", "when", "where", "why", "how", "can", "could", "should",
    "would", "will", "shall", "may", "might", "not", "no", "yes", "any", "some",
    "there", "here", "from", "by", "as", "so", "than", "too", "very", "just",
}

TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9'_-]*")


def tokenize(query: str) -> list[str]:
    tokens = []
    for token in TOKEN_RE.findall(query.lower()):
        if token in STOPWORDS or len(token) < 2:
            continue
        if token not in tokens:
            tokens.append(token)
    return tokens


def _score(note: Note, tokens: list[str]) -> float:
    aliases = [a.lower() for a in note.aliases]
    note_id = note.id.lower()
    body = " ".join(note.facts).lower()

    score = 0.0
    for token in tokens:
        if token in aliases:
            score += 10
            continue
        if any(len(token) >= 4 and alias.startswith(token) for alias in aliases):
            score += 6
            continue
        if any(len(alias) >= 4 and token.startswith(alias) for alias in aliases):
            score += 5
            continue
        if token in note_id:
            score += 8
            continue
        hits = body.count(token)
        if hits:
            score += min(hits, 5)

    if note.type == "session":
        score -= 3
    return score


def _snippet(note: Note, tokens: list[str], width: int = 160) -> str:
    matches = []
    for fact in note.facts:
        lowered = fact.lower()
        if any(token in lowered for token in tokens):
            matches.append(fact)
        if len(matches) == 2:
            break
    if not matches:
        matches = note.facts[:1]
    text = " / ".join(matches) if matches else note.summary()
    text = re.sub(r"\s+", " ", text).strip()
    return text[:width]


def search(
    query: str,
    limit: int = 5,
    root: Path | None = None,
    notes: list[Note] | None = None,
) -> list[dict]:
    tokens = tokenize(query)
    if notes is None:
        raise TypeError("pass notes=store.all_notes()")

    if not tokens:
        notes = sorted(notes, key=lambda n: n.updated, reverse=True)[:limit]
        return [
            {
                "id": note.id,
                "type": note.type,
                "updated": note.updated,
                "score": 0,
                "snippet": _snippet(note, []),
            }
            for note in notes
        ]

    scored = []
    for note in notes:
        score = _score(note, tokens)
        if score > 0:
            scored.append((score, note))

    scored.sort(key=lambda pair: (pair[0], pair[1].updated), reverse=True)

    results = []
    for score, note in scored[:limit]:
        results.append(
            {
                "id": note.id,
                "type": note.type,
                "updated": note.updated,
                "score": round(score, 1),
                "snippet": _snippet(note, tokens),
            }
        )
    return results


def render_results(results: list[dict], max_chars: int = 2000) -> str:
    if not results:
        return "No memories matched. Try a different, more literal keyword."

    lines = []
    for position, result in enumerate(results, start=1):
        lines.append(
            f"{position}. {result['id']} ({result['type']}, {result['updated']})"
        )
        lines.append(f"   {result['snippet']}")

    text = "\n".join(lines)
    if len(text) > max_chars:
        text = text[: max_chars - 20].rsplit("\n", 1)[0] + "\n… (truncated)"
    return text


def search_text(
    query: str,
    limit: int = 5,
    root: Path | None = None,
    notes: list[Note] | None = None,
) -> str:
    return render_results(search(query, limit=limit, root=root, notes=notes))


__all__ = ["search", "search_text", "render_results", "tokenize"]
