"""The marking test (docs/assessment/mastery-checks.md, 3): can the written-answer grader be trusted?

Every marking guide comes with example answers and, for each, the checks it should earn. This marks every example
(the example itself left out of the prompt) and reports:

    agreement     the share of checks where the grader's tick matches the known one       target >= 90%
    score error   the mean |grader's score - known score| over the answers               target <= 0.10
    twice         with --twice, the same for marking twice (a point only when both runs give it), and how often
                  the two runs disagreed

Run from apps/api:

    uv run python scripts/eval_written_grader.py --live [--twice] [--record replies.json] [--limit N]
        marks with the model in LLM_MODEL (the repo's .env); --record keeps its replies for replay
    uv run python scripts/eval_written_grader.py --replay replies.json
        no network: counts the recorded replies again (what CI runs, tests/test_eval_written_grader.py)

Exits 1 when a target is missed.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from api import bank, llm

AGREEMENT, SCORE_ERROR = 0.90, 0.10


def cases(questions: list[bank.Question] | None = None) -> list[dict[str, Any]]:
    """One case per example answer of a guided item: the guide without that example, the answer, the known ticks."""
    out = []
    for q in sorted(questions if questions is not None else bank.bank().questions.values(), key=lambda q: q.id):
        if not q.marking:
            continue
        for i, example in enumerate(q.marking.get("examples") or []):
            if example.get("from_task"):
                continue  # borrowed from another task of the type: it is measured there
            guide = {**q.marking, "examples": [e for e in q.marking["examples"] if e is not example]}
            out.append({"key": f"{q.id}#{i}", "question": q, "guide": guide, "answer": example["answer"], "found": sorted(example["found"])})
    return out


def evaluate(items: list[dict[str, Any]], replies: dict[str, list[dict[str, Any]]], twice: bool = False, partial: bool = False) -> dict[str, Any]:
    """Count the recorded replies against the known ticks. `replies`: case key -> the model's replies (one, or two
    for marking twice). `partial`: half points counted (Interview Studio's items); the examples' ticks are whole, so a
    half point is half an agreement whichever way the example went. Pure: no model is called."""
    agree = total = 0
    errors: list[float] = []
    disagreed = runs = 0
    missing = []
    for c in items:
        got = replies.get(c["key"])
        if not got or (twice and len(got) < 2):
            missing.append(c["key"])
            continue
        if twice:
            out = llm.agree(c["guide"], c["answer"], got[0], got[1])
            runs += 1
            disagreed += bool(out["disagreed"])
        else:
            out = llm.score_checks(c["guide"], c["answer"], got[0], partial=partial)
        want = set(c["found"])
        for ch in out["checks"]:
            agree += 0.5 if ch.get("partly") else ch["found"] == (ch["id"] in want)
            total += 1
        known = len(want) / len(out["checks"]) if out["checks"] else 0.0
        errors.append(abs(out["score"] - known))
    result = {
        "answers": len(errors),
        "missing": missing,
        "agreement": agree / total if total else 0.0,
        "score_error": sum(errors) / len(errors) if errors else 0.0,
    }
    if twice:
        result["runs_disagreed"] = disagreed / runs if runs else 0.0
    result["pass"] = bool(errors) and result["agreement"] >= AGREEMENT and result["score_error"] <= SCORE_ERROR
    return result


def mark(items: list[dict[str, Any]], twice: bool) -> dict[str, list[dict[str, Any]]]:
    """Ask the model: one reply per case, two with --twice."""
    out = {}
    for n, c in enumerate(items, 1):
        q = c["question"]
        out[c["key"]] = [llm.guided_reply(bank.statement(q), c["guide"], c["answer"]) for _ in range(2 if twice else 1)]
        print(f"{n}/{len(items)} {c['key']}", file=sys.stderr)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--live", action="store_true", help="mark with the configured model")
    mode.add_argument("--replay", type=Path, help="count recorded replies (no network)")
    ap.add_argument("--twice", action="store_true", help="mark each answer twice, a point only when both runs give it")
    ap.add_argument("--record", type=Path, help="with --live: save the replies here")
    ap.add_argument("--limit", type=int, help="only the first N answers")
    args = ap.parse_args()

    items = cases()
    if args.limit:
        items = items[: args.limit]
    if args.live:
        replies = mark(items, args.twice)
        if args.record:
            args.record.write_text(json.dumps(replies, indent=1, ensure_ascii=False) + "\n")
    else:
        replies = json.loads(args.replay.read_text())
        items = [c for c in items if c["key"] in replies]
    result = evaluate(items, replies, args.twice)
    print(
        f"{result['answers']} answers: checks agreed {result['agreement']:.1%} (target {AGREEMENT:.0%}), "
        f"mean score error {result['score_error']:.3f} (target {SCORE_ERROR})"
        + (f", the two runs disagreed on {result['runs_disagreed']:.0%} of answers" if args.twice else "")
        + (f"; {len(result['missing'])} without a reply" if result["missing"] else "")
    )
    print("PASS" if result["pass"] else "FAIL")
    return 0 if result["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
