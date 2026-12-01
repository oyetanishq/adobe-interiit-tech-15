""""A lighter day, please" (strategy B13): a preview that moves today's optional work later.

Optional means not a MUST module and not course self-study. The roadmap is rebuilt from today as usual (so it is
judged against today's progress), then today's optional entries move to after the last remaining goal work,
together with every later module that depends on them (a module never comes before its prerequisite), keeping
their order and their parts. An optional entry that a MUST module depends on stays (it is needed), and so does one
whose dependents include a MUST module. Each moved entry goes whole into the first day after the kept work with
room for it, up to the goal date.

The result is stored as a proposal like every other roadmap change (tools.store_proposal): the verifier checks it,
and nothing changes until the student accepts the preview. If it no longer leaves the safety buffer before the goal
date, the proposal is stored as not possible, with the reason.
"""

from __future__ import annotations

import copy
from datetime import date, timedelta
from typing import Any

TOOL = "lighter_day"


def _ids(e: dict[str, Any]) -> list[str]:
    if e["kind"] == "extra":
        return [e["task_id"]]
    return list(e.get("modules") or ([e["module_id"]] if e.get("module_id") else []))


def optional(e: dict[str, Any]) -> bool:
    return e["kind"] != "semester" and e.get("class") != "MUST"


def defer(plan: dict[str, Any], today: date, dependents: dict[str, list[str]], capacity: Any) -> tuple[dict[str, Any], list[dict[str, Any]]] | None:
    """Move today's optional entries (and the later work that depends on them) after the rest of the goal work.

    `dependents`: module id -> the module ids that need it. `capacity(d)` gives a day the plan has no entry for
    (roadmap/daycap.day_info: its kind and minutes). Returns (new plan, moved entries), or None when there is nothing to move or no room."""
    t = today.isoformat()
    days = copy.deepcopy(plan["days"])
    first = next((d for d in days if d["date"] == t), None)
    if first is None:
        return None
    musts = {i for d in days for e in d["entries"] if e["kind"] != "semester" and e.get("class") == "MUST" for i in _ids(e)}

    def closure(seed: set[str]) -> set[str]:
        out, todo = set(seed), list(seed)
        while todo:
            for dep in dependents.get(todo.pop(), []):
                if dep not in out:
                    out.add(dep)
                    todo.append(dep)
        return out

    move: set[str] = set()
    for e in first["entries"]:
        if not optional(e):
            continue
        group = closure(set(_ids(e)))
        if group & musts:
            continue  # needed by must-have work: it stays
        move |= group
    if not move:
        return None
    moved: list[dict[str, Any]] = []
    for d in days:
        keep = []
        for e in d["entries"]:
            (moved if e["kind"] != "semester" and set(_ids(e)) & move else keep).append(e)
        d["entries"] = keep
    used = {d["date"]: sum(e["minutes"] for e in d["entries"] if e["kind"] != "semester") for d in days}
    goal_days = [d["date"] for d in days if any(e["kind"] != "semester" for e in d["entries"])]
    start = max([*goal_days, (today + timedelta(days=1)).isoformat()])
    if start == t:
        start = (today + timedelta(days=1)).isoformat()
    hard = date.fromisoformat(plan["hard_date"])
    by_date = {d["date"]: d for d in days}
    cur = date.fromisoformat(start)
    for e in moved:
        while cur <= hard:
            key = cur.isoformat()
            day = by_date.get(key)
            info = None if day else capacity(cur)
            cap = day["minutes"]["goal"] if day else info.goal
            if cap - used.get(key, 0) >= e["minutes"]:
                if day is None:
                    day = {"date": key, "kind": info.kind, "minutes": {"available": info.base, "semester": info.semester, "goal": info.goal}, "entries": []}
                    by_date[key] = day
                day["entries"].append(e)
                used[key] = used.get(key, 0) + e["minutes"]
                break
            cur += timedelta(days=1)
        else:
            return None  # no room before the goal date
    out_days = [d for d in sorted(by_date.values(), key=lambda d: d["date"]) if d["entries"]]
    new = {**copy.deepcopy(plan), "days": out_days}
    first_last: dict[str, list[str]] = {}
    for d in out_days:
        for e in d["entries"]:
            if e["kind"] == "semester":
                continue
            for i in _ids(e):
                first_last.setdefault(i, [d["date"], d["date"]])[1] = d["date"]
    for mid, info in new.get("modules", {}).items():
        if mid in first_last:
            info["first_day"], info["last_day"] = first_last[mid]
    for tid, info in (new.get("extra_tasks") or {}).items():
        if tid in first_last:
            info["first_day"], info["last_day"] = first_last[tid]
    finish = max((d["date"] for d in out_days if any(e["kind"] != "semester" for e in d["entries"])), default=None)
    summary = dict(new.get("summary") or {})
    if finish:
        summary["finish_date"] = finish
        slack, d = 0, date.fromisoformat(finish)
        while d <= hard:
            k = d.isoformat()
            cap = by_date[k]["minutes"]["goal"] if k in by_date else capacity(d).goal
            slack += cap - used.get(k, 0)
            d += timedelta(days=1)
        summary["slack_minutes"] = slack
    new["summary"] = summary
    changes = [c for c in plan.get("changes", []) if c.get("module_id") not in move]
    for mid in sorted(move):
        if mid in new.get("modules", {}):
            fl = first_last.get(mid)
            changes.append({"module_id": mid, "title": next((e.get("title") for e in moved if mid in _ids(e)), mid), "change": "moved", "reason": "a lighter day: optional work moved later", "from": None, "to": fl})
    new["changes"] = changes
    new["fingerprint"] = f"{plan.get('fingerprint', '')}:lighter:{t}:{','.join(sorted(move))}"
    return new, moved


