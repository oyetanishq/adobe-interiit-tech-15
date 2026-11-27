"""The quiz bank: questions, the passages they cite, and the checks code can run on them.

A question cites one passage and quotes the words that support its keyed answer. Code checks
that the quote really is in the passage; whether the quote supports the answer is judged
separately (see gate.py).
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path

MIN_PARAGRAPH_CHARS = 40
MIN_QUOTE_WORDS = 6
MAX_QUOTE_WORDS = 60
OPTIONS = 4


@dataclass(frozen=True)
class Passage:
    passage_id: str  # <article slug>#p<paragraph number>
    title: str
    url: str
    revid: int
    licence: str
    text: str


@dataclass(frozen=True)
class Item:
    item_id: str
    topic_id: str
    level: int
    stem: str
    options: tuple[str, ...]
    answer: int  # index into options
    passage_id: str
    quote: str
    also_topics: tuple[str, ...] = ()  # prerequisite topics the question also exercises
    status: str = "draft"
    written_by: str = ""


def slug(title: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", title).strip("_")


def squash(text: str) -> str:
    """Collapse runs of whitespace, so a quote copied across a line break still matches."""
    return " ".join(text.split())


def paragraphs(article_text: str) -> list[str]:
    """The article's paragraphs in order. Headings and very short lines are left out.
    The numbering is stable for one revision of the article."""
    out = []
    for line in article_text.split("\n"):
        line = line.strip()
        if len(line) < MIN_PARAGRAPH_CHARS or (line.startswith("==") and line.endswith("==")):
            continue
        out.append(line)
    return out


def load_manifest(raw_dir: Path) -> dict[str, dict]:
    path = raw_dir / "manifest.json"
    return json.loads(path.read_text()) if path.exists() else {}


def raw_passages(raw_dir: Path) -> dict[str, Passage]:
    """Every paragraph of every fetched article, keyed by passage id."""
    out: dict[str, Passage] = {}
    for name, meta in sorted(load_manifest(raw_dir).items()):
        text = (raw_dir / f"{name}.txt").read_text()
        for k, para in enumerate(paragraphs(text)):
            pid = f"{name}#p{k}"
            out[pid] = Passage(pid, meta["title"], meta["url"], int(meta["revid"]), meta["licence"], para)
    return out


def load_passages(path: Path) -> dict[str, Passage]:
    out: dict[str, Passage] = {}
    if not path.exists():
        return out
    for line in path.read_text().splitlines():
        if line.strip():
            r = json.loads(line)
            out[r["passage_id"]] = Passage(r["passage_id"], r["title"], r["url"], int(r["revid"]), r["licence"], r["text"])
    return out


def write_passages(path: Path, passages: list[Passage]) -> None:
    lines = [
        json.dumps(
            {"passage_id": p.passage_id, "title": p.title, "url": p.url, "revid": p.revid, "licence": p.licence, "text": p.text},
            ensure_ascii=False,
        )
        for p in sorted(passages, key=lambda p: p.passage_id)
    ]
    path.write_text("\n".join(lines) + ("\n" if lines else ""))


def parse_item(record: dict) -> Item:
    return Item(
        str(record["item_id"]),
        str(record["topic_id"]),
        int(record["level"]),
        str(record["stem"]).strip(),
        tuple(str(o).strip() for o in record["options"]),
        int(record["answer"]),
        str(record["passage_id"]),
        str(record["quote"]).strip(),
        tuple(record.get("also_topics") or ()),
        str(record.get("status") or "draft"),
        str(record.get("written_by") or ""),
    )


def load_items(path: Path) -> list[Item]:
    """Items from one .jsonl file, or from every .jsonl file in a folder."""
    files = sorted(path.glob("*.jsonl")) if path.is_dir() else [path]
    items: list[Item] = []
    for f in files:
        if not f.exists():
            continue
        for n, line in enumerate(f.read_text().splitlines(), 1):
            if not line.strip():
                continue
            try:
                items.append(parse_item(json.loads(line)))
            except (ValueError, KeyError, TypeError) as exc:
                raise ValueError(f"{f.name} line {n}: {exc!r}") from exc
    return items


_BANNED_OPTIONS = ("all of the above", "none of the above", "both a and b", "all of these", "none of these")


def check_items(items: list[Item], passages: dict[str, Passage], topic_levels: dict[str, set[int]] | None = None) -> list[str]:
    """Problems code can find without judging meaning. An empty list means the items pass.
    `topic_levels` is topic -> the levels its modules have; when given, topic and level are checked too."""
    problems: list[str] = []
    seen_ids: set[str] = set()
    seen_stems: dict[str, str] = {}
    for it in items:
        where = it.item_id
        if it.item_id in seen_ids:
            problems.append(f"{where}: item id is used twice")
        seen_ids.add(it.item_id)
        want = f"{it.topic_id}.L{it.level}.q"
        if not it.item_id.startswith(want) or not it.item_id[len(want) :].isdigit():
            problems.append(f"{where}: item id should look like {want}01")
        if topic_levels is not None:
            if it.topic_id not in topic_levels:
                problems.append(f"{where}: unknown topic {it.topic_id}")
            elif it.level not in topic_levels[it.topic_id]:
                problems.append(f"{where}: topic {it.topic_id} has no module at level {it.level}")
            for t in it.also_topics:
                if t not in topic_levels:
                    problems.append(f"{where}: also_topics names unknown topic {t}")
        if len(it.stem) < 15:
            problems.append(f"{where}: the question is too short")
        key = squash(it.stem).lower()
        if key in seen_stems:
            problems.append(f"{where}: same question as {seen_stems[key]}")
        seen_stems[key] = it.item_id
        if len(it.options) != OPTIONS:
            problems.append(f"{where}: {len(it.options)} options, need {OPTIONS}")
        if len({squash(o).lower() for o in it.options}) != len(it.options) or any(not o for o in it.options):
            problems.append(f"{where}: options are empty or repeat")
        if any(squash(o).lower().rstrip(".") in _BANNED_OPTIONS for o in it.options):
            problems.append(f"{where}: an option like 'all of the above' is not allowed")
        if not 0 <= it.answer < len(it.options):
            problems.append(f"{where}: answer index {it.answer} is out of range")
        passage = passages.get(it.passage_id)
        if passage is None:
            problems.append(f"{where}: unknown passage {it.passage_id}")
            continue
        words = len(it.quote.split())
        if not MIN_QUOTE_WORDS <= words <= MAX_QUOTE_WORDS:
            problems.append(f"{where}: quote has {words} words, need {MIN_QUOTE_WORDS} to {MAX_QUOTE_WORDS}")
        if squash(it.quote) not in squash(passage.text):
            problems.append(f"{where}: the quote is not in passage {it.passage_id}")
    return problems


def answer_spread(items: list[Item]) -> dict[int, int]:
    """How often each option position is the keyed answer. A lopsided bank lets a student guess."""
    counts = {i: 0 for i in range(OPTIONS)}
    for it in items:
        if it.answer in counts:
            counts[it.answer] += 1
    return counts


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
