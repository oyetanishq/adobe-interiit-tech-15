"""Evaluation with simulated students, after PersonaPath (Liu et al. 2026).

Students come in a 1:3:1 mix of low, average and high. Each has a hidden true accuracy per topic and
level that follows Koedinger et al. (2023): where a student starts differs a lot, and every answered
question with feedback adds about 0.1 log-odds. That is deliberately not BKT, so the tracker is
tested against something it did not produce. Each system is run step by step: the student follows
the roadmap, answers quizzes, misses days, and the roadmap is rebuilt when something changes.

What the simulator assumes, it cannot prove. Practice raises accuracy here because the model says
so; the comparison shows how well each system aims that practice and catches wrong claims.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from recmodel.build import build_plan as v1_build
from recmodel.verify import verify as v1_verify

from .graph import Graph, with_bank
from .mastery import predict_correct, translate
from .plan import build_plan
from .quiz import pick_items
from .quizplan import required_levels
from .verify import verify

MASTERED_TRUE = 0.80  # Koedinger's mastery line: 80% correct
GUESS = 0.25

# start is the accuracy after instruction (Koedinger: 55%, 65%, 75% at the quartiles)
GROUPS = {
    "low": {"start": 0.55, "pace": 1.25, "adherence": 0.85, "teaching": 120, "free": 240, "false_claims": 2, "true_claims": 0},
    "average": {"start": 0.65, "pace": 1.00, "adherence": 0.93, "teaching": 180, "free": 300, "false_claims": 1, "true_claims": 1},
    "high": {"start": 0.75, "pace": 0.85, "adherence": 0.98, "teaching": 180, "free": 300, "false_claims": 0, "true_claims": 3},
}
MIX = ("low", "average", "average", "average", "high")
CLAIMABLE = (
    "dsa.complexity.big_o",
    "dsa.hashing.hash_maps_sets",
    "dsa.sorting_searching.sorting_algorithms",
    "dsa.arrays_linked_lists.two_pointers",
    "dsa.trees_bst.traversals",
    "programming.testing_debugging.reading_errors_debugging",
)

SYSTEMS = {
    "v2": {"engine": "v2", "solver": True},
    "v2 without the solver": {"engine": "v2", "solver": False},
    "v2 with score thresholds in place of BKT": {"engine": "v2", "solver": False, "rule": "score"},
    "v2 without the quiz loop": {"engine": "v2", "solver": False, "quizzes": False},
    "v1": {"engine": "v1"},
}


def logit(p: float) -> float:
    return math.log(p / (1 - p))


def sigmoid(x: float) -> float:
    return 1 / (1 + math.exp(-x))


def unit(*parts) -> float:
    """A number in [0, 1) fixed by its arguments: the same student gets the same luck under every system."""
    digest = hashlib.sha256("|".join(str(p) for p in parts).encode("utf-8")).hexdigest()
    return int(digest[:12], 16) / 16**12


@dataclass
class Persona:
    student_id: str
    group: str
    profile: dict
    start: float  # log-odds of a right answer once a topic has been studied
    learn: float  # log-odds gained per answered question
    pace: float
    adherence: float
    knows: set[tuple[str, int]] = field(default_factory=set)  # known before any study
    claims: list[str] = field(default_factory=list)


def personas(graph: Graph, base_profile: dict, count: int) -> list[Persona]:
    kb = graph.kb
    unknown = [mid for mid in CLAIMABLE if mid not in kb.modules]
    if unknown:
        raise ValueError(f"the evaluation names modules that are not in the graph: {', '.join(unknown)}")
    out = []
    for n in range(count):
        group = MIX[n % len(MIX)]
        g = GROUPS[group]
        sid = f"P{n + 1:03d}"
        profile = json.loads(json.dumps(base_profile))
        profile["student_id"] = sid
        profile["about"] = f"Simulated {group} student for the evaluation."
        profile["hours"] = {"teaching_day_minutes": g["teaching"], "free_day_minutes": g["free"]}
        order = sorted(CLAIMABLE, key=lambda mid: unit(sid, "claim", mid))
        knows = {(kb.modules[mid].topic_id, kb.modules[mid].level) for mid in order[: g["true_claims"]]}
        # a student who knows a topic at a level says so for every module of it
        true_claims = sorted(m.module_id for m in kb.modules.values() if (m.topic_id, m.level) in knows)
        false_claims = order[g["true_claims"] : g["true_claims"] + g["false_claims"]]
        out.append(
            Persona(
                sid,
                group,
                profile,
                logit(g["start"]) + (unit(sid, "start") - 0.5) * 0.4,
                0.09 + (unit(sid, "learn") - 0.5) * 0.03,
                g["pace"],
                g["adherence"],
                knows,
                true_claims + false_claims,
            )
        )
    return out


class Truth:
    """What the simulated student really knows. Nothing in the engine reads this."""

    def __init__(self, graph: Graph, persona: Persona):
        self.kb, self.persona = graph.kb, persona
        self.attempts: dict[tuple[str, int], int] = {}
        self.studied: set[tuple[str, int]] = set()
        self.studied_modules: set[str] = set()
        state_levels: dict[str, int] = {}
        for course_id in persona.profile.get("grades", {}):
            for topic, level in self.kb.course_topics.get(course_id, {}).items():
                state_levels[topic] = max(state_levels.get(topic, 0), level)
        self.graded = {(t, lvl) for t, top in state_levels.items() for lvl in range(1, top + 1)}

    def accuracy(self, topic: str, level: int) -> float:
        key = (topic, level)
        gained = self.persona.learn * self.attempts.get(key, 0)
        if key in self.persona.knows:
            return sigmoid(logit(0.90) + gained)
        if key in self.studied or key in self.graded:
            difficulty = (unit("difficulty", topic, level) - 0.5) * 0.8
            return sigmoid(self.persona.start + difficulty + gained)
        return sigmoid(logit(GUESS) + gained)

    def answer(self, topic: str, level: int) -> bool:
        key = (topic, level)
        n = self.attempts.get(key, 0)
        right = unit(self.persona.student_id, "answer", topic, level, n) < self.accuracy(topic, level)
        self.attempts[key] = n + 1  # every answer comes with feedback, so it is a practice opportunity
        return right

    def study(self, module_id: str) -> None:
        module = self.kb.modules[module_id]
        self.studied.add((module.topic_id, module.level))
        self.studied_modules.add(module_id)


def _levels_in_goal(graph: Graph, variant_id: str) -> list[tuple[str, int]]:
    kb = graph.kb
    required = required_levels(graph, kb.variants[variant_id])
    return sorted({(m.topic_id, m.level) for m in kb.modules.values() if required.get(m.topic_id, 0) >= m.level})


def simulate(graph: Graph, persona: Persona, system: dict, today: date, max_days: int = 400) -> dict:
    kb = graph.kb
    profile = persona.profile
    hard = date.fromisoformat(profile["goal"]["hard_date"])
    truth = Truth(graph, persona)
    v2 = system["engine"] == "v2"
    rule = system.get("rule", "bkt")
    events: list[dict] = [{"type": "claim", "module_id": mid, "at": f"{today.isoformat()}T08:00:00"} for mid in persona.claims]

    def build(day: date, prev: dict | None, version: int) -> dict:
        if not v2:
            return v1_build(kb, profile, events, day, version=version)
        graph.v2["bkt"]["rule"] = rule
        plan = build_plan(graph, profile, events, day, prev=prev, version=version, use_solver=system.get("solver", False), quizzes=system.get("quizzes", True))
        if plan["status"] != "fits":
            squeezed = build_plan(graph, profile, events, day, mode="compress", prev=prev, version=version, use_solver=system.get("solver", False), quizzes=system.get("quizzes", True))
            if squeezed["status"] == "fits":
                plan = squeezed
        return plan

    def check(plan: dict) -> list[str]:
        if v2:
            graph.v2["bkt"]["rule"] = rule
            return verify(graph, profile, events, plan)
        return v1_verify(kb, profile, events, plan)

    stats = {
        "plans": 0, "invalid_plans": 0, "replans": 0, "does_not_fit": 0, "solver_kept": 0, "solver_proven": 0, "solver_ran": 0,
        "moved_solver": 0, "moved_packed": 0, "study_minutes": 0, "wasted_minutes": 0, "quiz_questions": 0, "track_error": [], "calls": {"mastered": [], "weak": []},
        "gaps": [], "progress": [],
    }

    def note(plan: dict) -> None:
        stats["plans"] += 1
        stats["invalid_plans"] += bool(check(plan))
        stats["does_not_fit"] += plan["status"] != "fits"
        info = plan.get("solver") or {}
        if info.get("movement"):
            stats["solver_ran"] += 1
            stats["solver_kept"] += bool(info["used"])
            stats["solver_proven"] += all(s["status"] == "OPTIMAL" for s in info["stages"]) and bool(info["stages"])
            stats["moved_packed"] += info["movement"]["packed"]
            stats["moved_solver"] += min(info["movement"]["solver"], info["movement"]["packed"]) if info["used"] else info["movement"]["packed"]

    levels = _levels_in_goal(graph, profile["goal"]["variant_id"])

    def proficiency() -> float:
        return sum(truth.accuracy(t, lvl) for t, lvl in levels) / len(levels)

    plan = build(today, None, 1)
    note(plan)
    day = today
    spent: dict[str, float] = {}
    for _ in range(max_days):
        if day > hard:
            break
        todays = next((d for d in plan["days"] if d["date"] == day.isoformat()), None)
        remaining = any(d["date"] >= day.isoformat() and any(e["kind"] != "semester" for e in d["entries"]) for d in plan["days"])
        if not remaining:
            break
        replan = False
        skipped = unit(persona.student_id, "day", day.isoformat()) >= persona.adherence
        has_work = todays is not None and any(e["kind"] != "semester" for e in todays["entries"])
        if skipped and has_work:
            replan = True
        elif todays is not None:
            clock = datetime(day.year, day.month, day.day, 18, 0)
            for e in todays["entries"]:
                if e["kind"] == "semester":
                    continue
                if e["kind"] in ("quiz", "practice"):
                    quiz_id, session = e["quiz_id"], f"{e['quiz_id']}@{day.isoformat()}"
                    for item_id in pick_items(graph, profile, events, quiz_id, e["questions"]):
                        _, topic, lvl, _ = item_id.split(":") if item_id.startswith("synthetic:") else (None, graph.items[item_id].topic_id, f"L{graph.items[item_id].level}", None)
                        level = int(lvl[1:])
                        before = truth.accuracy(topic, level)
                        clock += timedelta(minutes=2)
                        events.append({"type": "answer", "quiz_id": quiz_id, "session_id": session, "item_id": item_id, "correct": truth.answer(topic, level), "at": clock.isoformat()})
                        stats["quiz_questions"] += 1
                        stats["_last"] = (topic, level, before)
                    clock += timedelta(seconds=1)
                    events.append({"type": "quiz_finished", "quiz_id": quiz_id, "session_id": session, "at": clock.isoformat()})
                    mastery = translate(graph, profile, events)
                    for record in mastery.outcomes:
                        if record["at"] != clock.isoformat():
                            continue
                        true_now = truth.accuracy(record["topic_id"], record["level"])
                        stats["track_error"].append(abs(predict_correct(mastery.estimate[(record["topic_id"], record["level"])], graph.v2["bkt"]) - true_now))
                        if record["outcome"] in ("mastered", "weak"):
                            stats["calls"][record["outcome"]].append(true_now)
                        if record["outcome"] in ("weak", "flagged") or (record["kind"] == "check" and record["outcome"] != "mastered"):
                            replan = True
                    continue
                part = e.get("part", "1/1")
                first, last = part.split("/")[0] == "1", part.split("/")[0] == part.split("/")[1]
                took = e["minutes"] * persona.pace / (plan["summary"]["pace"] or 1)
                stats["study_minutes"] += e["minutes"]
                members = e["modules"] if e["kind"] == "one_shot" else [e["module_id"]]
                if first:
                    for mid in members:
                        module = kb.modules[mid]
                        known = truth.accuracy(module.topic_id, module.level)
                        stats["gaps"].append(abs(known - module.level / 3))  # PersonaPath's Cog-Gap, with level/3 as difficulty
                        if (module.topic_id, module.level) in persona.knows:
                            stats["wasted_minutes"] += plan["modules"][mid]["minutes"]
                    if e["kind"] != "one_shot":
                        events.append({"type": "started", "module_id": members[0], "at": clock.isoformat()})
                clock += timedelta(minutes=took)
                if e["kind"] == "one_shot":
                    if last:
                        for mid in members:
                            events.append({"type": "finished", "module_id": mid, "form": "one_shot", "at": clock.isoformat()})
                            truth.study(mid)
                    continue
                mid = members[0]
                spent[mid] = spent.get(mid, 0) + took
                if last:
                    events.append({"type": "finished", "module_id": mid, "at": clock.isoformat(), "spent_minutes": round(spent[mid], 1)})
                    truth.study(mid)
                    stats["progress"].append(proficiency())
        day += timedelta(days=1)
        if not replan and day.weekday() == 0 and v2:
            now_pace = translate(graph, profile, events)
            from .mastery import state_of

            replan = abs(state_of(graph, profile, now_pace).pace / 1000 - plan["summary"]["pace"]) >= 0.05
        elif not replan and day.weekday() == 0:
            from recmodel.state import build_state

            replan = abs(build_state(kb, profile, events).pace / 1000 - plan["summary"]["pace"]) >= 0.05
        if replan and day <= hard:
            plan = build(day, plan, plan["version"] + 1)
            stats["replans"] += 1
            note(plan)

    graph.v2["bkt"]["rule"] = "bkt"
    finished_goal = not any(d["date"] >= day.isoformat() and any(e["kind"] != "semester" for e in d["entries"]) for d in plan["days"])
    mastered = sum(1 for t, lvl in levels if truth.accuracy(t, lvl) >= MASTERED_TRUE)
    false_claims = [mid for mid in persona.claims if (kb.modules[mid].topic_id, kb.modules[mid].level) not in persona.knows]
    studied_after_all = sum(1 for mid in false_claims if mid in truth.studied_modules)  # caught: the module was studied after all
    progress = stats.pop("progress")
    stalled = sum(1 for i in range(len(progress) - 5) if progress[i + 5] - progress[i] < 0.001)
    errors, gaps, calls = stats.pop("track_error"), stats.pop("gaps"), stats.pop("calls")
    stats.pop("_last", None)
    return dict(
        stats,
        student_id=persona.student_id,
        group=persona.group,
        days_used=(day - today).days,
        finished_goal=finished_goal,
        goal_levels=len(levels),
        truly_mastered=mastered,
        mean_accuracy=round(proficiency(), 4),
        false_claims=len(false_claims),
        false_claims_caught=studied_after_all,
        stalled_windows=stalled,
        cog_gap=round(sum(gaps) / len(gaps), 4) if gaps else None,
        tracking_error=round(sum(errors) / len(errors), 4) if errors else None,
        mastered_calls=len(calls["mastered"]),
        mastered_calls_right=sum(1 for a in calls["mastered"] if a >= MASTERED_TRUE),
        weak_calls=len(calls["weak"]),
        weak_calls_right=sum(1 for a in calls["weak"] if a < MASTERED_TRUE),
    )


def passes(row: dict) -> dict:
    """PersonaPath's three tests, put in this setting's terms. The cut-offs are ours.

    validity     every roadmap the student was given passes the independent checker
    adaptivity   every wrong claim was caught, and at most 5% of study time went on work already known
    efficiency   every roadmap fitted, the goal work was finished by the hard date, and progress never stalled
    """
    validity = row["invalid_plans"] == 0
    adaptivity = row["false_claims_caught"] == row["false_claims"] and row["wasted_minutes"] <= 0.05 * max(1, row["study_minutes"])
    efficiency = row["does_not_fit"] == 0 and row["finished_goal"] and row["stalled_windows"] == 0
    return {"validity": validity, "adaptivity": adaptivity, "efficiency": efficiency, "final": validity and adaptivity and efficiency}


def run(graph: Graph, base_profile: dict, today: date, count: int = 10, systems: dict | None = None, synthetic: bool = True, progress=None) -> dict:
    """Every system on every simulated student. With `synthetic`, every topic and level gets placeholder
    questions, so the quiz loop is measured on the whole goal and not only where questions are written."""
    bank = with_bank(graph, {(m.topic_id, m.level): 15 for m in graph.kb.modules.values()}) if synthetic else graph
    people = personas(bank, base_profile, count)
    rows = []
    for name, system in (systems or SYSTEMS).items():
        for persona in people:
            row = simulate(bank, persona, system, today)
            row["system"] = name
            row.update({f"pass_{k}": v for k, v in passes(row).items()})
            rows.append(row)
            if progress:
                progress(f"{name}: {persona.student_id} ({persona.group}) done, {row['replans']} replans")
    return {"today": today.isoformat(), "students": count, "mix": {g: sum(1 for p in people if p.group == g) for g in GROUPS}, "bank": "placeholder questions for every topic and level" if synthetic else "the written bank only", "rows": rows, "summary": summarise(rows)}


def summarise(rows: list[dict]) -> dict:
    out: dict[str, dict] = {}
    for name in dict.fromkeys(r["system"] for r in rows):
        mine = [r for r in rows if r["system"] == name]
        n = len(mine)

        def total(key: str) -> float:
            return sum(r[key] or 0 for r in mine)

        def mean(key: str):
            values = [r[key] for r in mine if r[key] is not None]
            return round(sum(values) / len(values), 4) if values else None

        out[name] = {
            "students": n,
            "plans": int(total("plans")),
            "valid_plans_share": round(1 - total("invalid_plans") / max(1, total("plans")), 4),
            "pass_validity": sum(r["pass_validity"] for r in mine),
            "pass_adaptivity": sum(r["pass_adaptivity"] for r in mine),
            "pass_efficiency": sum(r["pass_efficiency"] for r in mine),
            "pass_final": sum(r["pass_final"] for r in mine),
            "goal_levels_truly_mastered_share": round(total("truly_mastered") / max(1, total("goal_levels")), 4),
            "mean_true_accuracy": mean("mean_accuracy"),
            "false_claims_caught": f"{int(total('false_claims_caught'))} of {int(total('false_claims'))}",
            "wasted_minutes_per_student": round(total("wasted_minutes") / n, 1),
            "study_hours_per_student": round(total("study_minutes") / n / 60, 1),
            "quiz_questions_per_student": round(total("quiz_questions") / n, 1),
            "days_used": mean("days_used"),
            "cog_gap": mean("cog_gap"),
            "stalled_windows_per_student": round(total("stalled_windows") / n, 1),
            "tracking_error": mean("tracking_error"),
            "mastered_calls_right": f"{int(total('mastered_calls_right'))} of {int(total('mastered_calls'))}",
            "weak_calls_right": f"{int(total('weak_calls_right'))} of {int(total('weak_calls'))}",
            "replans_per_student": round(total("replans") / n, 1),
            "solver_replans": int(total("solver_ran")),
            "solver_proven": int(total("solver_proven")),
            "solver_kept": int(total("solver_kept")),
            "weeks_moved_with_solver": int(total("moved_solver")),
            "weeks_moved_by_packing": int(total("moved_packed")),
        }
    return out


LABELS = [
    ("pass_final", "Final pass (students, all three tests)"),
    ("pass_validity", "Validity pass"),
    ("pass_adaptivity", "Adaptivity pass"),
    ("pass_efficiency", "Efficiency pass"),
    ("valid_plans_share", "Share of roadmaps that pass the checker"),
    ("goal_levels_truly_mastered_share", "Goal topic-levels truly mastered"),
    ("mean_true_accuracy", "Mean true accuracy on the goal"),
    ("false_claims_caught", "Wrong claims caught"),
    ("wasted_minutes_per_student", "Minutes on work already known, per student"),
    ("study_hours_per_student", "Study hours per student"),
    ("quiz_questions_per_student", "Quiz questions per student"),
    ("cog_gap", "Cog-Gap (lower is closer)"),
    ("stalled_windows_per_student", "Stalled stretches of 5 steps, per student"),
    ("tracking_error", "Tracking error (predicted against true accuracy)"),
    ("mastered_calls_right", "'Mastered' calls that were right"),
    ("weak_calls_right", "'Weak' calls that were right"),
    ("replans_per_student", "Replans per student"),
    ("solver_replans", "Replans the solver ran on"),
    ("solver_proven", "of which proven optimal"),
    ("solver_kept", "of which its roadmap was kept"),
    ("weeks_moved_with_solver", "Weeks of movement, as built"),
    ("weeks_moved_by_packing", "Weeks of movement if always packed"),
]


def markdown(result: dict) -> str:
    names = list(result["summary"])
    lines = [
        f"Simulated students: {result['students']} ({', '.join(f'{v} {k}' for k, v in result['mix'].items())}). Start date {result['today']}. Bank: {result['bank']}.",
        "",
        "| Measure | " + " | ".join(names) + " |",
        "| --- | " + " | ".join("---" for _ in names) + " |",
    ]
    for key, label in LABELS:
        cells = []
        for name in names:
            value = result["summary"][name][key]
            cells.append("n/a" if value is None else str(value))
        lines.append(f"| {label} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"
