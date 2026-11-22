"""Command line: build a roadmap, replan it, check it, show a student's record, or run the demo."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from .build import build_plan
from .kb import load_kb
from .record import academic_record
from .replan import fit_options, replan
from .verify import verify

DEFAULT_SEED = Path(__file__).resolve().parents[2] / "seed"


def _hm(minutes: int) -> str:
    return f"{minutes // 60}h{minutes % 60:02d}"


def render(plan: dict, days: int = 10) -> str:
    s = plan["summary"]
    lines = [
        f"roadmap v{plan['version']} ({plan['mode']}) for {plan['student_id']} -> {plan['variant_id']}",
        f"  status {plan['status']} | built {plan['today']} | hard date {plan['hard_date']} | finishes {s['finish_date']}",
        f"  goal work {_hm(s['goal_minutes'])} in {len(plan['modules'])} modules | room {_hm(s['goal_capacity_minutes'])}"
        f" | buffer {_hm(s['buffer_minutes'])} | free after finish {_hm(s['slack_minutes'])} | pace {s['pace']:.2f}",
    ]
    if plan["status"] != "fits":
        lines.append(f"  short by {_hm(s['shortfall_minutes'])}" + (f" ({plan['note']})" if plan["note"] else ""))
    checks = plan.get("rule_checks", [])
    if checks:
        if all(c["status"] == "no limit recorded" for c in checks):
            terms = ", ".join(f"{c['term_id']} {c['credits']}" for c in checks)
            lines.append(f"  credits registered: {terms} | no limit in rules.json, so not checked")
        else:
            terms = ", ".join(f"{c['term_id']} {c['credits']} ({c['status']}, limit {c['min']} to {c['max']})" for c in checks)
            lines.append(f"  credits registered: {terms}")
    if plan["cuts"]:
        short = [c for c in plan["cuts"] if c["action"] == "shortened"]
        drop = [c for c in plan["cuts"] if c["action"] == "dropped"]
        lines.append(f"  cuts: {len(short)} shortened, {len(drop)} dropped")
    for day in plan["days"][:days]:
        m = day["minutes"]
        lines.append(f"  {day['date']} {day['kind']:<9} semester {_hm(m['semester'])}, goal {_hm(m['goal'])}")
        for e in day["entries"]:
            part = f" (part {e['part']})" if "part" in e else ""
            tag = {"semester": "sem ", "goal": "goal", "one_shot": "shot"}[e["kind"]]
            why = f"  <- {e['why']}" if e.get("why") else ""
            lines.append(f"      {tag} {_hm(e['minutes'])}  {e['title']}{part}{why}")
    if len(plan["days"]) > days:
        lines.append(f"  ... {len(plan['days']) - days} more days")
    return "\n".join(lines)


def render_changes(changes: list[dict], limit: int = 12) -> str:
    counts: dict[str, int] = {}
    for c in changes:
        counts[c["change"]] = counts.get(c["change"], 0) + 1
    lines = ["  changes: " + (", ".join(f"{n} {k}" for k, n in sorted(counts.items())) or "none")]
    shown = [c for c in changes if c["change"] != "moved"][:limit]
    for c in shown:
        lines.append(f"      {c['change']:<9} {c['title']}  ({c['reason']})")
    return "\n".join(lines)


def render_record(record: dict) -> str:
    lines = [f"{record['student_id']}: {record['programme']}, year {record['year']}, semester {record['semester']}"]
    for sem in record["semesters"]:
        spi = f"SPI {sem['spi']:.2f}" if sem["spi"] is not None else "in progress"
        lines.append(f"  semester {sem['semester']}   {sem['credits']} credits   {spi}")
    if record["semesters"]:
        now = record["semesters"][-1]["courses"]
        lines.append("  this semester: " + ", ".join(c["name"] for c in now if c["status"] == "in progress"))
    cpi = f"{record['cpi']:.2f}" if record["cpi"] is not None else "not worked out"
    lines.append(
        f"  CPI {cpi} | {record['credits_earned']} credits earned"
        f" | backlogs: {', '.join(record['backlogs']) or 'none'} | ungraded: {', '.join(record['ungraded']) or 'none'}"
    )
    for problem in record["problems"]:
        lines.append(f"  problem: {problem}")
    return "\n".join(lines)


def _load(path: str | None, default):
    return json.loads(Path(path).read_text()) if path else default


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="recmodel", description=__doc__)
    parser.add_argument("--seed", default=str(DEFAULT_SEED), help="seed folder")
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p):
        p.add_argument("--student", required=True, help="profile json")
        p.add_argument("--today", required=True, help="YYYY-MM-DD")
        p.add_argument("--events", help="event log json (a list)")
        p.add_argument("--out", help="write the result as json")
        p.add_argument("--days", type=int, default=10, help="days to print")

    p_plan = sub.add_parser("plan", help="build a roadmap")
    common(p_plan)
    p_plan.add_argument("--mode", choices=("full", "compress"), default="full")

    p_replan = sub.add_parser("replan", help="show the shift and compress choices for an existing roadmap")
    common(p_replan)
    p_replan.add_argument("--plan", required=True, help="the current roadmap json")
    p_replan.add_argument("--accept", choices=("shift", "compress"), help="write this choice to --out")

    p_verify = sub.add_parser("verify", help="check a roadmap against the rules")
    p_verify.add_argument("--student", required=True)
    p_verify.add_argument("--plan", required=True)
    p_verify.add_argument("--events")

    p_profile = sub.add_parser("profile", help="show a student's academic record, worked out from the catalogue and the grades")
    p_profile.add_argument("--student", required=True)
    p_profile.add_argument("--out", help="write the record as json")

    sub.add_parser("demo", help="run the scripted demo on the seed data")

    args = parser.parse_args(argv)
    kb = load_kb(args.seed)

    if args.command == "demo":
        from .demo import run_demo

        return run_demo(kb, Path(args.seed))

    profile = _load(args.student, None)
    events = _load(getattr(args, "events", None), [])

    if args.command == "profile":
        record = academic_record(kb, profile)
        print(render_record(record))
        if args.out:
            Path(args.out).write_text(json.dumps(record, indent=1, sort_keys=True))
        return 1 if record["problems"] else 0

    if args.command == "verify":
        problems = verify(kb, profile, events, _load(args.plan, None))
        print("passes" if not problems else "\n".join(problems))
        return 1 if problems else 0

    today = date.fromisoformat(args.today)
    if args.command == "plan":
        plan = build_plan(kb, profile, events, today, mode=args.mode)
        print(render(plan, args.days))
        if plan["status"] != "fits":
            print("  options:", json.dumps(fit_options(kb, profile, events, today)))
        result = plan
    else:
        options = replan(kb, profile, events, today, _load(args.plan, None))
        print(f"missed: {len(options['missed'])}")
        for name in ("shift", "compress"):
            choice = options[name]
            print(f"\n{name}: " + ("offered" if choice["offered"] else f"not offered ({choice['why_not']})"))
            print(render(choice["plan"], args.days))
            print(render_changes(choice["plan"]["changes"]))
        if options["other_options"]:
            print("\nother options:", json.dumps(options["other_options"]))
        result = options[args.accept]["plan"] if args.accept else options
    if args.out:
        Path(args.out).write_text(json.dumps(result, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
