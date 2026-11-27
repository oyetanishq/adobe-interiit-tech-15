"""Mastery per topic and level, and the bridge to v1.

Each quiz answer updates a Bayesian knowledge tracing (BKT) estimate: the probability that the
student knows the topic at that level. When a quiz is finished, the estimate decides one of three
outcomes for every topic and level the quiz touched:

    mastered   estimate >= 0.95     the level counts as shown
    weak       estimate <  0.40     the level is lowered and a repair is opened
    between                         nothing changes

The outcome is handed to v1 as one of its own `score` events, so v1's state, its choice of the
modules still needed and its checker all work unchanged. Answers are the only events that move an
estimate. Starting, finishing and claiming are exposure and never do.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field

from recmodel.canon import canonical
from recmodel.kb import KB
from recmodel.state import State, build_state

from .graph import Graph

V1_TYPES = ("grade", "started", "finished", "claim", "score")
V2_TYPES = ("answer", "quiz_finished")
QUIZ_KINDS = ("topic", "mixed", "check", "practice")


def bkt_update(p: float, correct: bool, bkt: dict) -> float:
    """Corbett and Anderson's update: condition on the answer, then allow for learning from the attempt."""
    guess, slip, learn = bkt["guess"], bkt["slip"], bkt["learn"]
    if correct:
        seen = p * (1 - slip) / (p * (1 - slip) + (1 - p) * guess)
    else:
        seen = p * slip / (p * slip + (1 - p) * (1 - guess))
    return seen + (1 - seen) * learn


def predict_correct(p: float, bkt: dict) -> float:
    """The chance the next answer is right, given the estimate."""
    return p * (1 - bkt["slip"]) + (1 - p) * bkt["guess"]


@dataclass
class Mastery:
    estimate: dict[tuple[str, int], float] = field(default_factory=dict)
    attempts: dict[tuple[str, int], int] = field(default_factory=dict)
    outcomes: list[dict] = field(default_factory=list)  # one per topic and level of every finished quiz
    repairs: dict[str, dict] = field(default_factory=dict)  # topic -> the open repair
    weak_count: dict[str, int] = field(default_factory=dict)  # weak results so far, per topic
    flagged: dict[str, dict] = field(default_factory=dict)  # topics past the repair limit
    finished: dict[str, str] = field(default_factory=dict)  # quiz id -> when it was last finished
    practice_done: dict[str, str] = field(default_factory=dict)  # topic -> when practice was last finished
    seen: dict[str, int] = field(default_factory=dict)  # question id -> times answered
    checked: set[str] = field(default_factory=set)  # modules whose claim has been checked by a quiz
    events_v1: list[dict] = field(default_factory=list)  # the log as v1 reads it

    def summary(self) -> dict:
        return {
            "estimates": {f"{t}@L{lvl}": round(p, 4) for (t, lvl), p in sorted(self.estimate.items())},
            "attempts": {f"{t}@L{lvl}": n for (t, lvl), n in sorted(self.attempts.items())},
            "repairs": {t: dict(r) for t, r in sorted(self.repairs.items())},
            "flagged": {t: dict(f) for t, f in sorted(self.flagged.items())},
            "finished_quizzes": dict(sorted(self.finished.items())),
        }


def resolve(graph: Graph, event: dict) -> tuple[str, int, tuple[str, ...]]:
    """The topic and level an answer counts for, and the prerequisite topics the question also exercises."""
    item_id = event.get("item_id")
    if item_id in graph.items:
        item = graph.items[item_id]
        return item.topic_id, item.level, item.also_topics
    if "topic_id" in event and "level" in event:
        return event["topic_id"], int(event["level"]), ()
    if isinstance(item_id, str) and item_id.startswith("synthetic:"):
        _, topic, level, _ = item_id.split(":")
        return topic, int(level[1:]), ()
    raise ValueError(f"answer names an unknown question: {item_id}")


def quiz_parts(quiz_id: str) -> dict:
    """topic:<topic>:L<level> | mixed:<skill> | check:<module> | practice:<topic>:L<level>:<n>"""
    kind, _, rest = quiz_id.partition(":")
    if kind not in QUIZ_KINDS or not rest:
        raise ValueError(f"unknown quiz id: {quiz_id}")
    if kind == "topic":
        topic, level = rest.rsplit(":L", 1)
        return {"kind": kind, "topic_id": topic, "level": int(level)}
    if kind == "practice":
        head, number = rest.rsplit(":", 1)
        topic, level = head.rsplit(":L", 1)
        return {"kind": kind, "topic_id": topic, "level": int(level), "number": int(number)}
    if kind == "check":
        return {"kind": kind, "module_id": rest}
    return {"kind": kind, "skill_id": rest}


