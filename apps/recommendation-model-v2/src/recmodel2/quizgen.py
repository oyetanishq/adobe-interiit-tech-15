"""Write quiz questions with a model. Offline only.

The model is shown numbered passages and asked for questions that each quote one of them. Whatever
it returns goes through the same code checks as a hand-written question (bank.check_items): a
question whose quote is not in its passage, or that is malformed, is dropped and reported, never
repaired. What survives is still a draft until the gate has judged it (gate.py).

The seed bank was not written through this function: see README.md.
"""

from __future__ import annotations

import json

from . import bank
from .llm import Complete, parse_json

SYSTEM = (
    "You write multiple-choice questions that test understanding of a topic at a stated level "
    "(1 awareness, 2 basic, 3 competent). Each question has four options with exactly one correct, "
    "stands on its own (never says 'according to the passage'), and cites one passage by its id with the exact "
    "words, copied character for character, that show the correct option is right (6 to 60 words). "
    "No 'all of the above' or 'none of the above'. Reply with JSON only: "
    '{"questions": [{"stem": "...", "options": ["...", "...", "...", "..."], "answer": 0, "passage_id": "...", "quote": "..."}]}'
)


def write_with_model(topic_id: str, level: int, passages: list[bank.Passage], complete: Complete, count: int, start_at: int = 1, name: str = "model") -> tuple[list[bank.Item], list[str]]:
    """Returns the questions that pass the code checks, and a line for each one that was dropped."""
    ask = {"topic_id": topic_id, "level": level, "questions_wanted": count, "passages": [{"passage_id": p.passage_id, "text": p.text} for p in passages]}
    try:
        value = parse_json(complete(SYSTEM, json.dumps(ask, ensure_ascii=False)))
        drafts = value["questions"] if isinstance(value, dict) else value
    except (ValueError, KeyError, TypeError):
        return [], ["the reply could not be read"]
    by_id = {p.passage_id: p for p in passages}
    kept: list[bank.Item] = []
    dropped: list[str] = []
    for draft in drafts:
        number = start_at + len(kept)
        try:
            item = bank.parse_item(dict(draft, item_id=f"{topic_id}.L{level}.q{number:02d}", topic_id=topic_id, level=level, status="draft", written_by=name))
        except (ValueError, KeyError, TypeError) as exc:
            dropped.append(f"malformed question: {exc!r}")
            continue
        problems = bank.check_items(kept + [item], by_id)
        if problems:
            dropped.append(problems[-1])
        else:
            kept.append(item)
    return kept, dropped
