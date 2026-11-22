"""Scripted demo on the seed data: build, miss three days, replan, react to scores, compress."""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

from .build import build_plan
from .cli import render, render_changes, render_record
from .kb import KB
from .record import academic_record
from .replan import fit_options, replan
from .sim import study
from .verify import verify


def _check(kb: KB, profile: dict, events: list[dict], plan: dict) -> str:
    problems = verify(kb, profile, events, plan)
    return "checker: passes" if not problems else "checker: " + "; ".join(problems[:3])


def run_demo(kb: KB, seed: Path) -> int:
    profile = json.loads((seed / "students" / "S001.json").read_text())
    start = date(2025, 8, 4)

    print("== the student ==")
    print(render_record(academic_record(kb, profile)))

    print("\n== 1. first roadmap ==")
    plan = build_plan(kb, profile, [], start)
    print(render(plan, 4))
    print(" ", _check(kb, profile, [], plan))

    print("\n== 2. follows the roadmap for 10 days, then does nothing for 3 days ==")
    events = study(kb, plan, until=start + timedelta(days=13), stop_from=start + timedelta(days=10))
    today = start + timedelta(days=13)
    options = replan(kb, profile, events, today, plan)
    print(f"missed: {[m['id'] for m in options['missed'] if m['kind'] != 'semester']}")
    for name in ("shift", "compress"):
        choice = options[name]
        tail = f"finishes {choice['finish_date']}" if choice["offered"] else choice["why_not"]
        extra = f", {choice['shortened']} shortened, {choice['dropped']} dropped" if name == "compress" else ""
        print(f"{name}: {'offered' if choice['offered'] else 'not offered'}, {tail}{extra}")
        print(render_changes(choice["plan"]["changes"], 6))
        print(" ", _check(kb, profile, events, choice["plan"]))

    print("\n== 3. same student, a strong score and a weak score ==")
    shifted = options["shift"]["plan"]
    when = today.isoformat() + "T09:00:00"
    strong = events + [{"type": "score", "topic_id": "dsa.graphs", "level": 3, "score": 0.9, "source": "simulator", "at": when}]
    weak = events + [{"type": "score", "topic_id": "dsa.graphs", "level": 2, "score": 0.3, "source": "simulator", "at": when}]
    for label, log in (("strong", strong), ("weak", weak)):
        twin = replan(kb, profile, log, today, shifted)["shift"]["plan"]
        print(f"{label} score on dsa.graphs -> finishes {twin['summary']['finish_date']}, goal work {twin['summary']['goal_minutes']} min")
        print(render_changes(twin["changes"], 6))
        print(" ", _check(kb, profile, log, twin))

    print("\n== 4. a tight hard date ==")
    tight = dict(profile, student_id="S001-tight", goal=dict(profile["goal"], hard_date="2025-10-20"))
    full = build_plan(kb, tight, [], start)
    print(f"full roadmap: {full['status']}, short by {full['summary']['shortfall_minutes']} min")
    print("  what would make it fit:", json.dumps(fit_options(kb, tight, [], start)))
    squeezed = build_plan(kb, tight, [], start, mode="compress")
    print(render(squeezed, 0))
    for c in squeezed["cuts"][:8]:
        print(f"      {c['action']:<9} {c['title']}  ({c['class']} {c['weight']:.2f}, {c['minutes_before']} -> {c['minutes_after']} min)")
    one_shots = [e for d in squeezed["days"] for e in d["entries"] if e["kind"] == "one_shot" and e.get("part", "1/1").startswith("1/")]
    one_shots.sort(key=lambda e: -len(e["modules"]))
    for e in one_shots[:3]:
        print(f"      one-shot {e['minutes']} min: {e['title']}")
    print(" ", _check(kb, tight, [], squeezed))

    print("\n== 5. three weeks with nothing done on the tight roadmap ==")
    later = start + timedelta(days=21)
    options = replan(kb, tight, [], later, squeezed)
    for name in ("shift", "compress"):
        choice = options[name]
        print(f"{name}: {'offered' if choice['offered'] else 'not offered'} ({choice['why_not'] or 'finishes ' + str(choice['finish_date'])})")
    print("  other options:", json.dumps(options["other_options"]))
    return 0
