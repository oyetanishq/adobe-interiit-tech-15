"""Choose the week each piece of work is released in, with CP-SAT.

The decision is KnowPlan's course-in-term variable, at the scale of a week: which week an entry
goes in. Objectives are solved one at a time, and each is fixed at its proven best before the next
(KnowPlan's ladder):

    finish week        given: the earliest possible, which is where packing the work from today ends
    least movement     on a replan, entries stay as near as they can to the week they were in:
                       the weeks each entry moved, summed over the entries, is as small as possible
    priority order     among equal answers, work that comes first in study order goes in the earliest week

On a first build there is no earlier roadmap to stay close to, so the study order is kept and the
only choice is where each week ends.

Rules that always hold: an entry never comes before what it depends on, a quiz sits within a set
number of weeks of the work it tests, the work released up to any week fits in the minutes up to
that week (allowing one entry to run over), and everything is done by the end of the finish week.

The model is written in two encodings: "step" (one boolean per entry and week: released by this
week), which is the default, and "assign" (released in this week). The policy can list both; the
second is then tried when the first proves nothing.

The budget is CP-SAT's deterministic time, not seconds, so the same inputs give the same answer on
any machine. When an objective is not proven optimal inside it, the best answer found is kept and
the roadmap says so: it still obeys every rule, but "least movement" is then only as good as was
found. KnowPlan does the same and counts such a plan as uncertified.

The week model is an approximation of the days: it lets one entry run over the end of a week.
So the caller (plan.py) fills the days for the solver's answer and for plain packing, measures how
far the work really moved in each, and keeps the solver's answer only when it is no later and
really moves less.
"""

from __future__ import annotations

from ortools.sat.python import cp_model

from .quizplan import Work


def _build(encoding: str, work: Work, caps: list[int], weeks: int, known: dict[int, int], max_gap_weeks: int, start: list[int] | None):
    """The model in one encoding. Returns the model, the objectives in order, a function that reads
    the chosen week of an entry from a solved model, and a function that seeds the search with an answer."""
    count = len(work.entries)
    minutes = [e["minutes"] for e in work.entries]
    overhang = max(minutes)
    last = weeks - 1
    model = cp_model.CpModel()

    if encoding == "step":
        by = [[model.NewBoolVar(f"by_{e}_{w}") for w in range(last)] for e in range(count)]
        for e in range(count):
            for w in range(last - 1):
                model.AddImplication(by[e][w], by[e][w + 1])

        def released(e: int, w: int):  # 1 when entry e is released in week w or earlier
            return 1 if w >= last else by[e][w]

        def distance(e: int, was: int):  # weeks between the entry's week and the week it was in
            return sum(by[e][w] for w in range(min(was, last))) + sum(1 - by[e][w] for w in range(was, last))

        week = [sum(1 - by[e][w] for w in range(last)) for e in range(count)]

        def before(i: int, j: int) -> None:
            for w in range(last):
                model.AddImplication(by[j][w], by[i][w])

        def value(solver: cp_model.CpSolver, e: int) -> int:
            return sum(1 - solver.Value(by[e][w]) for w in range(last))

        def hint(answer: list[int]) -> None:
            model.ClearHints()
            for e in range(count):
                for w in range(last):
                    model.AddHint(by[e][w], 1 if answer[e] <= w else 0)
    else:
        x = [[model.NewBoolVar(f"x_{e}_{w}") for w in range(weeks)] for e in range(count)]
        for e in range(count):
            model.AddExactlyOne(x[e])

        def released(e: int, w: int):
            return sum(x[e][v] for v in range(min(w, last) + 1))

        def distance(e: int, was: int):
            return sum(abs(w - was) * x[e][w] for w in range(weeks) if w != was)

        week = [sum(w * x[e][w] for w in range(1, weeks)) for e in range(count)]

        def before(i: int, j: int) -> None:
            model.Add(week[i] <= week[j])

        def value(solver: cp_model.CpSolver, e: int) -> int:
            return next(w for w in range(weeks) if solver.Value(x[e][w]))

        def hint(answer: list[int]) -> None:
            model.ClearHints()
            for e in range(count):
                for w in range(weeks):
                    model.AddHint(x[e][w], 1 if answer[e] == w else 0)

    if start is not None:
        hint(start)

    for e in work.pinned:
        model.Add(released(e, 0) == 1)
    for i, j in work.before:
        before(i, j)
    for quiz, tested in work.sources.items():
        for w in range(last - max_gap_weeks):
            # once everything it tests is released, the quiz follows within the gap
            model.Add(released(quiz, w + max_gap_weeks) >= sum(released(t, w) for t in tested) - (len(tested) - 1))

    cumulative = 0
    for w in range(last):
        cumulative += caps[w]
        # what is released by the end of week w can be done by then, bar one entry running over
        model.Add(sum(minutes[e] * released(e, w) for e in range(count)) <= cumulative + overhang)
    remaining = sum(caps[:weeks])
    for k in range(1, weeks):
        remaining -= caps[k - 1]
        # what is released from week k on fits in the weeks that are left
        model.Add(sum(minutes[e] * (1 - released(e, k - 1)) for e in range(count)) <= remaining)

    objectives: list[tuple[str, object]] = []
    if known:
        # how many weeks each entry sits from where it was, summed over the entries
        objectives.append(("least movement", sum(distance(e, w) for e, w in sorted(known.items()))))
    else:
        # nothing to stay close to: keep the study order, so the only choice is where each week ends
        for e in range(count - 1):
            before(e, e + 1)
    objectives.append(("priority order", sum((count - e) * week[e] for e in range(count))))
    return model, objectives, value, hint


