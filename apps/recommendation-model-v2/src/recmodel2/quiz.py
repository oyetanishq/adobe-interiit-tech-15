"""Running a quiz: which questions to ask, and what to show once one is answered.

The choice of questions is a pure function of the graph and the event log, like everything else:
questions the student has seen least come first, and ties are broken by a hash of the student,
the quiz and the question, so two students get different questions and the same student always
gets the same ones for the same log.
"""

from __future__ import annotations

import hashlib

from .graph import Graph
from .mastery import Mastery, quiz_parts, translate


def _rank(student_id: str, quiz_id: str, item_id: str) -> str:
    return hashlib.sha256(f"{student_id}|{quiz_id}|{item_id}".encode("utf-8")).hexdigest()


def _from_pool(graph: Graph, mastery: Mastery, student_id: str, quiz_id: str, topic: str, level: int) -> list[str]:
    pool = graph.by_topic_level.get((topic, level), ())
    return sorted(pool, key=lambda item_id: (mastery.seen.get(item_id, 0), _rank(student_id, quiz_id, item_id)))


def pick_items(graph: Graph, profile: dict, events: list[dict], quiz_id: str, questions: int) -> list[str]:
    """The question ids for one sitting of a quiz."""
    kb = graph.kb
    mastery = translate(graph, profile, events)
    student_id = str(profile.get("student_id") or "")
    parts = quiz_parts(quiz_id)
    if parts["kind"] in ("topic", "practice"):
        return _from_pool(graph, mastery, student_id, quiz_id, parts["topic_id"], parts["level"])[:questions]
    if parts["kind"] == "check":
        module = kb.modules[parts["module_id"]]
        return _from_pool(graph, mastery, student_id, quiz_id, module.topic_id, module.level)[:questions]

    # mixed: go round the skill's quizzed topics, the least sure first
    levels = [
        key
        for key in sorted(graph.by_topic_level)
        if kb.topics[key[0]].skill_id == parts["skill_id"] and (f"topic:{key[0]}:L{key[1]}" in mastery.finished or key in mastery.estimate)
    ]
    if not levels:
        levels = [key for key in sorted(graph.by_topic_level) if kb.topics[key[0]].skill_id == parts["skill_id"]]
    levels.sort(key=lambda key: (mastery.estimate.get(key, 0.0), key))
    pools = {key: _from_pool(graph, mastery, student_id, quiz_id, *key) for key in levels}
    chosen: list[str] = []
    while len(chosen) < questions and any(pools.values()):
        for key in levels:
            if pools[key] and len(chosen) < questions:
                chosen.append(pools[key].pop(0))
    return chosen


def question(graph: Graph, item_id: str) -> dict:
    """What the student sees before answering."""
    item = graph.items[item_id]
    return {"item_id": item_id, "topic_id": item.topic_id, "level": item.level, "stem": item.stem, "options": list(item.options)}


def feedback(graph: Graph, item_id: str, choice: int) -> dict:
    """What the student sees after answering: the right answer and the passage that supports it.
    Koedinger's result holds where every error gets immediate feedback, so this is always shown."""
    item = graph.items[item_id]
    passage = graph.passages[item.passage_id]
    return {
        "item_id": item_id,
        "correct": choice == item.answer,
        "answer": item.answer,
        "answer_text": item.options[item.answer],
        "quote": item.quote,
        "source": {"title": passage.title, "url": passage.url, "revision": passage.revid, "licence": passage.licence},
    }


def answer_event(graph: Graph, quiz_id: str, item_id: str, choice: int, at: str, session_id: str | None = None) -> dict:
    """The event to append to the log for one answer."""
    event = {"type": "answer", "quiz_id": quiz_id, "item_id": item_id, "choice": choice, "correct": choice == graph.items[item_id].answer, "at": at}
    if session_id:
        event["session_id"] = session_id
    return event


def finish_event(quiz_id: str, at: str, session_id: str | None = None) -> dict:
    """The event that closes a sitting. Outcomes are decided when it arrives."""
    event = {"type": "quiz_finished", "quiz_id": quiz_id, "at": at}
    if session_id:
        event["session_id"] = session_id
    return event
