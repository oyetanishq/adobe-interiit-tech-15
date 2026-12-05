"""The marking test for Interview Studio's own items (docs/assessment/ai-interviewer.md, section 7, step 4): the blind marking.

Every interview item comes with three example answers and the checks each one earns. This marks every example with
the live marker (llm.guided_reply, the same call an interview makes), the example itself left out of the prompt so
the marker never sees its own label, and reports how often the marker's ticks match the known ones. Templates are
marked with their slots filled by plain placeholders ("the project"), as their examples were written for a made-up
project.

    uv run python scripts/eval_interview_marker.py --live [--record replies.json] [--limit N] [--only ID_PREFIX]
    uv run python scripts/eval_interview_marker.py --replay replies.json     (no network; what CI runs)

Targets as for the bank's written items: checks agreed >= 90%, mean score error <= 0.10. Exits 1 when one is missed.
`--worst` lists the items the marker disagreed with most: those are the checks to reword.
"""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval_written_grader import AGREEMENT, SCORE_ERROR  # noqa: E402
from eval_written_grader import evaluate as count  # noqa: E402

from api import llm  # noqa: E402
from api.interview import items  # noqa: E402

PLACEHOLDERS = {
    "project": "the project", "tech": "the technology", "claim": "the claim on the resume", "org": "the organisation",
    "role": "the role", "skill": "the skill", "task": "the task",
}


def cases(only: str | None = None) -> list[dict[str, Any]]:
    out = []
    for it in items.every():
        if only and not it.id.startswith(only):
            continue
        asked = items.filled(it, PLACEHOLDERS)
        for i, example in enumerate(it.marking.get("examples") or []):
            others = [e for e in asked["marking"]["examples"] if e["answer"] != example["answer"]]
            guide = {**asked["marking"], "examples": others}
            out.append({"key": f"{it.id}#{i}", "statement": asked["statement_md"], "guide": guide, "answer": example["answer"], "found": sorted(example["found"])})
    return out


def mark(todo: list[dict[str, Any]], workers: int = 8) -> dict[str, list[dict[str, Any]]]:
    def one(c: dict[str, Any]) -> tuple[str, list[dict[str, Any]]]:
        try:
            return c["key"], [llm.guided_reply(c["statement"], c["guide"], c["answer"], spoken=True)]
        except Exception as exc:  # noqa: BLE001 - a provider error leaves this case without a reply
            print(f"{c['key']}: {exc.__class__.__name__}", file=sys.stderr)
            return c["key"], []

    out: dict[str, list[dict[str, Any]]] = {}
    with ThreadPoolExecutor(workers) as pool:
        for n, (key, replies) in enumerate(pool.map(one, todo), 1):
            if replies:
                out[key] = replies
            if n % 20 == 0:
                print(f"{n}/{len(todo)}", file=sys.stderr)
    return out


def evaluate(todo: list[dict[str, Any]], replies: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    """As an interview counts them: half points for a point made only partly."""
    return count(todo, replies, partial=True)


def worst(todo: list[dict[str, Any]], replies: dict[str, list[dict[str, Any]]], n: int = 15) -> list[str]:
    """Per check, where the marker and the author differ: '<item>#<example> <check>: marker says found/not found'."""
    lines = []
    for c in todo:
        got = replies.get(c["key"])
        if not got:
            continue
        out = llm.score_checks(c["guide"], c["answer"], got[0], partial=True)
        want = set(c["found"])
        for ch in out["checks"]:
            said = "found it partly" if ch.get("partly") else "found it" if ch["found"] else "did not find it"
            if ch.get("partly") or ch["found"] != (ch["id"] in want):
                lines.append(f"{c['key']} {ch['id']}: marker {said}, the author {'did' if ch['id'] in want else 'did not'}")
    return lines[:n] if n else lines


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--live", action="store_true")
    mode.add_argument("--replay", type=Path)
    ap.add_argument("--record", type=Path)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--only", help="only items whose id starts with this")
    ap.add_argument("--worst", type=int, default=0, help="list up to N disagreements (0: none)")
    args = ap.parse_args()

    todo = cases(args.only)
    if args.limit:
        todo = todo[: args.limit]
    if args.live:
        replies = mark(todo)
        if args.record:
            args.record.write_text(json.dumps(replies, indent=1, ensure_ascii=False, sort_keys=True) + "\n")
    else:
        replies = json.loads(args.replay.read_text())
        todo = [c for c in todo if c["key"] in replies]
    result = evaluate(todo, replies)
    print(
        f"{result['answers']} answers: checks agreed {result['agreement']:.1%} (target {AGREEMENT:.0%}), "
        f"mean score error {result['score_error']:.3f} (target {SCORE_ERROR})"
        + (f"; {len(result['missing'])} without a reply" if result["missing"] else "")
    )
    if args.worst:
        print("\n".join(worst(todo, replies, args.worst)))
    print("PASS" if result["pass"] else "FAIL")
    return 0 if result["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
