"""Build one roadmap.

A pure function of the graph, the profile, the event log and today's date: no model call and no
clock read, so the same inputs always give the same roadmap.

    1. quiz answers -> mastery per topic and level (mastery.py), handed to v1 as score events
    2. v1 works out the state and the modules still needed
    3. quizzes are added to the list of work (quizplan.py)
    4. in compress mode, v1's exact selection shortens and drops until the work fits
    5. CP-SAT chooses the week for each entry (solve.py)
    6. the days are filled (fill.py), once for the solver's weeks and once by plain packing from
       today; the solver's roadmap is kept when it is no later and, on a replan, really moves less

The roadmap has v1's shape, plus `quizzes`, `mastery` and `solver`.
"""

from __future__ import annotations

from datetime import date

from recmodel.build import covered_now, goal_items, reweigh
from recmodel.canon import fingerprint
from recmodel.enrol import credit_checks

from .fill import Calendar, place
from .graph import Graph
from .mastery import repair_view, state_of, translate
from .quizplan import Work, build_work
from .solve import assign_weeks

QUIZ_KINDS = ("quiz", "practice")


def is_module_entry(entry: dict) -> bool:
    return entry["kind"] in ("goal", "one_shot")


def v1_view(plan: dict) -> dict:
    """The roadmap as v1 reads it: the same, without quiz and practice entries."""
    days = []
    for day in plan["days"]:
        entries = [e for e in day["entries"] if e["kind"] not in QUIZ_KINDS]
        if entries:
            days.append(dict(day, entries=entries))
    return dict(plan, days=days)


