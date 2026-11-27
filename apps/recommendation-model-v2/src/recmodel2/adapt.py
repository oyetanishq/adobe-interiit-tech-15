"""Adapt the roadmap after quizzes, missed work or a change of pace.

Like v1's replan, nothing replaces the current roadmap here. `adapt` returns what the new quiz
results mean, and two complete proposals (shift, compress), each with a list of what changed and
why. The student accepts one, and only then does the caller store it as the next version.

A change is one of v1's words (added, skipped, dropped, shortened, restored, retimed, moved) or,
new here, `shifted`: the work is on other days but in the same week. `moved` is kept for work that
went to another week, which is what the solver keeps to a minimum.
"""

from __future__ import annotations

from datetime import date, timedelta

from recmodel.replan import diff as v1_diff
from recmodel.replan import missed as v1_missed

from .graph import Graph
from .mastery import Mastery, state_of, translate
from .plan import build_plan, v1_view


def outcome_effect(record: dict, mastery: Mastery) -> str:
    topic, level = record["topic_id"], record["level"]
    if record["outcome"] == "mastered":
        return f"{topic} counts as shown at level {level}; modules at or below it that are not done are skipped"
    if record["outcome"] == "weak":
        repair = mastery.repairs.get(topic) or {}
        if record.get("repair") == "review":
            names = ", ".join(repair.get("review", [])) or "its prerequisite"
            return f"review of {names} goes back before {topic}, then practice questions"
        return f"practice questions on {topic} are added"
    if record["outcome"] == "flagged":
        return f"{topic} was weak again after its repairs: flagged for a person, no further repair"
    return "no change; the skill's mixed quiz asks about it again"


def missed(prev: dict, graph: Graph, profile: dict, mastery: Mastery, today: date) -> list[dict]:
    """Work the previous roadmap placed before today that is still not done."""
    state = state_of(graph, profile, mastery)
    out = v1_missed(v1_view(prev), state, today)
    for quiz_id, q in sorted((prev.get("quizzes") or {}).items()):
        if q.get("day") and q["day"] < today.isoformat() and quiz_id not in mastery.finished:
            out.append({"id": quiz_id, "kind": q["kind"], "planned_for": q["day"]})
    return out