def propose(db: Any, uid: int) -> dict[str, Any]:
    """Build and store the lighter-day preview. Raises tools.ToolError when there is nothing optional to move."""
    from api import engine, tools
    from api.roadmap.daycap import day_info
    from api.roadmap.enrol import enrolment
    from api.roadmap.replan import disruption

    cur = engine.current_plan(db, uid)
    if cur is None:
        raise tools.ToolError("no roadmap yet")
    today = engine.today_for(db, uid)
    kb = engine.kb()
    profile = engine.engine_profile(db, uid)
    fresh = engine.build(db, uid)
    extra = fresh["summary"].get("extra_minutes_per_day", 0)
    enrolled = enrolment(kb, profile, today)
    out = defer(fresh, today, {m: list(v) for m, v in kb.dependents.items()}, lambda d: day_info(kb, profile, d, extra, enrolled))
    if out is None:
        raise tools.ToolError("today has no optional work that can move: what is left is must-have or course work")
    plan, moved = out
    plan["disruption"] = disruption(cur["plan"], plan, today)
    titles = list(dict.fromkeys(e.get("title") or ", ".join(e.get("titles") or []) for e in moved))
    to = sorted({d["date"] for d in plan["days"] for e in d["entries"] if e in moved})
    ids = {i for e in moved for i in _ids(e)}
    freed = sum(e["minutes"] for d in fresh["days"] if d["date"] == today.isoformat() for e in d["entries"] if e["kind"] != "semester" and set(_ids(e)) & ids)
    tools.supersede(db, uid, [TOOL])
    head = f"“{titles[0]}”" + (f" and {len(titles) - 1} more" if len(titles) > 1 else "")
    label = f"A lighter day: {head} move{'s' if len(titles) == 1 else ''} to {date.fromisoformat(to[0]).strftime('%-d %b') if to else 'later'} or later, {freed} min freed today"
    stored = tools.store_proposal(
        db, uid, cur, {"tool": TOOL, "args": {"date": today.isoformat()}, "overrides": {}}, label, plan,
        {"moved": titles[:12], "freed_today": freed, "first": to[0] if to else None},
    )
    return {**stored, "proposal_id": stored["id"]}