def translate(graph: Graph, profile: dict, events: list[dict]) -> Mastery:
    """Read the whole log. Same events in any order give the same result."""
    kb = graph.kb
    bkt, quiz = graph.v2["bkt"], graph.v2["quiz"]
    policy = kb.policy
    between_score = (policy["strong_score"] + policy["weak_score"]) / 2

    for e in events:
        if e["type"] not in V1_TYPES + V2_TYPES:
            raise ValueError(f"unknown event type: {e['type']}")
    plain = [e for e in events if e["type"] in V1_TYPES]
    ours = sorted((e for e in events if e["type"] in V2_TYPES), key=lambda e: (e["at"], canonical(e)))

    # where an estimate starts: what grades, outside scores and claims already say
    base = build_state(kb, profile, plain)
    claimed_levels: set[tuple[str, int]] = set()
    for mid in base.claimed:
        module = kb.modules.get(mid)
        if module is not None:
            claimed_levels.update((module.topic_id, lvl) for lvl in range(1, module.level + 1))

    def prior(key: tuple[str, int]) -> float:
        topic, level = key
        if base.level(topic) >= level:
            return bkt["prior_shown"]
        if key in claimed_levels:
            return bkt["prior_claim"]
        return bkt["prior_none"]

    m = Mastery()
    sessions: dict[str, list[dict]] = {}
    derived: list[dict] = []

    def implicated(topic: str, level: int, missed_also: set[str]) -> list[str]:
        """Prerequisite topics that look like the cause of a weak result on `topic`."""
        out = []
        for edge in sorted((e for e in kb.edges if e.dst == topic), key=lambda e: e.src):
            tested = [lvl for lvl in range(1, edge.level + 1) if (edge.src, lvl) in m.attempts]
            low = bool(tested) and m.estimate[(edge.src, max(tested))] < bkt["prereq_low"]
            if low or edge.src in missed_also:
                out.append(edge.src)
        return out

    for e in ours:
        if e["type"] == "answer":
            topic, level, also = resolve(graph, e)
            if topic not in kb.topics:
                raise ValueError(f"answer names an unknown topic: {topic}")
            key = (topic, level)
            p = bkt_update(m.estimate.get(key, prior(key)), bool(e["correct"]), bkt)
            m.estimate[key] = p
            m.attempts[key] = m.attempts.get(key, 0) + 1
            if e.get("item_id"):
                m.seen[e["item_id"]] = m.seen.get(e["item_id"], 0) + 1
            sid = e.get("session_id") or e["quiz_id"]
            sessions.setdefault(sid, []).append({"key": key, "correct": bool(e["correct"]), "also": also})
            continue

        quiz_id = e["quiz_id"]
        parts = quiz_parts(quiz_id)
        answers = sessions.pop(e.get("session_id") or quiz_id, [])
        m.finished[quiz_id] = e["at"]
        if parts["kind"] == "check":
            m.checked.add(parts["module_id"])
        if parts["kind"] == "practice":
            m.practice_done[parts["topic_id"]] = e["at"]
        keys = list(dict.fromkeys(a["key"] for a in answers))
        for key in keys:
            topic, level = key
            p = m.estimate[key]
            right = sum(1 for a in answers if a["key"] == key and a["correct"])
            asked = sum(1 for a in answers if a["key"] == key)
            record = {"quiz_id": quiz_id, "kind": parts["kind"], "topic_id": topic, "level": level, "estimate": round(p, 4), "right": right, "asked": asked, "at": e["at"]}
            if bkt.get("rule", "bkt") == "score":
                # the ablation: v1's rule on the share of right answers in this sitting, with no estimate carried over
                judged, high, low = right / asked, policy["strong_score"], policy["weak_score"]
            else:
                judged, high, low = p, bkt["mastered"], bkt["weak"]
            if judged >= high:
                record["outcome"], score = "mastered", 1.0
                m.repairs.pop(topic, None)
            elif judged < low:
                open_repair = m.repairs.get(topic)
                if open_repair is not None and not m.practice_done.get(topic, "") > open_repair["at"]:
                    # the repair for the last weak result has not been done yet: this one adds nothing
                    record["outcome"], score = "weak", between_score
                    record["repair"] = "already open"
                elif m.weak_count.get(topic, 0) >= quiz["max_repairs"]:
                    record["outcome"], score = "flagged", between_score
                    m.flagged[topic] = {"level": level, "at": e["at"], "estimate": round(p, 4)}
                    m.repairs.pop(topic, None)
                else:
                    record["outcome"], score = "weak", 0.0
                    m.weak_count[topic] = m.weak_count.get(topic, 0) + 1
                    missed_also = {t for a in answers if a["key"] == key and not a["correct"] for t in a["also"]}
                    review = implicated(topic, level, missed_also)
                    m.repairs[topic] = {"level": level, "at": e["at"], "kind": "review" if review else "practice", "review": review, "number": m.weak_count[topic]}
                    record["repair"] = m.repairs[topic]["kind"]
            else:
                record["outcome"], score = "between", between_score
            m.outcomes.append(record)
            derived.append({"type": "score", "topic_id": topic, "level": level, "score": score, "source": f"quiz {quiz_id}, estimate {p:.2f}", "at": e["at"]})

    # a claim stands until its check quiz has been taken; after that the answers decide
    m.events_v1 = [e for e in plain if not (e["type"] == "claim" and e["module_id"] in m.checked)] + derived
    return m


def state_of(graph: Graph, profile: dict, mastery: Mastery) -> State:
    """v1's state, with quiz outcomes in it."""
    return build_state(graph.kb, profile, mastery.events_v1)


def repair_view(kb: KB, state: State, mastery: Mastery) -> tuple[KB, State]:
    """The knowledge base and state to hand to v1's `goal_items`, so that a weak quiz result brings
    back only what the repair calls for.

    v1 reviews every prerequisite of a weak topic, or repeats the topic's own module. v2 reviews only
    the prerequisites that look like the cause, and otherwise adds practice questions (see quizplan.py)
    in place of a repeat. A weak score that came from outside, not from a quiz, keeps v1's rule."""
    weak = dict(state.weak)
    keep_only: dict[str, set[str]] = {}
    for topic in state.weak:
        if topic not in mastery.weak_count:
            continue
        repair = mastery.repairs.get(topic)
        if repair is not None and repair["kind"] == "review":
            keep_only[topic] = set(repair["review"])
        else:
            del weak[topic]
    edges = [e for e in kb.edges if e.dst not in keep_only or e.src in keep_only[e.dst]]
    return dataclasses.replace(kb, edges=edges), dataclasses.replace(state, weak=weak)
