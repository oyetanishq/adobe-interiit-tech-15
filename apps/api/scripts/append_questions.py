"""Append hand-written or Claude-written MCQs to the question seed (data/seed/questions/<domain>.jsonl).

Input: a JSON array, one object per question, as the writers produce it:

    {"level": 1|2|3, "module_id": str|null, "title": str, "stem": str, "options": [4 x str], "correct_index": 0-3,
     "explanation": str, "objective": str, "cognitive_action": str}

For each question this script:
- checks it: 4 distinct options, a correct index, a level 1-3, a module_id that belongs to the topic, a title not
  already used in the topic;
- moves the correct option so the answers of one run are spread evenly over A-D (the other options keep their order);
- gives it the next free id, `mcq-<domain>-<topic-slug>-l<level>-<nn>`;
- writes a complete seed record with its content hash and version 1, in the same shape as questions_to_seed.py.

Note: questions_to_seed.py rebuilds <domain>.jsonl from the generator's bank, so a later run of it drops what
this script appended (docs/question-bank.md).

    uv run python scripts/append_questions.py --topic aiml_math_statistics.probability_basics FILE.json [--dry-run]
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from questions_to_seed import content_hash  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
SEED = ROOT / "data" / "seed"
ACTIONS = {"remember", "understand", "apply", "analyze", "evaluate", "create"}
LETTERS = "ABCD"


def _topic(topic_id: str) -> tuple[str, dict[str, str], list[str]]:
    for dom in sorted((SEED / "roadmap" / "domains").iterdir()):
        topics = {r["topic_id"]: r for r in csv.DictReader((dom / "topics.csv").open())}
        if topic_id in topics:
            mods = [r["module_id"] for r in csv.DictReader((dom / "modules.csv").open()) if r["topic_id"] == topic_id]
            return dom.name, topics[topic_id], mods
    raise SystemExit(f"unknown topic {topic_id}")


def statement(title: str, stem: str, options: list[str]) -> str:
    lines = [f"# {title}", "", stem.strip(), ""]
    lines += [f"- **{LETTERS[i]}** — {o.strip()}" for i, o in enumerate(options)]
    return "\n".join(lines) + "\n"


def check(q: dict[str, Any], modules: list[str]) -> list[str]:
    errs = []
    opts = q.get("options") or []
    if len(opts) != 4 or len({o.strip().lower() for o in opts}) != 4:
        errs.append("needs 4 distinct options")
    if q.get("correct_index") not in (0, 1, 2, 3):
        errs.append("correct_index must be 0-3")
    if q.get("level") not in (1, 2, 3):
        errs.append("level must be 1-3")
    if q.get("module_id") and q["module_id"] not in modules:
        errs.append(f"module_id {q['module_id']} is not a module of this topic")
    if q.get("cognitive_action") not in ACTIONS:
        errs.append(f"cognitive_action {q.get('cognitive_action')!r}")
    for key in ("title", "stem", "explanation", "objective"):
        if not str(q.get(key) or "").strip():
            errs.append(f"missing {key}")
    if any(re.search(r"\b(all|none) of the above\b", o, re.I) for o in opts):
        errs.append("'all/none of the above' option")
    return errs


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("file", type=Path)
    ap.add_argument("--topic", required=True)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    domain, topic, modules = _topic(a.topic)
    seed_file = SEED / "questions" / f"{domain}.jsonl"
    rows = [json.loads(line) for line in seed_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    ids = {r["id"] for r in rows}
    titles = {r["title"].strip().lower() for r in rows if r["topic_id"] == a.topic}
    slug = a.topic.split(".", 1)[1].replace("_", "-")

    new = json.loads(a.file.read_text(encoding="utf-8"))
    out, problems = [], []
    for n, q in enumerate(new):
        errs = check(q, modules)
        if q.get("title", "").strip().lower() in titles:
            errs.append("title already used in this topic")
        if errs:
            problems.append(f"#{n} {q.get('title')!r}: " + "; ".join(errs))
            continue
        titles.add(q["title"].strip().lower())
        # spread the answers evenly: the n-th kept question's answer goes to A, B, C, D in turn
        target = len(out) % 4
        opts = [o for i, o in enumerate(q["options"]) if i != q["correct_index"]]
        opts.insert(target, q["options"][q["correct_index"]])
        k = 1
        while (qid := f"mcq-{domain}-{slug}-l{q['level']}-{k:02d}") in ids:
            k += 1
        ids.add(qid)
        r = {
            "id": qid,
            "version": 1,
            "hash": "",
            "domain": domain,
            "skill_id": topic["skill_id"],
            "topic_id": a.topic,
            "topic_name": topic["name"],
            "module_id": q.get("module_id") or None,
            "kind": "mcq",
            "software": "mcq",
            "level": q["level"],
            "title": q["title"].strip(),
            "statement_md": statement(q["title"].strip(), q["stem"], opts),
            "options": [{"id": LETTERS[i], "text": o.strip()} for i, o in enumerate(opts)],
            "difficulty": None,
            "languages": [],
            "answer": {"correct_option_id": LETTERS[target], "explanation": q["explanation"].strip()},
            "marking": None,
            "editorial_md": None,
            "objective": q["objective"].strip(),
            "cognitive_action": q["cognitive_action"],
            "references": [],
            "sources": ["claude-written from the topic and module titles"],
            "grading": None,
        }
        r["hash"] = content_hash(r)
        out.append(r)

    for p in problems:
        print("SKIPPED", p)
    print(f"{len(out)} new questions for {a.topic} ({len(problems)} skipped)")
    if a.dry_run or not out:
        return
    rows += out
    rows.sort(key=lambda r: r["id"])
    seed_file.write_text("".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows), encoding="utf-8")
    print(f"wrote {seed_file.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
