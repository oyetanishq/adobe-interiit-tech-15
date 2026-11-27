"""A simulated student, for the demo, the tests and the evaluation. It turns a roadmap into the
events a student who follows it would produce, quizzes included."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Callable

from .graph import Graph
from .mastery import quiz_parts
from .quiz import pick_items

# (topic, level, question id, quiz id) -> was the answer right
Answerer = Callable[[str, int, str, str], bool]


def always(result: bool) -> Answerer:
    return lambda topic, level, item_id, quiz_id: result


def study(
    graph: Graph,
    profile: dict,
    plan: dict,
    until: date,
    log: list[dict] | None = None,
    ratio: float = 1.0,
    stop_from: date | None = None,
    answerer: Answerer | None = None,
    skip_quizzes: bool = False,
) -> list[dict]:
    """Events for doing every entry placed before `until`. `log` is the event log so far (it decides
    which questions a quiz asks). `ratio` is how long the student really takes compared with the
    module's hours. From `stop_from` on, nothing is done. With `skip_quizzes`, quizzes are left untaken."""
    kb = graph.kb
    answerer = answerer or always(True)
    history = list(log or [])
    events: list[dict] = []
    spent: dict[str, float] = {}
    unit_done: dict[str, int] = {}
    unit_minutes = {u.unit_id: u.minutes for units in kb.units.values() for u in units}

    def emit(event: dict) -> None:
        events.append(event)
        history.append(event)

    for day in plan["days"]:
        d = date.fromisoformat(day["date"])
        if d >= until or (stop_from is not None and d >= stop_from):
            break
        clock = datetime(d.year, d.month, d.day, 18, 0)
        for e in day["entries"]:
            if e["kind"] == "semester":
                uid = e.get("unit_id")
                clock += timedelta(minutes=e["minutes"])
                if uid is not None:
                    unit_done[uid] = unit_done.get(uid, 0) + e["minutes"]
                    if unit_done[uid] >= unit_minutes[uid]:
                        emit({"type": "finished", "unit_id": uid, "at": clock.isoformat()})
                continue
            if e["kind"] in ("quiz", "practice"):
                if skip_quizzes:
                    continue
                quiz_id = e["quiz_id"]
                session = f"{quiz_id}@{day['date']}"
                step = e["minutes"] / max(1, e["questions"])
                for item_id in pick_items(graph, profile, history, quiz_id, e["questions"]):
                    clock += timedelta(minutes=step)
                    if item_id in graph.items:
                        topic, level = graph.items[item_id].topic_id, graph.items[item_id].level
                    else:
                        _, topic, lvl, _ = item_id.split(":")
                        level = int(lvl[1:])
                    emit({"type": "answer", "quiz_id": quiz_id, "session_id": session, "item_id": item_id, "correct": bool(answerer(topic, level, item_id, quiz_id)), "at": clock.isoformat()})
                clock += timedelta(seconds=1)
                emit({"type": "quiz_finished", "quiz_id": quiz_id, "session_id": session, "at": clock.isoformat()})
                continue
            part = e.get("part", "1/1")
            first, last = part.split("/")[0] == "1", part.split("/")[0] == part.split("/")[1]
            took = e["minutes"] * ratio / (plan["summary"]["pace"] or 1)
            if e["kind"] == "one_shot":
                clock += timedelta(minutes=took)
                if last:
                    for mid in e["modules"]:
                        emit({"type": "finished", "module_id": mid, "form": "one_shot", "at": clock.isoformat()})
                continue
            mid = e["module_id"]
            if first:
                emit({"type": "started", "module_id": mid, "at": clock.isoformat()})
            clock += timedelta(minutes=took)
            spent[mid] = spent.get(mid, 0) + took
            if last:
                emit({"type": "finished", "module_id": mid, "at": clock.isoformat(), "spent_minutes": round(spent[mid], 1)})
    return events


def topic_of_quiz(graph: Graph, quiz_id: str) -> str | None:
    parts = quiz_parts(quiz_id)
    if parts["kind"] == "check":
        return graph.kb.modules[parts["module_id"]].topic_id
    return parts.get("topic_id")
