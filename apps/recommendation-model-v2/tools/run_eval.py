"""Run the evaluation and write eval/report.json and eval/report.md.

    uv run python tools/run_eval.py --students 10
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from recmodel2 import evaluate  # noqa: E402
from recmodel2.graph import load_graph  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--students", type=int, default=10)
    parser.add_argument("--today", default="2025-08-04")
    parser.add_argument("--graph", default=str(ROOT / "data/kg.sqlite"))
    parser.add_argument("--written-bank-only", action="store_true", help="use only the questions that are written, not placeholders for every topic")
    parser.add_argument("--out", default=str(ROOT / "eval"))
    args = parser.parse_args()

    graph = load_graph(args.graph)
    profile = json.loads((ROOT / "seed/students/S001.json").read_text())
    started = time.time()
    result = evaluate.run(graph, profile, date.fromisoformat(args.today), args.students, synthetic=not args.written_bank_only, progress=lambda m: print(f"[{time.time() - started:5.0f}s] {m}", flush=True))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    name = "report-written-bank" if args.written_bank_only else "report"
    (out / f"{name}.json").write_text(json.dumps(result, indent=1) + "\n")
    (out / f"{name}.md").write_text(evaluate.markdown(result))
    print(evaluate.markdown(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
