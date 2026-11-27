"""The LLM baselines for the evaluation: a direct prompt, and a chain in the style of GenMentor
(Wang et al., WWW 2025). Each is asked for the modules to study, in order. Its answer is then put
on days by the same placer and checked by the same checker as every other roadmap, so the
comparison is about what the model chose and in what order.

These need a model (see llm.py). Nothing here is used when a roadmap is built for a student.
"""

from __future__ import annotations

import json
from datetime import date

from recmodel.build import covered_now, goal_items
from recmodel.enrol import credit_checks
from recmodel.policy import r5
from recmodel.state import build_state
from recmodel.verify import verify as v1_verify

from .fill import Calendar, place
from .graph import Graph
from .llm import Complete, parse_json

PATH_RULES = (
    'Reply with JSON only: {"modules": ["module_id", ...]} listing the modules to study, in study order. '
    "Use only module ids from the catalogue. Leave out what the student has already shown. A module never comes before its prerequisites."
)
DIRECT_SYSTEM = "You plan what a student should study to reach a career goal. " + PATH_RULES
GAP_SYSTEM = (
    "You identify a skill gap. Think step by step: list the key duties of the goal role, the skills each duty needs, and the level needed. "
    'Then compare with what the student has shown. Reply with JSON only: {"reasoning": "...", "gap": [{"skill_id": "...", "level": 1}]}'
)
PATH_SYSTEM = "You schedule a learning path that closes a skill gap. It should get harder step by step and keep the learner engaged. " + PATH_RULES
LEARNER_SYSTEM = (
    "You play the learner described. React to the proposed learning path as that learner would: what is too hard, too easy, out of order or missing. "
    'Reply with JSON only: {"feedback": "..."}'
)


def describe(graph: Graph, profile: dict, today: date) -> dict:
    """What a baseline is told: the goal, what the student has shown, and the catalogue."""
    kb = graph.kb
    variant = kb.variants[profile["goal"]["variant_id"]]
    state = build_state(kb, profile, [])
    return {
        "goal": {"name": variant.name, "hard_date": profile["goal"]["hard_date"], "skills": [{"skill_id": s.skill_id, "importance": s.importance, "required_level": s.required_level} for s in variant.skills.values()]},
        "student": {"about": profile.get("about", ""), "today": today.isoformat(), "shown_levels": dict(sorted(state.topic_level.items())), "minutes_per_day": profile["hours"]},
        "catalogue": [{"module_id": m.module_id, "topic_id": m.topic_id, "skill_id": kb.topics[m.topic_id].skill_id, "level": m.level, "minutes": m.minutes, "title": m.title} for m in kb.modules.values()],
        "prerequisites": [{"module_id": mid, "after": list(before)} for mid, before in kb.prereqs.items() if before],
    }


def _modules(reply: str) -> list[str]:
    value = parse_json(reply)
    listed = value.get("modules", []) if isinstance(value, dict) else value
    return [str(m) for m in listed]


def direct(graph: Graph, profile: dict, today: date, complete: Complete) -> list[str]:
    return _modules(complete(DIRECT_SYSTEM, json.dumps(describe(graph, profile, today), ensure_ascii=False)))


def genmentor_style(graph: Graph, profile: dict, today: date, complete: Complete) -> list[str]:
    """Skill gap with reasoning, a first path, feedback from a role-played learner, a revised path."""
    told = describe(graph, profile, today)
    gap = parse_json(complete(GAP_SYSTEM, json.dumps({"goal": told["goal"], "student": told["student"]}, ensure_ascii=False)))
    first = _modules(complete(PATH_SYSTEM, json.dumps(dict(told, skill_gap=gap.get("gap", [])), ensure_ascii=False)))
    feedback = parse_json(complete(LEARNER_SYSTEM, json.dumps({"learner": told["student"], "path": first}, ensure_ascii=False)))
    return _modules(complete(PATH_SYSTEM, json.dumps(dict(told, skill_gap=gap.get("gap", []), previous_path=first, learner_feedback=feedback.get("feedback", "")), ensure_ascii=False)))


def score(graph: Graph, profile: dict, today: date, order: list[str]) -> dict:
    """Put a model's ordered module list on days and check it like any roadmap."""
    kb = graph.kb
    variant = kb.variants[profile["goal"]["variant_id"]]
    hard = date.fromisoformat(profile["goal"]["hard_date"])
    state = build_state(kb, profile, [])
    reference, _ = goal_items(kb, variant, state, covered_now(kb, profile, today))
    wanted = {it.module_id: it for it in reference}

    unknown = [m for m in order if m not in kb.modules]
    known = list(dict.fromkeys(m for m in order if m in kb.modules))
    entries, modules = [], {}
    for mid in known:
        m = kb.modules[mid]
        minutes = max(5, r5(m.minutes * state.pace / 1000))
        ref = wanted.get(mid)
        entries.append({"kind": "goal", "topic_id": m.topic_id, "module_id": mid, "title": m.title, "minutes": minutes, "class": ref.cls if ref else "COULD"})
        modules[mid] = {"form": "full", "minutes": minutes, "class": ref.cls if ref else "COULD", "weight": (ref.weight if ref else 0) / 100, "kind": "goal", "reason": "", "first_day": None, "last_day": None}
    sched = place(Calendar(kb, profile, state, today, hard), state, entries)
    plan = {
        "version": 1, "mode": "full", "student_id": profile.get("student_id"), "variant_id": variant.variant_id, "today": today.isoformat(), "hard_date": hard.isoformat(),
        "finish_by": None, "status": "fits" if sched["fits"] else "does_not_fit", "note": None,
        "summary": dict(sched["summary"], pace=state.pace / 1000, spread=state.spread / 1000, extra_minutes_per_day=0),
        "days": sched["days"], "modules": modules, "cuts": [], "unplaced": sched["unplaced"], "semester_shortfall": sched["semester_shortfall"], "rule_checks": credit_checks(kb, profile, today),
    }
    problems = v1_verify(kb, profile, [], plan)

    def count(*phrases: str) -> int:
        return sum(1 for p in problems if any(phrase in p for phrase in phrases))

    return {
        "modules_listed": len(order),
        "unknown_ids": len(unknown),
        "repeated_ids": len(order) - len(unknown) - len(known),
        "prerequisite_problems": count("before its prerequisite", "neither done nor in the roadmap"),
        "already_shown": count("already shown", "already cover", "already finished"),
        "must_missing": count("a needed MUST module is missing"),
        "fits": sched["fits"],
        "problems": len(problems),
        "valid": not unknown and not problems,
        "wanted_modules_covered": round(len(set(known) & set(wanted)) / max(1, len(wanted)), 4),
    }
