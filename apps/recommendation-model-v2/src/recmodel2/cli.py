"""Command line. Run `recmodel2 demo` first."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from recmodel.kb import KBError

from .adapt import adapt
from .graph import Graph, build_graph, load_graph
from .plan import build_plan
from .verify import verify

ROOT = Path(__file__).resolve().parents[2]


def _graph(args) -> Graph:
    path = Path(args.graph)
    if not path.exists():
        build_graph(path, args.v1_seed, args.seed)
    return load_graph(path)


def _read(path: str | None, default):
    return json.loads(Path(path).read_text()) if path else default


def _write(value, out: str | None) -> None:
    text = json.dumps(value, indent=1, ensure_ascii=False)
    if out:
        Path(out).write_text(text + "\n")
    else:
        print(text)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="recmodel2", description="Roadmap engine v2")
    parser.add_argument("--graph", default=str(ROOT / "data/kg.sqlite"), help="the compiled knowledge graph")
    parser.add_argument("--seed", default=str(ROOT / "seed"), help="v2's seed folder")
    parser.add_argument("--v1-seed", default=str(ROOT.parent / "recommendation-model-v1/seed"), help="v1's seed folder: the catalogue and the graph CSVs")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("build", help="compile the seed files into the graph")
    sub.add_parser("demo", help="a scripted walk-through on the seed student")
    sub.add_parser("gate", help="check the quiz bank and report its citation scores")

    p = sub.add_parser("plan", help="build a roadmap")
    p.add_argument("--student", required=True)
    p.add_argument("--today", required=True)
    p.add_argument("--events")
    p.add_argument("--mode", choices=("full", "compress"), default="full")
    p.add_argument("--no-solver", action="store_true")
    p.add_argument("--out")

    p = sub.add_parser("adapt", help="propose the next roadmap after quizzes, missed work or a change of pace")
    p.add_argument("--student", required=True)
    p.add_argument("--today", required=True)
    p.add_argument("--plan", required=True, help="the current roadmap")
    p.add_argument("--events", required=True)
    p.add_argument("--accept", choices=("shift", "compress"), help="write the chosen roadmap to --out")
    p.add_argument("--out")

    p = sub.add_parser("verify", help="check a roadmap against the rules")
    p.add_argument("--student", required=True)
    p.add_argument("--plan", required=True)
    p.add_argument("--events")

    p = sub.add_parser("quiz", help="the questions for one quiz of a roadmap")
    p.add_argument("--student", required=True)
    p.add_argument("--plan", required=True)
    p.add_argument("--quiz-id", required=True)
    p.add_argument("--events")

    p = sub.add_parser("propose-edges", help="propose prerequisite edges from the order lessons are taught in")
    p.add_argument("--catalogue", default=str(ROOT.parent / "data-crawl/out/catalogue"))
    p.add_argument("--write", action="store_true", help="write them to seed/proposed_edges.csv with status proposed")

    args = parser.parse_args(argv)
    try:
        if args.cmd == "build":
            _write(build_graph(args.graph, args.v1_seed, args.seed), None)
            return 0
        if args.cmd == "demo":
            from .demo import run

            build_graph(args.graph, args.v1_seed, args.seed)
            run(load_graph(args.graph), json.loads((Path(args.seed) / "students/S001.json").read_text()))
            return 0
        graph = _graph(args)
        if args.cmd == "gate":
            from . import bank, gate

            items = bank.load_items(Path(args.seed) / "quiz/items")
            levels: dict[str, set[int]] = {t: set() for t in graph.kb.topics}
            for m in graph.kb.modules.values():
                levels[m.topic_id].add(m.level)
            result = gate.report(items, bank.load_passages(Path(args.seed) / "quiz/passages.jsonl"), gate.load_judgements(Path(args.seed) / "quiz/judgements"), levels)
            _write(result, None)
            return 1 if result["code_problems"] else 0
        if args.cmd == "propose-edges":
            from . import propose

            rows = propose.temporal(graph, Path(args.catalogue))
            if args.write:
                propose.write(Path(args.seed) / "proposed_edges.csv", rows)
            _write(rows, None)
            return 0

        profile = json.loads(Path(args.student).read_text())
        events = _read(getattr(args, "events", None), [])
        if args.cmd == "plan":
            plan = build_plan(graph, profile, events, date.fromisoformat(args.today), mode=args.mode, use_solver=False if args.no_solver else None)
            _write(plan, args.out)
            if args.out:
                s = plan["summary"]
                print(f"{plan['status']}: {s['goal_minutes'] // 60} h of goal work and quizzes, finishes {s['finish_date']}, {len(plan['quizzes'])} quizzes, fingerprint {plan['fingerprint'][:12]}")
            return 0
        if args.cmd == "adapt":
            result = adapt(graph, profile, events, date.fromisoformat(args.today), _read(args.plan, None))
            if args.accept:
                option = result[args.accept]
                if not option["offered"]:
                    print(f"{args.accept} is not offered: {option['why_not']}", file=sys.stderr)
                    return 1
                _write(option["plan"], args.out)
                return 0
            brief = {k: v for k, v in result.items() if k not in ("shift", "compress")}
            for name in ("shift", "compress"):
                brief[name] = {k: v for k, v in result[name].items() if k != "plan"}
                brief[name]["changes"] = result[name]["plan"]["changes"]
            _write(brief, args.out)
            return 0
        if args.cmd == "verify":
            problems = verify(graph, profile, events, _read(args.plan, None))
            for problem in problems:
                print(problem)
            print("passes" if not problems else f"{len(problems)} broken rules")
            return 1 if problems else 0
        if args.cmd == "quiz":
            from .quiz import pick_items, question

            plan = _read(args.plan, None)
            if args.quiz_id not in plan["quizzes"]:
                print(f"{args.quiz_id} is not in this roadmap", file=sys.stderr)
                return 1
            ids = pick_items(graph, profile, events, args.quiz_id, plan["quizzes"][args.quiz_id]["questions"])
            _write([question(graph, i) for i in ids], None)
            return 0
    except KBError as error:
        print(error, file=sys.stderr)
        return 2
    return 1
