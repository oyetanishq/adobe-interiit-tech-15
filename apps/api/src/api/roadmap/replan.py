"""Replan: what was missed, the two choices (shift, compress) with their cost, and what changed."""

from __future__ import annotations

from datetime import date, timedelta

from . import tracks
from .build import build_plan
from .kb import KB, Module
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
                if ident in state.finished_at or ident in seen:
                    continue
                seen[ident] = {"id": ident, "kind": e["kind"], "planned_for": day["date"]}
    return list(seen.values())


def _goal_needs(kb: KB, plan: dict, module: Module) -> bool:
    """Does one of the roadmap's goals still ask for this module (its topic, at or below the level the goal needs)?
    A roadmap whose goal the knowledge base no longer knows counts as needing it, so the reason falls back to the
    evidence, as it did before."""
    ids = [plan.get("variant_id"), *(g.get("variant_id") for g in plan.get("goals") or [])]
    variants = [kb.variants.get(i) for i in dict.fromkeys(i for i in ids if i)]
    if not variants or None in variants:
        return True
    topic = kb.topics.get(module.topic_id)
    if topic is None:
        return True
    return any((req := v.required(topic)) is not None and module.level <= req for v in variants)


def _removed_reason(kb: KB, prev: dict, new: dict, module: Module) -> str:
    """Why a module left the roadmap because the goal changed, not because of anything the student showed."""
    old_id, new_id = prev.get("variant_id"), new.get("variant_id")
    if new_id and tracks.is_domain_goal(new_id):
        new = tracks.spec(new_id)
        if module.topic_id in new.drop:
            return "the student took this topic out of the goal"
        if old_id and tracks.is_domain_goal(old_id) and tracks.spec(old_id).domain == new.domain:
            old = tracks.spec(old_id)
            taken_out = set(new.drop) - set(old.drop)
            if taken_out and module.topic_id in tracks.closure(kb, taken_out):
                return "only a topic the student took out needed it"
            if old.goal == new.goal and set(old.tracks) - set(new.tracks):
                return "the goal no longer includes it: a track was taken out"
            if old.goal == new.goal and any(new.depth(t) < old.depth(t) for t in new.tracks if t in old.tracks):
                return "the goal no longer includes it: a track now goes less deep"
    if old_id != new_id and new_id in kb.variants:
        return f"not part of the new goal: {kb.variants[new_id].name}"
    return "the goal no longer includes it"


def diff(kb: KB, prev: dict, new: dict, state: State) -> list[dict]:
    """One line per goal module whose place in the roadmap changed, with the reason."""
    before, after = prev["modules"], new["modules"]
    cut = {c["module_id"]: c for c in new["cuts"]}
    changes = []
    for mid in sorted(set(before) | set(after) | set(cut)):
        a, b = before.get(mid), after.get(mid)
        module = kb.modules.get(mid)
        if module is None:
            continue  # the catalogue has since replaced it: nothing to explain to the student
        if a is not None and b is None:
            if mid in state.finished_at:
                continue  # finished work is not a change
            if mid in cut:
                c = cut[mid]
                change, reason = "dropped", f"{c['class']} at weight {c['weight']:.2f}: least lost for the hours it frees"
            elif a["kind"] == "prerequisite":
                change, reason = "skipped", "nothing left in the roadmap needs it"
            elif not _goal_needs(kb, new, module):
                change, reason = "removed", _removed_reason(kb, prev, new, module)
            else:
                change, reason = "skipped", state.why(module.topic_id)
        elif a is None and b is not None:
            change = "added"
            reason = b["reason"] or (state.why(module.topic_id) if module.topic_id in state.topics else "now needed for the goal")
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
            focus = (new.get("focus") or {}).get("topic_id")
            if b.get("focus") and not a.get("focus") and focus:
                # its own kind, so the card lists it (plain moves are only counted there)
                change, reason = "focused", f"moved earlier: you chose to focus on {kb.topics[focus].name}"
            else:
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


HORIZON_DAYS = 14


def disruption(prev: dict, new: dict, today: date) -> dict:
    """How much a new roadmap disturbs the one the student accepted (handoff F-087), over the work they had
    planned for the next 14 days: J = sum of weight x days its start moved, plus 3 x weight for each module
    dropped. Weight is the module's weight in [0, 1]; finished modules don't count. Counting the whole roadmap
    would call every replan "major", since one missed day moves every later module. Bands: minor J <= 2,
    moderate J <= 5, major above."""
    before, after = prev.get("modules", {}), new.get("modules", {})
    weight = {c["module_id"]: c["weight"] for c in new.get("cuts", [])}
    horizon = (today + timedelta(days=HORIZON_DAYS)).isoformat()
    j = 0.0
    for mid, a in before.items():
        if not a.get("first_day") or a["first_day"] > horizon:
            continue
        w = a.get("weight", weight.get(mid, 0.0))
        w = w / 100 if w > 1 else w
        b = after.get(mid)
        if b is None:
            if mid in weight:  # cut by compress, not finished
                j += 3 * w
            continue
        if a.get("first_day") and b.get("first_day"):
            j += w * abs((date.fromisoformat(b["first_day"]) - date.fromisoformat(a["first_day"])).days)
    j = round(j, 2)
    return {"score": j, "band": "minor" if j <= 2 else "moderate" if j <= 5 else "major"}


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
    shift["disruption"] = disruption(prev, shift, today)

    keeps_date = False
    compress = None
    if prev_finish is not None and prev["status"] == "fits" and prev_finish >= today.isoformat():
        compress = build_plan(kb, profile, events, today, mode="compress", version=version, finish_by=date.fromisoformat(prev_finish), previous=prev)
        keeps_date = compress["status"] == "fits"
    if compress is None or compress["status"] != "fits":
        compress = build_plan(kb, profile, events, today, mode="compress", version=version, previous=prev)
    compress["changes"] = diff(kb, prev, compress, state)
    compress["disruption"] = disruption(prev, compress, today)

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