def assign_weeks(
    work: Work, caps: list[int], finish_week: int, prev_week: dict[int, int] | None, solver_policy: dict, max_gap_weeks: int, start: list[int] | None = None
) -> dict:
    """`caps` is the goal minutes of each week from today. `prev_week` gives, for entries that were in the
    previous roadmap, the week they were in. `start` is a known workable answer (the week each entry
    lands in when the work is simply packed from today); the search begins from it.

    Returns the week per entry and whether every objective was proven optimal. When an objective is
    not proven inside the budget, the best answer found is kept, the objective is fixed at that value
    and the next one is solved: the roadmap is then marked not proven, with the value found and the
    best value that is still possible. `weeks` is None only when no answer was found at all."""
    count, weeks = len(work.entries), finish_week + 1
    if count == 0:
        return {"weeks": [], "proven": True, "encoding": None, "stages": [], "why_not": None}
    known = {e: w for e, w in (prev_week or {}).items() if 0 <= w < weeks}

    best: dict | None = None
    for encoding in solver_policy.get("encodings") or ("step",):
        model, objectives, value, hint = _build(encoding, work, caps, weeks, known, max_gap_weeks, start)
        stages: list[dict] = []
        chosen: list[int] | None = None
        for name, expression in objectives:
            model.Minimize(expression)
            solver = cp_model.CpSolver()
            # one worker, a fixed seed and a machine-independent budget: the answer never depends on timing
            solver.parameters.num_workers = 1
            solver.parameters.random_seed = 1
            solver.parameters.max_deterministic_time = float(solver_policy["deterministic_time"])
            solver.parameters.max_time_in_seconds = float(solver_policy["wall_seconds"])
            for parameter, setting in (solver_policy.get("parameters") or {}).items():
                setattr(solver.parameters, parameter, setting)
            status = solver.Solve(model)
            if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
                stages.append({"objective": name, "status": solver.StatusName(status)})
                break
            found = round(solver.ObjectiveValue())
            stage = {"objective": name, "status": solver.StatusName(status), "value": found}
            if status == cp_model.FEASIBLE:
                stage["at_best"] = round(solver.BestObjectiveBound())  # no answer can be below this
            stages.append(stage)
            chosen = [value(solver, e) for e in range(count)]
            model.Add(expression == found)
            hint(chosen)  # the next objective starts from this answer
        proven = chosen is not None and len(stages) == len(objectives) and all(s["status"] == "OPTIMAL" for s in stages)
        result = {"weeks": chosen, "proven": proven, "encoding": encoding, "stages": stages, "why_not": None}
        if proven:
            return result
        if best is None or (best["weeks"] is None and chosen is not None):
            best = result
    unproven = [s["objective"] for s in best["stages"] if s["status"] != "OPTIMAL"]
    if best["weeks"] is None:
        best["why_not"] = f"no answer was found for '{unproven[0]}' inside the budget"
    else:
        best["why_not"] = "not proven optimal inside the budget: " + ", ".join(f"'{name}'" for name in unproven)
    return best
