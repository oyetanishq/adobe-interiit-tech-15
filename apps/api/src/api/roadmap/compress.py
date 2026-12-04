"""Choose which goal modules to shorten or drop so the rest fits in the minutes left.

This is a knapsack with prerequisites (Aslan, Ursavas and Romeijnders, Omega 2023), with one
change: each module can be kept in full, kept as a one-shot, or dropped. It is solved exactly,
one objective after another, each fixed at its proven optimum before the next is solved:

  1. drop as little SHOULD work as possible      (so COULD is cut first)
  2. keep as many weighted SHOULD minutes as possible
  3. drop as little COULD work as possible        (so a module is shortened before it is dropped)
  4. keep as many weighted COULD minutes as possible
  5. among equal answers, keep each module in the form it had in the student's current plan (weighted), so a
     replan changes as little as the student already accepted (handoff F-087, minimal repair)
  6. then cut the modules that come latest in the roadmap

MUST modules are never shortened or dropped, and a prerequisite of a kept module is never dropped.
"""

from __future__ import annotations

from ortools.sat.python import cp_model


def _solve(model: cp_model.CpModel) -> cp_model.CpSolver:
    solver = cp_model.CpSolver()
    # one worker and a fixed seed, so the answer never depends on thread timing
    solver.parameters.num_workers = 1
    solver.parameters.random_seed = 1
    status = solver.Solve(model)
    if status != cp_model.OPTIMAL:
        raise RuntimeError(f"cut selection was not solved to optimality: {solver.StatusName(status)}")
    return solver


def select(
    items,
    edges,
    budget: int,
    policy: dict,
    forced_drop: frozenset[str] | set[str] = frozenset(),
    keep: dict[str, str] | None = None,
) -> dict[str, str] | None:
    """Return module_id -> "full" | "one_shot" | "dropped", or None when MUST alone exceeds the budget.
    Modules in `forced_drop` are dropped whatever else happens. `keep` is the form each module has in the
    current plan; among equally good answers the one that changes fewest of them (by weight) wins."""
    # the student's focus (and what it needs first) is kept in full like MUST: they asked to study it now
    must = [it for it in items if it.cls == "MUST" or it.focus]
    free = [it for it in items if not (it.cls == "MUST" or it.focus)]
    left = budget - sum(it.minutes for it in must)
    if left < 0:
        return None

    model = cp_model.CpModel()
    full, short, drop = {}, {}, {}
    for it in free:
        mid = it.module_id
        full[mid] = model.NewBoolVar(f"full_{mid}")
        drop[mid] = model.NewBoolVar(f"drop_{mid}")
        if it.one_shot_minutes > 0:
            short[mid] = model.NewBoolVar(f"short_{mid}")
            model.AddExactlyOne([full[mid], short[mid], drop[mid]])
        else:
            model.AddExactlyOne([full[mid], drop[mid]])

    def kept_minutes(it):
        mid = it.module_id
        expr = it.minutes * full[mid]
        if mid in short:
            expr += it.one_shot_minutes * short[mid]
        return expr

    model.Add(sum(kept_minutes(it) for it in free) <= left)
    for mid in forced_drop:
        if mid in drop:
            model.Add(drop[mid] == 1)
    for p, d in edges:
        if p in drop and d in drop:
            model.Add(drop[d] >= drop[p])  # a dropped prerequisite takes its dependents with it

    for cls in ("SHOULD", "COULD"):
        group = [it for it in free if it.cls == cls]
        if not group:
            continue
        lost = sum(it.weight * it.minutes * drop[it.module_id] for it in group)
        model.Minimize(lost)
        model.Add(lost == round(_solve(model).ObjectiveValue()))
        kept = sum(it.weight * kept_minutes(it) for it in group)
        model.Maximize(kept)
        model.Add(kept == round(_solve(model).ObjectiveValue()))

    if keep:
        var = {"full": full, "one_shot": short, "dropped": drop}
        same = [it.weight * var[keep[it.module_id]][it.module_id] for it in free if it.module_id in keep and it.module_id in var.get(keep[it.module_id], {})]
        if same:
            model.Maximize(sum(same))
            model.Add(sum(same) == round(_solve(model).ObjectiveValue()))

    position = {it.module_id: i for i, it in enumerate(items)}
    model.Maximize(sum(position[it.module_id] * (1 - full[it.module_id]) for it in free))
    solver = _solve(model)

    forms = {it.module_id: "full" for it in must}
    for it in free:
        mid = it.module_id
        if solver.Value(full[mid]):
            forms[mid] = "full"
        elif mid in short and solver.Value(short[mid]):
            forms[mid] = "one_shot"
        else:
            forms[mid] = "dropped"
    return forms
