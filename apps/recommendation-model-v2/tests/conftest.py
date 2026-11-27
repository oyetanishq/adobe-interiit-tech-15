"""Shared fixtures. The graph is built from v1's seed and v2's calendar into a temporary folder,
with a small hand-made quiz bank, so the tests do not depend on the real bank being complete."""

import json
import shutil
from datetime import date
from pathlib import Path

import pytest

from recmodel2.graph import build_graph, load_graph, with_bank

ROOT = Path(__file__).resolve().parents[1]
V1_SEED = ROOT.parent / "recommendation-model-v1" / "seed"
TODAY = date(2025, 8, 4)

PASSAGE = "A hash table uses a hash function to compute an index into an array of buckets, from which the desired value can be found."


def write_bank(seed: Path, topic: str = "dsa.hashing", level: int = 2, count: int = 8) -> None:
    (seed / "quiz" / "items").mkdir(parents=True, exist_ok=True)
    passage = {"passage_id": "Hash_table#p0", "title": "Hash table", "url": "https://en.wikipedia.org/wiki/Hash_table", "revid": 1, "licence": "CC BY-SA 4.0", "text": PASSAGE}
    (seed / "quiz" / "passages.jsonl").write_text(json.dumps(passage) + "\n")
    lines = []
    for n in range(1, count + 1):
        lines.append(
            json.dumps(
                {
                    "item_id": f"{topic}.L{level}.q{n:02d}",
                    "topic_id": topic,
                    "level": level,
                    "stem": f"Test question number {n}: what does a hash function compute?",
                    "options": ["an index into an array of buckets", "a sorted order", "a linked list", "a call stack"],
                    "answer": 0,
                    "passage_id": "Hash_table#p0",
                    "quote": "uses a hash function to compute an index into an array of buckets",
                    "also_topics": ["programming.collections_strings"] if n <= 2 else [],
                }
            )
        )
    (seed / "quiz" / "items" / f"{topic}.jsonl").write_text("\n".join(lines) + "\n")


@pytest.fixture(scope="session")
def seed_dir(tmp_path_factory) -> Path:
    seed = tmp_path_factory.mktemp("v2seed")
    shutil.copy(ROOT / "seed" / "calendar.json", seed / "calendar.json")
    write_bank(seed)
    return seed


@pytest.fixture(scope="session")
def graph(seed_dir, tmp_path_factory):
    out = tmp_path_factory.mktemp("graph") / "kg.sqlite"
    build_graph(out, V1_SEED, seed_dir)
    return load_graph(out)


@pytest.fixture(scope="session")
def banked(graph):
    """The same graph with placeholder questions for every topic and level."""
    return with_bank(graph, {(m.topic_id, m.level): 15 for m in graph.kb.modules.values()})


@pytest.fixture
def profile() -> dict:
    return json.loads((ROOT / "seed" / "students" / "S001.json").read_text())


def answers(quiz_id: str, topic: str, level: int, pattern: str, at: str, session: str | None = None) -> list[dict]:
    """Answer events for one sitting: '1' is right, '0' is wrong. Ends with the quiz_finished event."""
    session = session or f"{quiz_id}@{at}"
    out = []
    for n, mark in enumerate(pattern):
        out.append({"type": "answer", "quiz_id": quiz_id, "session_id": session, "topic_id": topic, "level": level, "correct": mark == "1", "at": f"{at}T18:{n:02d}:00"})
    out.append({"type": "quiz_finished", "quiz_id": quiz_id, "session_id": session, "at": f"{at}T18:59:00"})
    return out