def movement(prev: dict, modules_first: dict[str, str], quiz_first: dict[str, str], today: date) -> int:
    """How far the work moved from the previous roadmap: for every module and quiz in both, the
    number of weeks between where it was and where it now starts, summed. Weeks count from today."""

    def week(day: str) -> int:
        return max(0, (date.fromisoformat(day) - today).days // 7)

    total = 0
    for mid, day in modules_first.items():
        before = (prev["modules"].get(mid) or {}).get("first_day")
        if before and day:
            total += abs(week(before) - week(day))
    for quiz_id, day in quiz_first.items():
        before = ((prev.get("quizzes") or {}).get(quiz_id) or {}).get("day")
        if before and day:
            total += abs(week(before) - week(day))
    return total


def _starts(sched: dict) -> tuple[dict[str, str], dict[str, str]]:
    """The first day of every module and of every quiz in a filled schedule."""
    modules: dict[str, str] = {}
    quizzes: dict[str, str] = {}
    for day in sched["days"]:
        for e in day["entries"]:
            if "quiz_id" in e:
                quizzes.setdefault(e["quiz_id"], day["date"])
            else:
                for mid in e.get("modules", [e["module_id"]] if "module_id" in e else []):
                    modules.setdefault(mid, day["date"])
    return modules, quizzes


def _previous_weeks(work: Work, prev: dict, today: date) -> dict[int, int]:
    """The week, counted from the new today, that each entry sat in in the previous roadmap."""
    out: dict[int, int] = {}
    for i, entry in enumerate(work.entries):
        if "quiz_id" in entry:
            day = (prev.get("quizzes") or {}).get(entry["quiz_id"], {}).get("day")
        else:
            day = (prev["modules"].get(work.modules[i][0]) or {}).get("first_day")
        if day:
            out[i] = max(0, (date.fromisoformat(day) - today).days // 7)
    return out


def build_plan(
    graph: Graph,
    profile: dict,
    events: list[dict],
    today: date,
    mode: str = "full",
    version: int = 1,
    prev: dict | None = None,
    extra_minutes: int = 0,
    hard_date: date | None = None,
    finish_by: date | None = None,
    use_solver: bool | None = None,
    quizzes: bool = True,
) -> dict:
    """mode "full" keeps every needed module. mode "compress" shortens and drops until the work fits
    before the hard date and, when `finish_by` is given, also ends on or before it. `prev` is the
    roadmap being replaced: the solver then moves as little as it can."""
    if mode not in ("full", "compress"):
        raise ValueError(f"unknown mode: {mode}")
    kb = graph.kb
    goal = profile["goal"]
    variant = kb.variants[goal["variant_id"]]
    hard = hard_date or date.fromisoformat(goal["hard_date"])

    mastery = translate(graph, profile, events)
    state = state_of(graph, profile, mastery)
    kb_view, state_view = repair_view(kb, state, mastery)
    items, edges = goal_items(kb_view, variant, state_view, covered_now(kb, profile, today))
    cal = Calendar(kb, profile, state, today, hard, extra_minutes)

    def run() -> tuple[Work, dict]:
        if quizzes:
            work = build_work(graph, variant, items, edges, state, mastery)
        else:
            work = build_work(graph.__class__(kb), variant, items, edges, state, mastery)  # an empty bank places no quiz
        return work, place(cal, state, work.entries)

    def over(s: dict) -> int:
        """Minutes that break the target: past the hard date (buffer included) or past finish_by."""
        late = 0
        if finish_by is not None:
            limit = finish_by.isoformat()
            late = sum(e["minutes"] for day in s["days"] if day["date"] > limit for e in day["entries"] if e["kind"] != "semester")
        return s["summary"]["shortfall_minutes"] + late

    def module_minutes(work: Work) -> int:
        return sum(e["minutes"] for e in work.entries if is_module_entry(e))

    note = None
    work, sched = run()
    if mode == "compress" and over(sched) > 0:
        from recmodel.compress import select  # imported here so a full build never loads it

        budget = module_minutes(work) - over(sched)
        forced: set[str] = set()  # dropped for good, so weights only ever go down and this settles
        for _ in range(400):
            forms = select(items, edges, budget, kb.policy, forced)
            if forms is None:
                forms = {it.module_id: "full" if it.cls == "MUST" else "dropped" for it in items}
            alive = {mid for mid, form in forms.items() if form != "dropped"}
            # a module that is only there as a prerequisite goes when nothing left needs it
            idle = {
                it.module_id
                for it in items
                if it.kind == "prerequisite" and it.module_id in alive and not any(d in alive for p, d in edges if p == it.module_id)
            }
            if reweigh(items, edges, kb.policy, alive - idle) or idle:
                forced |= (set(forms) - alive) | idle
                continue
            for it in items:
                it.form = forms[it.module_id]
            work, sched = run()
            if all(it.form != "one_shot" and (it.cls == "MUST" or it.form == "dropped") for it in items):
                if over(sched) > 0:
                    target = f"by {finish_by.isoformat()}" if finish_by is not None else "before the hard date"
                    note = f"MUST modules alone do not fit {target}"
                break
            if over(sched) == 0:
                break
            budget = min(budget, module_minutes(work)) - max(5, over(sched))
        else:
            raise RuntimeError("compress did not settle")
    fits = sched["fits"] and over(sched) == 0

    # the week for each entry
    settings = graph.v2["solver"]
    want = settings["enabled"] if use_solver is None else use_solver
    solver = {"used": False, "proven": False, "encoding": None, "finish_week": None, "stages": [], "weeks": {}, "why_not": None}
    order = list(range(len(work.entries)))
    if not want:
        solver["why_not"] = "the solver is switched off"
    elif not fits:
        solver["why_not"] = "the work does not fit, so there is no week to choose"
    elif not work.entries:
        solver["why_not"] = "there is no work to place"
    else:
        finish_week = cal.week_of(date.fromisoformat(sched["summary"]["finish_date"]))
        previous = _previous_weeks(work, prev, today) if prev is not None else None
        packed = [min(finish_week, cal.week_of(date.fromisoformat(sched["first_day"][i]))) for i in range(len(work.entries))]
        result = assign_weeks(work, cal.week_capacity(), finish_week, previous, settings, graph.v2["quiz"]["max_gap_weeks"], packed)
        solver.update(finish_week=finish_week, stages=result["stages"], why_not=result["why_not"])
        if result["weeks"] is not None:
            weeks = result["weeks"]
            by_week = sorted(range(len(work.entries)), key=lambda i: (weeks[i], i))
            release = {n: cal.week_start(weeks[i]) for n, i in enumerate(by_week) if weeks[i] > 0}
            solved = place(cal, state, [work.entries[i] for i in by_week], release)
            # the week model allows one entry to run over a week's end, so judge the result on the days
            reason = None
            if not (solved["fits"] and over(solved) == 0):
                reason = "the weeks chosen did not fit day by day"
            elif solved["summary"]["finish_date"] > sched["summary"]["finish_date"]:
                reason = f"the weeks chosen finish on {solved['summary']['finish_date']}, later than packing from today ({sched['summary']['finish_date']})"
            elif prev is not None:
                moved_solver, moved_packed = movement(prev, *_starts(solved), today), movement(prev, *_starts(sched), today)
                solver["movement"] = {"solver": moved_solver, "packed": moved_packed}
                if moved_solver >= moved_packed:
                    reason = f"packing from today moves the work no more ({moved_packed} weeks in total against {moved_solver})"
            if reason is None:
                sched, order = solved, by_week
                solver.update(used=True, proven=result["proven"], encoding=result["encoding"])
                for i, entry in enumerate(work.entries):
                    for key in [entry["quiz_id"]] if "quiz_id" in entry else work.modules[i]:
                        solver["weeks"][key] = weeks[i]
            else:
                solver["why_not"] = reason + ", so v1's placer was used"

    cuts = [
        {
            "module_id": it.module_id,
            "title": it.title,
            "action": "shortened" if it.form == "one_shot" else "dropped",
            "class": it.cls,
            "weight": it.weight / 100,
            "minutes_before": it.minutes,
            "minutes_after": it.one_shot_minutes if it.form == "one_shot" else 0,
        }
        for it in items
        if it.form != "full"
    ]
    first_last: dict[str, list[str]] = {}
    quiz_day: dict[str, str] = {}
    for day in sched["days"]:
        for e in day["entries"]:
            if "quiz_id" in e:
                quiz_day.setdefault(e["quiz_id"], day["date"])
                continue
            for mid in e.get("modules", [e["module_id"]] if "module_id" in e else []):
                first_last.setdefault(mid, [day["date"], day["date"]])[1] = day["date"]
    modules = {
        it.module_id: {
            "form": it.form,
            "minutes": it.one_shot_minutes if it.form == "one_shot" else it.minutes,
            "class": it.cls,
            "weight": it.weight / 100,
            "kind": it.kind,
            "reason": it.reason,
            "first_day": first_last.get(it.module_id, [None, None])[0],
            "last_day": first_last.get(it.module_id, [None, None])[1],
        }
        for it in items
        if it.form != "dropped"
    }
    quiz_list = {}
    for i in order:
        e = work.entries[i]
        if "quiz_id" not in e:
            continue
        quiz_list[e["quiz_id"]] = {
            "kind": e["quiz_id"].split(":", 1)[0],
            "title": e["title"],
            "topic_id": e.get("topic_id"),
            "skill_id": e.get("skill_id"),
            "level": e.get("level"),
            "questions": e["questions"],
            "minutes": e["minutes"],
            "day": quiz_day.get(e["quiz_id"]),
            "tests": sorted(mid for t in work.sources.get(i, []) for mid in work.modules.get(t, [])),
        }

    summary = dict(sched["summary"], pace=state.pace / 1000, spread=state.spread / 1000, extra_minutes_per_day=extra_minutes)
    summary["quiz_minutes"] = sum(q["minutes"] for q in quiz_list.values())
    plan = {
        "engine": "recmodel2",
        "version": version,
        "mode": mode,
        "student_id": profile.get("student_id"),
        "variant_id": variant.variant_id,
        "today": today.isoformat(),
        "hard_date": hard.isoformat(),
        "finish_by": finish_by.isoformat() if finish_by is not None else None,
        "status": "fits" if fits else "does_not_fit",
        "note": note,
        "summary": summary,
        "days": sched["days"],
        "modules": modules,
        "quizzes": quiz_list,
        "cuts": cuts,
        "unplaced": sched["unplaced"],
        "semester_shortfall": sched["semester_shortfall"],
        "rule_checks": credit_checks(kb, profile, today),
        "mastery": mastery.summary(),
        "solver": solver,
        "graph": graph.content_hash[:16],
    }
    plan["fingerprint"] = fingerprint(plan)
    return plan
