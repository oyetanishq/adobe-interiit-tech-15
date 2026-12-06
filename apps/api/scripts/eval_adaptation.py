"""Adaptation Correctness Rate (P2): does the roadmap change the way it should when something happens?

Each scenario applies one signal to a student and states, in code, what the new roadmap must look like. It runs on
the real engine and knowledge base for many seeded academic records paired with every career goal (the same
profiles as scripts/eval_plans.py, at the intermediate level unless the scenario says otherwise), so it is not
hand-tuned for one persona. Every roadmap a scenario builds must also pass the independent verifier.

    strong_quiz     4 right MCQs and a passed written answer on the next topic: the topic is mastered, its modules
                    up to the level shown leave the roadmap, every removal has a reason, and it finishes no later
                    with no bigger shortfall
    weak_quiz       3 wrong MCQs on the next topic: not mastered, estimate under 0.40, none of its modules removed
    mcq_only        4 right MCQs, nothing written, on a topic the bank has a written or hands-on item for: not
                    mastered ("recognising is not yet explaining"), none of its modules removed
    recheck_wrong   a wrong answer on a mastered topic whose re-check is due: back to learning, and its modules are
                    placed again as study work (not only a review)
    finished        the first three goal modules finished: none placed again, finishes no later, no bigger
                    shortfall
    missed_week     a week passes with nothing done: the missed work is listed; Shift keeps every module and never
                    finishes earlier; Compress never cuts MUST work; both verify
    fewer_hours     half the minutes each day: the same modules (nothing dropped silently), never finishes earlier
    more_hours      half as much again: the same modules, never finishes later
    own_break       a 5-day break in 10 days: no work on those days
    focus           focus on a later topic: its first module moves earlier or stays, never later
    tight_date      a target a week away: "does not fit" with the shortfall, nothing cut in the full roadmap, more
                    minutes or a later date computed (or none within the policy's limits), and the keep-the-date
                    roadmap cuts no MUST work
    goal_change     a strong student switches goal in the same domain: counted answers carry over, so no module the
                    student has already shown is placed again

No database, no model. Run from apps/api:

    QUESTIONS_SOURCE=seed uv run python scripts/eval_adaptation.py [--every N] [--goals N] [--workers N] [--out result.json]

--every N takes every Nth seeded record (default 4). Exits 1 when a scenario fails anywhere.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_plans as ep  # noqa: E402
from eval_plans import TODAY, career_goals, level_events, mastered, records, settings_for, topic_order, weak  # noqa: E402

from api.engine import kb  # noqa: E402
from api.roadmap.build import build_plan  # noqa: E402
from api.roadmap.evidence import LOW  # noqa: E402
from api.roadmap.replan import diff, fit_options, replan  # noqa: E402
from api.roadmap.state import build_state  # noqa: E402
from api.roadmap.verify import verify  # noqa: E402

NOW = datetime.combine(TODAY, datetime.min.time()) + timedelta(hours=10)  # the quiz is taken this morning


class Fail(Exception):
    pass


def need(cond: bool, why: str) -> None:
    if not cond:
        raise Fail(why)


def valid(profile: dict, events: list[dict], plan: dict, what: str = "roadmap") -> None:
    problems = verify(kb(), profile, events, plan)
    need(not problems, f"{what} fails the verifier: {problems[:2]}")


def goal_modules(plan: dict) -> set[str]:
    """Every goal module the roadmap keeps, placed or not (a full roadmap that does not fit lists the rest)."""
    reviews = {m for m, v in plan["modules"].items() if v["kind"] == "review"}
    placed = set(plan["modules"]) - reviews
    return placed | ({e["module_id"] for e in plan["unplaced"] if e.get("module_id")} - reviews)


def module_minutes(plan: dict) -> int:
    """Minutes of goal modules the roadmap keeps, placed or not (extra tasks such as a "prove it" are left out: a
    mastered topic may book one by design)."""
    return sum(v["minutes"] for v in plan["modules"].values())


def no_worse(old: dict, new: dict) -> None:
    """Less work on the same week never finishes later or leaves a bigger shortfall (Table III of the report). Only
    when the total did go down: a mastered topic may book a "prove it" task longer than the modules it frees."""
    total = lambda pl: pl["summary"]["goal_minutes"] + pl["summary"]["shortfall_minutes"]  # noqa: E731
    if total(new) >= total(old):
        return
    need(finish(new) <= finish(old), f"finishes later with less work ({finish(old)} -> {finish(new)})")
    need(new["summary"]["shortfall_minutes"] <= old["summary"]["shortfall_minutes"],
         f"shortfall grows with less work ({old['summary']['shortfall_minutes']} -> {new['summary']['shortfall_minutes']} min)")


def topic_modules(plan: dict, topic: str) -> set[str]:
    return {m for m in goal_modules(plan) if m in kb().modules and kb().modules[m].topic_id == topic}


def first_day(plan: dict, topic: str) -> str | None:
    days = [v["first_day"] for m, v in plan["modules"].items() if m in kb().modules and kb().modules[m].topic_id == topic and v.get("first_day")]
    return min(days) if days else None


def finish(plan: dict) -> str:
    return plan["summary"]["finish_date"] or "9999-12-31"


def quiz(topic: str, pattern: str, written: bool = False) -> list[dict]:
    evs = [{"type": "answer", "topic_id": topic, "kind": "mcq", "correct": c == "C", "source": "check"} for c in pattern]
    if written:
        evs.append({"type": "answer", "topic_id": topic, "kind": "written", "correct": True, "score": 1.0, "source": "check"})
    return [{**e, "at": (NOW + timedelta(minutes=i)).isoformat(), "seq": i, "question_id": f"quiz:{topic}:{i}"} for i, e in enumerate(evs)]


class Case:
    """One record and goal at the intermediate level: its profile, counted answers, state and current roadmap."""

    def __init__(self, rec: dict, goal: str, level: str = "intermediate"):
        self.profile = {**rec, **settings_for(rec, goal)}
        order = topic_order(build_plan(kb(), self.profile, [], TODAY))
        self.events = level_events(order, level, random.Random(f"{rec['roll_no']}|{goal}|{level}"))
        self.state = build_state(kb(), self.profile, self.events)
        self.plan = build_plan(kb(), self.profile, self.events, TODAY)

    def next_topics(self, pred: Callable[[str], bool] = lambda t: True) -> list[str]:
        """Goal topics the roadmap places a goal module of, in order, that the student has not mastered."""
        out: list[str] = []
        for day in self.plan["days"]:
            for e in day["entries"]:
                t = e.get("topic_id")
                if e["kind"] == "goal" and (self.plan["modules"].get(e.get("module_id") or "") or {}).get("kind") == "goal" and t and t not in out and (t not in self.state.topics or self.state.topics[t].status != "mastered") and pred(t):
                    out.append(t)
        return out

    def rebuild(self, events: list[dict] | None = None, profile: dict | None = None, **kw: Any) -> dict:
        return build_plan(kb(), profile or self.profile, self.events + (events or []), kw.pop("today", TODAY), **kw)


# ---------------------------------------------------------------- scenarios


def strong_quiz(c: Case) -> str:
    topics = c.next_topics()
    need(bool(topics), "skip: no topic left to study")
    t = topics[0]
    evs = quiz(t, "CCCC", written=True)
    new = c.rebuild(evs)
    st = build_state(kb(), c.profile, c.events + evs)
    need(st.topics[t].status == "mastered", f"{t} not mastered after 4 right MCQs and a written pass ({st.topics[t].status})")
    shown = st.planned_level(t)
    left = [m for m in topic_modules(new, t) if kb().modules[m].level <= shown]
    need(not left, f"{len(left)} modules of {t} at or below level {shown} still placed")
    need(module_minutes(new) < module_minutes(c.plan), "goal modules did not go down")
    no_worse(c.plan, new)
    changes = diff(kb(), c.plan, new, st)
    need(all(ch["reason"] for ch in changes), "a change without a reason")
    valid(c.profile, c.events + evs, new)
    return "ok"


def weak_quiz(c: Case) -> str:
    topics = c.next_topics()
    need(bool(topics), "skip: no topic left to study")
    t = topics[0]
    evs = quiz(t, "WWW")
    new = c.rebuild(evs)
    ts = build_state(kb(), c.profile, c.events + evs).topics[t]
    need(ts.status != "mastered" and ts.estimate < LOW, f"{t}: {ts.status}, estimate {ts.estimate:.2f}")
    need(topic_modules(c.plan, t) <= topic_modules(new, t), f"a module of {t} was removed after a weak quiz")
    valid(c.profile, c.events + evs, new)
    return "ok"


def mcq_only(c: Case) -> str:
    topics = c.next_topics(lambda t: t in kb().produce)
    need(bool(topics), "skip: no topic with a written or hands-on item left")
    t = topics[0]
    evs = quiz(t, "CCCC")
    new = c.rebuild(evs)
    ts = build_state(kb(), c.profile, c.events + evs).topics[t]
    need(ts.status != "mastered", f"{t} mastered on MCQs alone")
    need(topic_modules(c.plan, t) <= topic_modules(new, t), f"a module of {t} was removed on MCQs alone")
    valid(c.profile, c.events + evs, new)
    return "ok"


def recheck_wrong(c: Case) -> str:
    due = [t for t, ts in c.state.topics.items() if ts.status == "mastered" and ts.due is not None and ts.due <= NOW]
    need(bool(due), "skip: no mastered topic with a re-check due")
    t = sorted(due)[0]
    evs = [{"type": "answer", "topic_id": t, "kind": "mcq", "correct": False, "source": "check", "at": NOW.isoformat(), "seq": 0, "question_id": f"recheck:{t}"}]
    new = c.rebuild(evs)
    ts = build_state(kb(), c.profile, c.events + evs).topics[t]
    need(ts.status != "mastered", f"{t} still mastered after a wrong re-check")
    back = [m for m in topic_modules(new, t) if new["modules"].get(m, {}).get("kind") != "review"]
    need(bool(back) or t not in kb().variants[c.profile["goal"]["variant_id"]].topic_levels, f"no module of {t} placed again as study work")
    valid(c.profile, c.events + evs, new)
    return "ok"


def finished(c: Case) -> str:
    first = [m for m, v in sorted(c.plan["modules"].items(), key=lambda kv: (kv[1].get("first_day") or "", kv[0])) if v["kind"] == "goal"][:3]
    need(len(first) == 3, "skip: fewer than three goal modules placed")
    evs = [{"type": "finished", "module_id": m, "at": (NOW - timedelta(hours=3 - i)).isoformat(), "seq": i} for i, m in enumerate(first)]
    new = c.rebuild(evs)
    again = [m for m in first if m in new["modules"]]
    need(not again, f"finished modules placed again: {again}")
    need(module_minutes(new) < module_minutes(c.plan), "goal modules did not go down")
    no_worse(c.plan, new)
    valid(c.profile, c.events + evs, new)
    return "ok"


def missed_week(c: Case) -> str:
    need(c.plan["status"] == "fits", "skip: the current roadmap does not fit")
    later = TODAY + timedelta(days=7)
    out = replan(kb(), c.profile, c.events, later, c.plan)
    need(bool(out["missed"]), "the missed work is not listed")
    shift = out["shift"]["plan"]
    need(goal_modules(c.plan) <= goal_modules(shift) | set(c.state.finished_at), "Shift dropped a module")
    need(finish(shift) >= finish(c.plan), "Shift finishes earlier after a lost week")
    comp = out["compress"]["plan"]
    need(not [x for x in comp["cuts"] if x["class"] == "MUST"], "Compress cut MUST work")
    valid(c.profile, c.events, shift, "Shift")
    valid(c.profile, c.events, comp, "Compress")
    return "ok"


def _hours(c: Case, factor: float) -> tuple[dict, dict]:
    p = {**c.profile, "hours": {"weekday_minutes": [max(15, int(m * factor) // 15 * 15) for m in c.profile["hours"]["weekday_minutes"]]}}
    return p, build_plan(kb(), p, c.events, TODAY)


def fewer_hours(c: Case) -> str:
    p, new = _hours(c, 0.5)
    need(goal_modules(new) == goal_modules(c.plan), "the module set changed when only the hours did")
    need(new["status"] != "fits" or finish(new) >= finish(c.plan), "finishes earlier with less time")
    valid(p, c.events, new)
    return "ok"


def more_hours(c: Case) -> str:
    p, new = _hours(c, 1.5)
    need(goal_modules(new) == goal_modules(c.plan), "the module set changed when only the hours did")
    need(c.plan["status"] != "fits" or finish(new) <= finish(c.plan), "finishes later with more time")
    valid(p, c.events, new)
    return "ok"


def own_break(c: Case) -> str:
    start = TODAY + timedelta(days=10)
    days = {(start + timedelta(days=i)).isoformat() for i in range(5)}
    p = {**c.profile, "breaks": list(c.profile["breaks"]) + [{"from": min(days), "to": max(days), "reason": "own break"}]}
    new = build_plan(kb(), p, c.events, TODAY)
    busy = [d["date"] for d in new["days"] if d["date"] in days and d["entries"]]
    need(not busy, f"work placed on break days {busy}")
    valid(p, c.events, new)
    return "ok"


def focus(c: Case) -> str:
    topics = [t for t in c.next_topics() if first_day(c.plan, t)]
    need(len(topics) >= 5, "skip: fewer than five topics placed")
    t = topics[4]
    p = {**c.profile, "focus": t}
    new = build_plan(kb(), p, c.events, TODAY)
    before, after = first_day(c.plan, t), first_day(new, t)
    need(after is not None and after <= before, f"focus topic starts {after}, was {before}")
    valid(p, c.events, new)
    return "earlier" if after < before else "same day"


def tight_date(c: Case) -> str:
    hard = TODAY + timedelta(days=7)
    p = {**c.profile, "goal": {**c.profile["goal"], "hard_date": hard.isoformat()}}
    full = build_plan(kb(), p, c.events, TODAY)
    need(full["status"] == "does_not_fit", "skip: what is left fits even in a week")
    need(full["summary"]["shortfall_minutes"] > 0 and not full["cuts"], "the full roadmap hides the shortfall or cuts work")
    ways = fit_options(kb(), p, c.events, TODAY)
    comp = build_plan(kb(), p, c.events, TODAY, mode="compress")
    need(not [x for x in comp["cuts"] if x["class"] == "MUST"], "keep-the-date cut MUST work")
    valid(p, c.events, full, "full")
    valid(p, c.events, comp, "keep-the-date")
    # more minutes (up to the policy's extra a day) or a later date (up to a year): none may exist within the limits
    return "ways offered" if ways["more_minutes_per_day"] is not None or ways["later_date"] is not None else "no way within the limits"


def goal_change(c: Case) -> str:
    raise NotImplementedError  # run with its own (strong) case below


def goal_change_for(rec: dict, goal: str) -> str:
    domain = goal.split(":")[0]
    others = [g for g in career_goals() if g.startswith(domain + ":") and g != goal]
    a = Case(rec, goal, "strong")
    other = others[sorted(career_goals()).index(goal) % len(others)]
    p = {**a.profile, "goal": {**a.profile["goal"], "variant_id": other}}
    new = build_plan(kb(), p, a.events, TODAY)
    st = build_state(kb(), p, a.events)
    shared = [t for t in kb().variants[other].topic_levels if t in st.topics and st.topics[t].status == "mastered"]
    again = [m for m in goal_modules(new) if m in kb().modules and new["modules"].get(m, {}).get("kind") != "review"
             and st.planned_level(kb().modules[m].topic_id) >= kb().modules[m].level]
    need(not again, f"{len(again)} modules already shown placed again after the goal change")
    valid(p, a.events, new)
    return f"{len(shared)} topics carried over"


SCENARIOS: dict[str, Callable[[Case], str]] = {
    "strong_quiz": strong_quiz, "weak_quiz": weak_quiz, "mcq_only": mcq_only, "recheck_wrong": recheck_wrong, "finished": finished,
    "missed_week": missed_week, "fewer_hours": fewer_hours, "more_hours": more_hours, "own_break": own_break, "focus": focus,
    "tight_date": tight_date, "goal_change": goal_change,
}


def run_one(key: tuple[str, str, str]) -> tuple[tuple[str, str, str], dict]:
    """One scenario for one record and goal, in a worker (eval_plans.run_limited gives it its time limit)."""
    ep.started(key)
    roll, goal, name = key
    rec = ep._RECS[roll]
    row: dict = {}
    try:
        note = goal_change_for(rec, goal) if name == "goal_change" else SCENARIOS[name](Case(rec, goal))
        row.update(result="pass", note=note)
    except Fail as f:
        row.update(result="skip" if str(f).startswith("skip:") else "fail", why=str(f))
    except Exception as exc:  # noqa: BLE001
        row.update(result="error", why=f"{type(exc).__name__}: {exc}")
    return key, row


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--every", type=int, default=4, help="every Nth seeded record")
    ap.add_argument("--goals", type=int, default=0, help="only the first N career goals (0: all)")
    ap.add_argument("--workers", type=int, default=4, help="about 450 MB each")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--limit", type=float, default=120, help="seconds for one scenario (CP-SAT has no limit of its own)")
    args = ap.parse_args()
    recs = records()[:: args.every]
    goals = career_goals()[: args.goals or None]
    jobs = [(r, g) for r in recs for g in goals]
    t0 = time.time()
    keys = [(r["roll_no"], g, name) for r, g in jobs for name in SCENARIOS]
    found = ep.run_limited(run_one, keys, args.workers, args.limit, "scenarios")
    rows: list[dict] = []
    for (roll, goal, name), res in found.items():
        if res.get("timeout"):
            res = {"result": "fail", "why": f"no roadmap within {args.limit:.0f} s (the keep-the-date solver has no time limit)"}
        elif "error" in res and "result" not in res:
            res = {"result": "error", "why": res["error"]}
        rows.append({"roll_no": roll, "goal": goal, "scenario": name, **res})
    by: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for r in rows:
        by[r["scenario"]][r["result"]] += 1
    ran = sum(v["pass"] + v["fail"] + v["error"] for v in by.values())
    passed = sum(v["pass"] for v in by.values())
    print(f"{len(jobs)} record-goal pairs ({len(recs)} seeded records x {len(goals)} career goals), {len(SCENARIOS)} scenarios, on {TODAY}")
    print(f"  {'scenario':15} {'pass':>6} {'fail':>6} {'error':>6} {'n/a':>6}")
    for name in SCENARIOS:
        v = by[name]
        print(f"  {name:15} {v['pass']:6} {v['fail']:6} {v['error']:6} {v['skip']:6}")
    print(f"  P2 adaptation correctness  {passed}/{ran} = {100 * passed / max(1, ran):.2f}%   (n/a: the scenario does not apply to that student)")
    bad = [r for r in rows if r["result"] in ("fail", "error")]
    for r in bad[:15]:
        print(f"    {r['result'].upper()} {r['scenario']} {r['roll_no']} {r['goal']}: {r['why'][:200]}")
    focus_rows = [r for r in rows if r["scenario"] == "focus" and r["result"] == "pass"]
    tight = [r for r in rows if r["scenario"] == "tight_date" and r["result"] == "pass"]
    summary = {"today": TODAY.isoformat(), "pairs": len(jobs), "records": len(recs), "goals": len(goals), "ran": ran, "passed": passed,
               "p2": round(passed / max(1, ran), 4), "by_scenario": {k: dict(v) for k, v in by.items()},
               "focus_strictly_earlier": sum(r["note"] == "earlier" for r in focus_rows),
               "tight_ways_offered": sum(r["note"] == "ways offered" for r in tight), "tight_passed": len(tight),
               "fail_reasons": dict(Counter(f"{r['scenario']}: {r['why'].split('(')[0].strip()}" for r in bad).most_common()),
               "seconds": round(time.time() - t0, 1)}
    print(f"  focus strictly earlier in {summary['focus_strictly_earlier']} of {len(focus_rows)}; tight date: more minutes or a later date "
          f"offered in {summary['tight_ways_offered']} of {len(tight)}; {summary['seconds']}s")
    for why, n in summary["fail_reasons"].items():
        print(f"    {n:5}  {why}")
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps({"summary": summary, "rows": rows}, indent=1, default=str))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
