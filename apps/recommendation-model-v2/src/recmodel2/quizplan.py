"""Put quizzes into the roadmap's list of work.

Four kinds, each an entry with a quiz id:

    topic:<topic>:L<level>          after the last module of that topic and level
    mixed:<skill>                   after the skill's last work, drawing on all its quizzed topics
    check:<module>                  first thing, when the student says they already know a module
    practice:<topic>:L<level>:<n>   the repair after a weak result: questions with feedback

A quiz is only placed where the bank has enough questions for it.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from recmodel.build import Item, to_entries
from recmodel.kb import Variant
from recmodel.policy import r5
from recmodel.state import State

from .graph import Graph
from .mastery import Mastery


@dataclass
class Work:
    entries: list[dict]
    before: list[tuple[int, int]] = field(default_factory=list)  # (i, j): entry i is finished before entry j starts
    sources: dict[int, list[int]] = field(default_factory=dict)  # quiz entry -> the entries it tests
    modules: dict[int, list[str]] = field(default_factory=dict)  # entry -> the module ids in it
    pinned: list[int] = field(default_factory=list)  # entries that stay in the first week


def quiz_minutes(questions: int, graph: Graph) -> int:
    return max(5, r5(questions * graph.v2["quiz"]["minutes_per_question"]))


def required_levels(graph: Graph, variant: Variant) -> dict[str, int]:
    out = {}
    for t in graph.kb.topics.values():
        gs = variant.skills.get(t.skill_id)
        if gs is not None:
            out[t.topic_id] = variant.topic_levels.get(t.topic_id, gs.required_level)
    return out


def build_work(graph: Graph, variant: Variant, items: list[Item], edges: list[tuple[str, str]], state: State, mastery: Mastery) -> Work:
    kb, q = graph.kb, graph.v2["quiz"]
    base = to_entries(kb, items)
    alive = {it.module_id: it for it in items if it.form != "dropped"}

    def members(entry: dict) -> list[str]:
        return entry["modules"] if entry["kind"] == "one_shot" else [entry["module_id"]]

    base_of = {mid: i for i, entry in enumerate(base) for mid in members(entry)}

    def in_progress(mid: str) -> bool:
        started, done = state.started_at.get(mid), state.finished_at.get(mid)
        return started is not None and (done is None or started > done)

    # what goes right after each base entry, and what goes before everything
    after: dict[int, list[tuple[tuple, dict, list[int]]]] = {}
    front: list[tuple[tuple, dict, list[int]]] = []

    def quiz_entry(quiz_id: str, kind: str, title: str, questions: int, **extra) -> dict:
        return {"kind": kind, "quiz_id": quiz_id, "title": title, "minutes": quiz_minutes(questions, graph), "questions": questions, **extra}

    def place(anchor: int | None, rank: tuple, entry: dict, tested: list[int]) -> None:
        if anchor is None:
            front.append((rank, entry, tested))
        else:
            after.setdefault(anchor, []).append((rank, entry, tested))

    # claims wait for their check
    for mid in sorted(state.claimed):
        module = kb.modules.get(mid)
        if module is None or f"check:{mid}" in mastery.finished or graph.count(module.topic_id, module.level) < q["check_questions"]:
            continue
        if state.level(module.topic_id) >= module.level:
            continue  # the level is already shown, so there is nothing left to check
        entry = quiz_entry(f"check:{mid}", "quiz", f"Check: {module.title}", q["check_questions"], topic_id=module.topic_id, level=module.level)
        place(None, (0, mid), entry, [])

    # topic quizzes
    required = required_levels(graph, variant)
    by_level: dict[tuple[str, int], list[int]] = {}
    for mid, it in alive.items():
        by_level.setdefault((it.topic_id, it.level), []).append(base_of[mid])
    studied: set[tuple[str, int]] = set()
    for mid in state.finished_at:
        module = kb.modules.get(mid)
        if module is not None and required.get(module.topic_id, 0) >= module.level:
            studied.add((module.topic_id, module.level))
    quizzed: dict[str, set[tuple[str, int]]] = {}  # skill -> topic levels with a quiz, placed now or taken before
    for topic, level in sorted(set(by_level) | studied):
        quiz_id = f"topic:{topic}:L{level}"
        skill = kb.topics[topic].skill_id
        if graph.count(topic, level) < q["topic_questions"]:
            continue
        if quiz_id in mastery.finished:
            quizzed.setdefault(skill, set()).add((topic, level))
            continue
        if state.level(topic) >= level:
            continue
        quizzed.setdefault(skill, set()).add((topic, level))
        entry = quiz_entry(quiz_id, "quiz", f"Quiz: {kb.topics[topic].name} (level {level})", q["topic_questions"], topic_id=topic, level=level)
        tested = sorted(set(by_level.get((topic, level), [])))
        place(max(tested) if tested else None, (1, topic, level), entry, tested)

    # practice after a weak result
    for topic, repair in sorted(mastery.repairs.items()):
        done = mastery.practice_done.get(topic)
        if done is not None and done > repair["at"]:
            continue
        available = graph.count(topic, repair["level"])
        if available < 1:
            continue
        questions = min(q["practice_questions"], available)
        quiz_id = f"practice:{topic}:L{repair['level']}:{repair['number']}"
        entry = quiz_entry(quiz_id, "practice", f"Practice: {kb.topics[topic].name} (level {repair['level']})", questions, topic_id=topic, level=repair["level"], why=f"weak quiz result on {topic}")
        reviews = [base_of[it.module_id] for it in alive.values() if it.kind == "review" and it.reason.startswith(f"weak score on {topic}:")]
        own = [base_of[mid] for mid, it in alive.items() if it.topic_id == topic and it.level <= repair["level"]]
        tested = sorted(set(reviews + own))
        place(max(tested) if tested else None, (2, topic), entry, tested)

    # one mixed quiz per skill
    for skill, levels in sorted(quizzed.items()):
        quiz_id = f"mixed:{skill}"
        if quiz_id in mastery.finished or len(levels) < 2:
            continue
        if sum(graph.count(t, lvl) for t, lvl in levels) < q["mixed_questions"]:
            continue
        tested = sorted({base_of[mid] for mid, it in alive.items() if kb.topics[it.topic_id].skill_id == skill})
        entry = quiz_entry(quiz_id, "quiz", f"Mixed quiz: {kb.skills[skill]}", q["mixed_questions"], skill_id=skill)
        place(max(tested) if tested else None, (3, skill), entry, tested)

    # flatten: the front, then every base entry followed by its quizzes
    work = Work([])
    new_index: dict[int, int] = {}
    pending: list[tuple[int, list[int]]] = []  # (new index of a quiz, the base entries it tests)

    def add(entry: dict, tested: list[int] | None = None) -> int:
        work.entries.append(entry)
        index = len(work.entries) - 1
        if tested is not None:
            pending.append((index, tested))
        return index

    for _, entry, tested in sorted(front, key=lambda x: x[0]):
        work.pinned.append(add(entry, tested))
    for i, entry in enumerate(base):
        new_index[i] = add(entry)
        work.modules[new_index[i]] = members(entry)
        if any(in_progress(mid) for mid in members(entry)):
            work.pinned.append(new_index[i])
        for _, quiz, tested in sorted(after.get(i, []), key=lambda x: x[0]):
            add(quiz, tested)

    pairs = {(new_index[base_of[p]], new_index[base_of[d]]) for p, d in edges if p in alive and d in alive and base_of[p] != base_of[d]}
    for index, tested in pending:
        tested_new = [new_index[t] for t in tested]
        if tested_new:
            work.sources[index] = tested_new
            pairs.update((t, index) for t in tested_new)
    # a topic quiz comes before the mixed quiz of its skill
    quiz_at = {e["quiz_id"]: i for i, e in enumerate(work.entries) if "quiz_id" in e}
    for quiz_id, index in quiz_at.items():
        if quiz_id.startswith("mixed:"):
            skill = quiz_id.split(":", 1)[1]
            for other, j in quiz_at.items():
                if other.startswith("topic:") and kb.topics[work.entries[j]["topic_id"]].skill_id == skill:
                    pairs.add((j, index))
    work.before = sorted(pairs)
    return work
