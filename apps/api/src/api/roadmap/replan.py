"""Replan: what was missed, the two choices (shift, compress) with their cost, and what changed."""

from __future__ import annotations

from datetime import date, timedelta

from .build import build_plan
from .kb import KB
from .state import State, build_state


def missed(prev: dict, state: State, today: date) -> list[dict]:
    """Work the previous roadmap placed before today that is still not finished."""
    seen: dict[str, dict] = {}
    for day in prev["days"]:
        if day["date"] >= today.isoformat():
            break
        for e in day["entries"]:
            if e["kind"] == "semester":
                ids = [e["unit_id"]] if "unit_id" in e else []
            elif e["kind"] == "extra":
                ids = [e["task_id"]]
            else:
                ids = e.get("modules") or [e["module_id"]]
            for ident in ids:
                if ident in state.finished_at or ident in state.claimed or ident in seen:
                    continue
                seen[ident] = {"id": ident, "kind": e["kind"], "planned_for": day["date"]}
    return list(seen.values())


def diff(kb: KB, prev: dict, new: dict, state: State) -> list[dict]:
    """One line per goal module whose place in the roadmap changed, with the reason."""
    before, after = prev["modules"], new["modules"]
    cut = {c["module_id"]: c for c in new["cuts"]}
    changes = []
    for mid in sorted(set(before) | set(after) | set(cut)):
        a, b = before.get(mid), after.get(mid)
        module = kb.modules[mid]
        if a is not None and b is None:
            if mid in state.finished_at:
                continue  # finished work is not a change
            if mid in state.claimed:
                change, reason = "skipped", "the student says they already know it"
            elif mid in cut:
                c = cut[mid]
                change, reason = "dropped", f"{c['class']} at weight {c['weight']:.2f}: least lost for the hours it frees"
            elif a["kind"] == "prerequisite":
                change, reason = "skipped", "nothing left in the roadmap needs it"
            else:
                change, reason = "skipped", f"{module.topic_id} is now shown at level {state.level(module.topic_id)}"
        elif a is None and b is not None:
            change = "added"
            reason = b["reason"] or (
                f"weak score on {module.topic_id}" if module.topic_id in state.weak else "now needed for the goal"
            )
        elif a is None and b is None:
            continue  # cut in both roadmaps
        elif a["form"] != b["form"]:
            if b["form"] == "one_shot":
                c = cut[mid]
                change, reason = "shortened", f"{c['class']} at weight {c['weight']:.2f}: {c['minutes_before']} to {c['minutes_after']} min"
            else:
                change, reason = "restored", "there is room for the full module again"
        elif a["minutes"] != b["minutes"]:
            change, reason = "retimed", f"pace is now {new['summary']['pace']:.2f}"
        elif (a["first_day"], a["last_day"]) != (b["first_day"], b["last_day"]):
            change, reason = "moved", "the roadmap was rebuilt from today"
        else:
            continue
        changes.append(
            {
                "module_id": mid,
                "title": module.title,
                "change": change,
                "reason": reason,
                "from": a and [a["first_day"], a["last_day"]],
                "to": b and [b["first_day"], b["last_day"]],
            }
        )
    return changes


def fit_options(kb: KB, profile: dict, events: list[dict], today: date) -> dict:
    """What would make the full goal fit: more minutes per day, or a later date."""
    policy = kb.policy
    hard = date.fromisoformat(profile["goal"]["hard_date"])

    def fits(extra: int = 0, later: int = 0) -> bool:
        plan = build_plan(kb, profile, events, today, extra_minutes=extra, hard_date=hard + timedelta(days=later))
        return plan["status"] == "fits"

    def smallest(limit: int, step: int, test) -> int | None:
        if not test(limit):
            return None
        lo, hi = 0, limit // step
        while lo < hi:
            mid = (lo + hi) // 2
            if test(mid * step):
                hi = mid
            else:
                lo = mid + 1
        return lo * step

    extra = smallest(policy["max_extra_minutes_per_day"], 15, lambda k: fits(extra=k))
    later = smallest(policy["max_extra_days"], 1, lambda k: fits(later=k))
    return {
        "more_minutes_per_day": extra,
        "later_date": (hard + timedelta(days=later)).isoformat() if later is not None else None,
    }


def replan(kb: KB, profile: dict, events: list[dict], today: date, prev: dict) -> dict:
    """Both choices, each a complete roadmap with its change list. The student picks one;
    nothing replaces the previous roadmap until they do."""
    state = build_state(kb, profile, events)
    version = prev["version"] + 1
    prev_finish = prev["summary"].get("finish_date")

    shift = build_plan(kb, profile, events, today, mode="full", version=version)
    shift["changes"] = diff(kb, prev, shift, state)

    keeps_date = False
    compress = None
    if prev_finish is not None and prev["status"] == "fits" and prev_finish >= today.isoformat():
        compress = build_plan(kb, profile, events, today, mode="compress", version=version, finish_by=date.fromisoformat(prev_finish))
        keeps_date = compress["status"] == "fits"
    if compress is None or compress["status"] != "fits":
        compress = build_plan(kb, profile, events, today, mode="compress", version=version)
    compress["changes"] = diff(kb, prev, compress, state)

    shift_ok = shift["status"] == "fits"
    compress_ok = compress["status"] == "fits"
    out = {
        "today": today.isoformat(),
        "previous_version": prev["version"],
        "missed": missed(prev, state, today),
        "shift": {
            "offered": shift_ok,
            "finish_date": shift["summary"]["finish_date"],
            "why_not": None if shift_ok else f"it would need {shift['summary']['shortfall_minutes']} more minutes before {shift['hard_date']}",
            "plan": shift,
        },
        "compress": {
            "offered": compress_ok,
            "finish_date": compress["summary"]["finish_date"],
            "keeps_previous_finish_date": keeps_date,
            "shortened": sum(1 for c in compress["cuts"] if c["action"] == "shortened"),
            "dropped": sum(1 for c in compress["cuts"] if c["action"] == "dropped"),
            "why_not": None if compress_ok else compress["note"],
            "plan": compress,
        },
        "other_options": None,
    }
    if not shift_ok:
        out["other_options"] = fit_options(kb, profile, events, today)
    return out
