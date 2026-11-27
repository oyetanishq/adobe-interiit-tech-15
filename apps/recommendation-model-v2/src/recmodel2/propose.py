"""Propose prerequisite edges from the order lessons are taught in, after InstructKG (AlRabah et al. 2026).

InstructKG reads two signals from course material: the order concepts are introduced in, and the
role a concept plays where it appears (defined, used as an example, or assumed). It only considers
pairs that appear together in a lesson or a cluster of lessons, asks a model for the relation, and
requires an exact quote.

What is here:
  * `temporal`: the order signal alone, with no model. Two topics are a candidate pair when both are
    taught in the same crawled course. "A needs B" is proposed when B is introduced before A in
    most of the courses that teach both. The paper's ablation found order alone recovers much of
    the accuracy on a course with a linear progression. The evidence is the lesson text the
    crawler already quoted for each topic, and code checks every quote is in the lesson.
  * `judge_with_model`: the paper's relation judge, for when lesson text and a model are available.
    It may only confirm or drop a candidate, and its quote must be found in the evidence it was shown.

Every row is written with status `proposed`. A proposed edge never blocks anything: a person
changes the status to `approved` in seed/proposed_edges.csv, and only then does it enter the roadmap.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

from .bank import squash
from .graph import Graph, _rows
from .llm import Complete, parse_json

FIELDS = ["topic", "needs", "level", "status", "confidence", "source", "quote", "support"]

JUDGE_SYSTEM = (
    "You are a course instructor building a prerequisite graph. For the ordered pair (A, B) decide whether "
    "A depends_on B, meaning B must be learned before A. Use only the evidence text. Be minimal: if the evidence "
    "does not clearly show it, answer null. Reply with JSON only: "
    '{"relation": "depends_on" or null, "confidence": 0.0 to 1.0, "justification": "one sentence", "quote": "exact words copied from the evidence"}'
)


def lessons(catalogue: Path) -> tuple[dict[str, dict], dict[str, list[dict]]]:
    """Lessons by id, and for each lesson the topics the crawler tied to it."""
    by_id = {r["module_id"]: r for r in _rows(catalogue / "modules.csv")}
    topics: dict[str, list[dict]] = {}
    with (catalogue / "module_topics.csv").open(newline="") as f:
        for r in csv.DictReader(f):
            topics.setdefault(r["module_id"].strip(), []).append({k: (v or "").strip() for k, v in r.items()})
    return by_id, topics


def _text(lesson: dict) -> str:
    return " ".join(lesson.get(k, "") or "" for k in ("title", "objectives", "key_terms", "abstract"))


def temporal(graph: Graph, catalogue: Path, min_courses: int = 2, min_share: float = 0.75) -> list[dict]:
    """Candidate edges from teaching order. `min_courses` and `min_share` are starting values."""
    kb = graph.kb
    by_id, lesson_topics = lessons(catalogue)
    # per course: where each topic is first taught, with the words that tie it to that lesson
    first: dict[str, dict[str, tuple[int, str, str]]] = {}
    for lesson_id, rows in lesson_topics.items():
        lesson = by_id.get(lesson_id)
        if lesson is None:
            continue
        position = int(lesson["position"])
        text = squash(_text(lesson))
        for row in rows:
            topic, span = row["topic_id"], row.get("quoted_span", "")
            if topic not in kb.topics or not span or squash(span) not in text:
                continue  # the quote must really be in the lesson
            seen = first.setdefault(lesson["resource_id"], {})
            if topic not in seen or position < seen[topic][0]:
                seen[topic] = (position, span, lesson["title"])

    known = {(e.dst, e.src) for e in kb.edges} | {(e.src, e.dst) for e in kb.edges}
    pairs: dict[tuple[str, str], list[tuple[str, tuple, tuple]]] = {}
    for course, seen in sorted(first.items()):
        for a in sorted(seen):
            for b in sorted(seen):
                if a != b:
                    pairs.setdefault((a, b), []).append((course, seen[a], seen[b]))

    out = []
    for (topic, needs), found in sorted(pairs.items()):
        if (topic, needs) in known or len(found) < min_courses:
            continue
        earlier = [f for f in found if f[2][0] < f[1][0]]  # `needs` is introduced before `topic`
        share = len(earlier) / len(found)
        if share < min_share:
            continue
        course, (pos_a, span_a, title_a), (pos_b, span_b, title_b) = earlier[0]
        out.append(
            {
                "topic": topic,
                "needs": needs,
                "level": min(kb.topics[needs].level, 2),
                "status": "proposed",
                "confidence": round(share, 2),
                "source": f"lesson order in the crawled catalogue ({course})",
                "quote": f'"{span_b}" in lesson {pos_b} ({title_b}) comes before "{span_a}" in lesson {pos_a} ({title_a})',
                "support": f"{len(earlier)} of {len(found)} courses",
                "same_skill": kb.topics[topic].skill_id == kb.topics[needs].skill_id,
            }
        )
    return out


def judge_with_model(candidates: list[dict], evidence: dict[tuple[str, str], str], complete: Complete) -> list[dict]:
    """Keep the candidates a model confirms with a quote that is really in the evidence it was shown.
    `evidence` maps (topic, needs) to the lesson text for that pair."""
    kept = []
    for c in candidates:
        text = evidence.get((c["topic"], c["needs"]), "")
        ask = json.dumps({"A": c["topic"], "B": c["needs"], "teaching_order": c["support"], "evidence": text}, ensure_ascii=False)
        try:
            verdict = parse_json(complete(JUDGE_SYSTEM, ask))
        except ValueError:
            continue
        quote = str(verdict.get("quote") or "")
        if verdict.get("relation") != "depends_on" or not quote or squash(quote) not in squash(text):
            continue
        kept.append(dict(c, confidence=round(float(verdict.get("confidence") or 0), 2), quote=quote, source=c["source"] + ", confirmed by a model"))
    return kept


def write(path: Path, rows: list[dict]) -> None:
    """Write proposals, keeping any row a person has already decided (status other than proposed)."""
    decided = {(r["topic"], r["needs"]): r for r in _rows(path) if r.get("status") not in ("proposed", "")}
    merged = {(r["topic"], r["needs"]): {k: r.get(k, "") for k in FIELDS} for r in rows}
    merged.update({key: {k: r.get(k, "") for k in FIELDS} for key, r in decided.items()})
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        for key in sorted(merged):
            writer.writerow(merged[key])
