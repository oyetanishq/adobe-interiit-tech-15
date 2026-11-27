"""Helpers for writing and checking the quiz bank.

    uv run python tools/quiz.py list                      # the fetched articles for each topic
    uv run python tools/quiz.py show Binary_heap          # the article's paragraphs with their passage ids
    uv run python tools/quiz.py check                     # check every file in seed/quiz/items
    uv run python tools/quiz.py check seed/quiz/items/dsa.hashing.jsonl
    uv run python tools/quiz.py passages                  # write seed/quiz/passages.jsonl from the cited paragraphs
    uv run python tools/quiz.py export-judge              # write what each judge may see to seed/quiz/judgements/
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from recmodel2.bank import answer_spread, check_items, load_items, load_manifest, paragraphs, raw_passages, write_passages  # noqa: E402

RAW = ROOT / "data/raw/wikipedia"
ITEMS = ROOT / "seed/quiz/items"
V1_SEED = ROOT.parent / "recommendation-model-v1/seed"


def topic_levels() -> dict[str, set[int]]:
    """Topic -> the levels its modules have, from v1's seed."""
    out: dict[str, set[int]] = {}
    with (V1_SEED / "topics.csv").open(newline="") as f:
        reader = csv.reader(f, skipinitialspace=True)
        next(reader)
        for row in reader:
            if row:
                out.setdefault(row[0].strip(), set())
    with (V1_SEED / "modules.csv").open(newline="") as f:
        reader = csv.reader(f, skipinitialspace=True)
        header = [c.strip() for c in next(reader)]
        for row in reader:
            if row:
                r = dict(zip(header, [c.strip() for c in row]))
                out.setdefault(r["topic_id"], set()).add(int(r["level"]))
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    show = sub.add_parser("show")
    show.add_argument("slug")
    check = sub.add_parser("check")
    check.add_argument("path", nargs="?", default=str(ITEMS))
    sub.add_parser("passages")
    sub.add_parser("export-judge")
    args = parser.parse_args()

    manifest = load_manifest(RAW)
    if args.cmd == "list":
        by_topic: dict[str, list[str]] = {}
        for name, meta in manifest.items():
            for topic in meta.get("topics", []):
                by_topic.setdefault(topic, []).append(name)
        for topic in sorted(by_topic):
            print(f"{topic}: {', '.join(sorted(by_topic[topic]))}")
        return 0

    if args.cmd == "show":
        if args.slug not in manifest:
            print(f"no such article: {args.slug}. Run `tools/quiz.py list`.")
            return 1
        for k, para in enumerate(paragraphs((RAW / f"{args.slug}.txt").read_text())):
            print(f"{args.slug}#p{k}: {para}\n")
        return 0

    if args.cmd == "export-judge":
        from recmodel2.gate import export

        export(load_items(ITEMS), ROOT / "seed/quiz/judgements")
        print("wrote closed_book_input.jsonl and support_input.jsonl to seed/quiz/judgements")
        return 0

    passages = raw_passages(RAW)
    if args.cmd == "check":
        items = load_items(Path(args.path))
        problems = check_items(items, passages, topic_levels())
        for p in problems:
            print("PROBLEM", p)
        per: dict[tuple[str, int], int] = {}
        for it in items:
            per[(it.topic_id, it.level)] = per.get((it.topic_id, it.level), 0) + 1
        for (topic, level), n in sorted(per.items()):
            print(f"{topic} level {level}: {n} questions")
        print(f"{len(items)} questions, {len(problems)} problems, keyed answers by position {answer_spread(items)}")
        return 1 if problems else 0

    if args.cmd == "passages":
        items = load_items(ITEMS)
        cited = sorted({it.passage_id for it in items})
        missing = [pid for pid in cited if pid not in passages]
        if missing:
            print("cited passages that are not in the fetched articles:", ", ".join(missing))
            return 1
        out = ROOT / "seed/quiz/passages.jsonl"
        write_passages(out, [passages[pid] for pid in cited])
        print(f"wrote {len(cited)} passages to {out.relative_to(ROOT)}")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