def changes(graph: Graph, profile: dict, mastery: Mastery, prev: dict, new: dict, missed_count: int) -> list[dict]:
    """One line per module or quiz whose place changed, with the reason."""
    kb = graph.kb
    state = state_of(graph, profile, mastery)
    out = v1_diff(kb, prev, new, state)

    added = sum(1 for c in out if c["change"] == "added")
    removed = sum(1 for c in out if c["change"] in ("skipped", "dropped", "shortened"))
    before_pace, after_pace = prev["summary"].get("pace"), new["summary"].get("pace")
    if before_pace != after_pace:
        cause = f"pace is now {after_pace:.2f}"
    elif missed_count:
        cause = f"{missed_count} missed item{'s' if missed_count != 1 else ''} placed again first"
    elif added:
        cause = "work was added before it"
    elif removed:
        cause = "earlier work was skipped or cut"
    else:
        cause = "the roadmap was rebuilt from today"
    start = date.fromisoformat(new["today"])

    def week(day: str) -> int:
        return max(0, (date.fromisoformat(day) - start).days // 7)

    for c in out:
        if c["change"] == "moved" and c["from"] and c["to"]:
            days = (date.fromisoformat(c["to"][0]) - date.fromisoformat(c["from"][0])).days
            c["reason"] = f"{abs(days)} day{'s' if abs(days) != 1 else ''} {'later' if days > 0 else 'earlier'}: {cause}" if days else cause
            if week(c["from"][0]) == week(c["to"][0]):
                c["change"] = "shifted"  # other days, same week

    old_q, new_q = prev.get("quizzes") or {}, new.get("quizzes") or {}
    for quiz_id in sorted(set(old_q) | set(new_q)):
        a, b = old_q.get(quiz_id), new_q.get(quiz_id)
        if a is not None and b is None:
            if quiz_id in mastery.finished:
                continue  # a taken quiz is not a change
            topic, level = a.get("topic_id"), a.get("level")
            if topic and level and state.level(topic) >= level:
                reason = f"{topic} is already shown at level {state.level(topic)}"
            else:
                reason = "the work it tested is no longer in the roadmap"
            out.append({"quiz_id": quiz_id, "title": a["title"], "change": "removed", "reason": reason, "from": a.get("day"), "to": None})
        elif a is None and b is not None:
            if b["kind"] == "practice":
                reason = f"weak quiz result on {b['topic_id']}"
            elif b["kind"] == "check":
                reason = "the student says they already know this: the check decides"
            else:
                reason = "the work it tests is now in the roadmap"
            out.append({"quiz_id": quiz_id, "title": b["title"], "change": "added", "reason": reason, "from": None, "to": b.get("day")})
        elif a.get("day") != b.get("day"):
            same_week = bool(a.get("day") and b.get("day")) and week(a["day"]) == week(b["day"])
            out.append({"quiz_id": quiz_id, "title": b["title"], "change": "shifted" if same_week else "moved", "reason": "it follows the work it tests", "from": a.get("day"), "to": b.get("day")})
    return out


def fit_options(graph: Graph, profile: dict, events: list[dict], today: date) -> dict:
    """What would make the full goal fit: more minutes per day, or a later date."""
    policy = graph.kb.policy
    hard = date.fromisoformat(profile["goal"]["hard_date"])

    def fits(extra: int = 0, later: int = 0) -> bool:
        plan = build_plan(graph, profile, events, today, extra_minutes=extra, hard_date=hard + timedelta(days=later), use_solver=False)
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
    return {"more_minutes_per_day": extra, "later_date": (hard + timedelta(days=later)).isoformat() if later is not None else None}


def adapt(graph: Graph, profile: dict, events: list[dict], today: date, prev: dict, use_solver: bool | None = None) -> dict:
    """Both proposals, each a complete roadmap with its change list."""
    mastery = translate(graph, profile, events)
    version = prev["version"] + 1
    prev_finish = prev["summary"].get("finish_date")
    since = prev["today"]
    outcomes = [dict(r, effect=outcome_effect(r, mastery)) for r in mastery.outcomes if r["at"] >= since]
    late = missed(prev, graph, profile, mastery, today)

    shift = build_plan(graph, profile, events, today, mode="full", version=version, prev=prev, use_solver=use_solver)
    shift["changes"] = changes(graph, profile, mastery, prev, shift, len(late))

    keeps_date = False
    compress = None
    if prev_finish is not None and prev["status"] == "fits" and prev_finish >= today.isoformat():
        compress = build_plan(graph, profile, events, today, mode="compress", version=version, prev=prev, finish_by=date.fromisoformat(prev_finish), use_solver=use_solver)
        keeps_date = compress["status"] == "fits"
    if compress is None or compress["status"] != "fits":
        compress = build_plan(graph, profile, events, today, mode="compress", version=version, prev=prev, use_solver=use_solver)
    compress["changes"] = changes(graph, profile, mastery, prev, compress, len(late))

    def tally(plan: dict) -> dict:
        counts: dict[str, int] = {}
        for c in plan["changes"]:
            counts[c["change"]] = counts.get(c["change"], 0) + 1
        return dict(sorted(counts.items()))

    shift_ok = shift["status"] == "fits"
    compress_ok = compress["status"] == "fits"
    out = {
        "today": today.isoformat(),
        "previous_version": prev["version"],
        "outcomes": outcomes,
        "flagged": sorted(mastery.flagged),
        "missed": late,
        "shift": {
            "offered": shift_ok,
            "finish_date": shift["summary"]["finish_date"],
            "why_not": None if shift_ok else f"it would need {shift['summary']['shortfall_minutes']} more minutes before {shift['hard_date']}",
            "change_counts": tally(shift),
            "plan": shift,
        },
        "compress": {
            "offered": compress_ok,
            "finish_date": compress["summary"]["finish_date"],
            "keeps_previous_finish_date": keeps_date,
            "shortened": sum(1 for c in compress["cuts"] if c["action"] == "shortened"),
            "dropped": sum(1 for c in compress["cuts"] if c["action"] == "dropped"),
            "why_not": None if compress_ok else compress["note"],
            "change_counts": tally(compress),
            "plan": compress,
        },
        "other_options": None,
    }
    if not shift_ok:
        out["other_options"] = fit_options(graph, profile, events, today)
    return out


def accept(proposals: dict, choice: str) -> dict:
    """The roadmap the student chose. Storing it as the next version is the caller's job."""
    if choice not in ("shift", "compress"):
        raise ValueError(f"unknown choice: {choice}")
    option = proposals[choice]
    if not option["offered"]:
        raise ValueError(f"{choice} is not offered: {option['why_not']}")
    return option["plan"]
