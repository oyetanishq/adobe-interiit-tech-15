"""Append written-answer items to the question seed (data/knowledge_base/questions/<domain>.jsonl).

The input is a JSON list of items:

    {"topic_id", "level" (1-3), "module_id" (or null), "title", "objective", "cognitive_action",
     "task_md" (the task body, without title or rubric),
     "criteria": [{"id", "rubric", "checks": [{"id", "earns", "not_enough"}, ...]}, ...],
     "examples": [{"label": "strong"|"middle"|"weak", "answer", "found": [check ids]}, ...]}

Each becomes a record like the generator's written items (kind "written", software "manual"): the statement is
the title, the task and a "Reviewer rubric" list; `marking` holds the criteria and the three examples the grader
shows the model (api/llm.py: grade_written). The script checks the shape (2-4 criteria with 2 checks each, a
strong example that earns every check, a middle one that earns some, a weak one that earns at most a quarter),
the topic and module, and that the title is new in its topic; it gives the next free id and writes the hash.

Note: questions_to_seed.py rebuilds <domain>.jsonl from the generator's bank, so a later run of it drops what
this script appended (docs/assessment/question-bank.md).

    uv run python scripts/append_written.py FILE.json [FILE.json ...] [--dry-run]
    uv run python scripts/append_written.py --remove ID [ID ...]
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
KB = ROOT / "data" / "knowledge_base"
ACTIONS = {"remember", "understand", "apply", "analyze", "evaluate", "create"}
SNAKE = re.compile(r"^[a-z0-9_]+$")
NOTE = "Written from the topic name, description and module title. A second agent marked the examples blind."


def _roadmap(domain: str) -> tuple[dict[str, dict[str, str]], dict[str, str]]:
    dom = KB / "domains" / domain
    topics = {r["topic_id"]: r for r in csv.DictReader((dom / "topics.csv").open())}
    modules = {r["module_id"]: r["topic_id"] for r in csv.DictReader((dom / "modules.csv").open())}
    return topics, modules


def check(it: dict[str, Any], topics: dict[str, Any], modules: dict[str, str]) -> list[str]:
    e = []
    if it.get("topic_id") not in topics:
        e.append(f"unknown topic {it.get('topic_id')}")
    if it.get("level") not in (1, 2, 3):
        e.append("level must be 1-3")
    if it.get("module_id") and modules.get(it["module_id"]) != it.get("topic_id"):
        e.append(f"module_id {it['module_id']} is not a module of the topic")
    if it.get("cognitive_action") not in ACTIONS:
        e.append(f"cognitive_action {it.get('cognitive_action')!r}")
    for k in ("title", "objective", "task_md"):
        if not str(it.get(k) or "").strip():
            e.append(f"missing {k}")
    crit = it.get("criteria") or []
    if not 2 <= len(crit) <= 4:
        e.append("needs 2-4 criteria")
    ids: list[str] = []
    for c in crit:
        if not SNAKE.match(str(c.get("id", ""))) or not str(c.get("rubric") or "").strip():
            e.append(f"criterion {c.get('id')!r} needs a snake_case id and a rubric")
        if len(c.get("checks") or []) != 2:
            e.append(f"criterion {c.get('id')} needs exactly 2 checks")
        for ch in c.get("checks") or []:
            cid = str(ch.get("id", ""))
            if not cid.startswith(f"{c.get('id')}.") or not ch.get("earns") or not ch.get("not_enough"):
                e.append(f"check {cid!r} needs '<criterion>.<name>', earns and not_enough")
            ids.append(cid)
    if len(ids) != len(set(ids)):
        e.append("duplicate check ids")
    ex = {x.get("label"): x for x in it.get("examples") or []}
    if set(ex) != {"strong", "middle", "weak"} or len(it.get("examples") or []) != 3:
        e.append("examples must be one strong, one middle, one weak")
    else:
        for x in ex.values():
            if any(f not in ids for f in x.get("found") or []) or not str(x.get("answer") or "").strip():
                e.append(f"{x['label']} example: an answer, and found ids that exist")
        if set(ex["strong"]["found"]) != set(ids):
            e.append("the strong example must earn every check")
        if not 1 <= len(set(ex["middle"]["found"])) < len(ids):
            e.append("the middle example must earn some checks, not all")
        if len(set(ex["weak"]["found"])) > len(ids) / 4:
            e.append("the weak example earns more than a quarter")
    return e


def statement(it: dict[str, Any]) -> str:
    rubric = "\n".join(f"- {c['rubric'].strip()}" for c in it["criteria"])
    return f"# {it['title'].strip()}\n\n{it['task_md'].strip()}\n\n## Reviewer rubric\n\n{rubric}\n"


def record(it: dict[str, Any], topic: dict[str, str], qid: str) -> dict[str, Any]:
    order = {"strong": 0, "middle": 1, "weak": 2}
    r = {
        "id": qid,
        "version": 1,
        "hash": "",
        "domain": qid.split("-")[1],
        "skill_id": topic["skill_id"],
        "topic_id": it["topic_id"],
        "topic_name": topic["name"],
        "module_id": it.get("module_id") or None,
        "kind": "written",
        "software": "manual",
        "level": it["level"],
        "title": it["title"].strip(),
        "statement_md": statement(it),
        "options": [],
        "difficulty": None,
        "languages": [],
        "answer": None,
        "marking": {
            "criteria": [
                {"id": c["id"], "rubric": c["rubric"].strip(),
                 "checks": [{"id": ch["id"], "earns": ch["earns"].strip(), "not_enough": ch["not_enough"].strip()} for ch in c["checks"]]}
                for c in it["criteria"]
            ],
            "examples": [
                {"label": x["label"], "answer": x["answer"].strip(), "found": list(x["found"])}
                for x in sorted(it["examples"], key=lambda x: order[x["label"]])
            ],
            "note": NOTE,
            "status": "draft",
            "version": 1,
        },
        "editorial_md": None,
        "objective": it["objective"].strip(),
        "cognitive_action": it["cognitive_action"],
        "references": [],
        "sources": ["written from the topic name, description and module titles"],
        "grading": None,
    }
    if it.get("story"):  # set in a SQL story case (docs/assessment/sql-game/sql-story-questions.md): {case_id, case_title, after_chapter}
        r["story"] = it["story"]
    r["hash"] = content_hash(r)
    return r


def _load(seed_file: Path) -> list[dict[str, Any]]:
    return [json.loads(x) for x in seed_file.read_text(encoding="utf-8").splitlines() if x.strip()]


def _write(seed_file: Path, rows: list[dict[str, Any]]) -> None:
    rows.sort(key=lambda r: r["id"])
    seed_file.write_text("".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows), encoding="utf-8")
    print(f"wrote {seed_file.relative_to(ROOT)}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="*", type=Path)
    ap.add_argument("--remove", nargs="*", default=[])
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    if a.remove:
        # every seed file: an id names the domain an item was written for, not always the file it lives in now
        left = set(a.remove)
        for seed_file in sorted((KB / "questions").glob("*.jsonl")):
            rows = _load(seed_file)
            kept = [r for r in rows if r["id"] not in a.remove]
            if len(kept) != len(rows):
                left -= {r["id"] for r in rows}
                print(f"removed {len(rows) - len(kept)} from {seed_file.stem}")
                _write(seed_file, kept)
        if left:
            print(f"not in the seed: {', '.join(sorted(left))}")
        return

    items = [it for f in a.files for it in json.loads(f.read_text(encoding="utf-8"))]
    by_domain: dict[str, list[dict[str, Any]]] = {}
    for it in items:
        by_domain.setdefault(str(it.get("topic_id", "")).split("_", 1)[0], []).append(it)
    problems = []
    for domain, mine in sorted(by_domain.items()):
        topics, modules = _roadmap(domain)
        seed_file = KB / "questions" / f"{domain}.jsonl"
        rows = _load(seed_file)
        ids = {r["id"] for r in rows}
        titles = {(r["topic_id"], r["title"].strip().lower()) for r in rows}
        out = []
        for it in mine:
            errs = check(it, topics, modules)
            key = (it.get("topic_id"), str(it.get("title", "")).strip().lower())
            if key in titles:
                errs.append("title already used in this topic")
            if errs:
                problems.append(f"{it.get('topic_id')} {it.get('title')!r}: " + "; ".join(errs))
                continue
            titles.add(key)
            slug = it["topic_id"].split(".", 1)[1].replace("_", "-")
            k = 1
            while (qid := f"manual-{domain}-{slug}-l{it['level']}-{k:02d}") in ids:
                k += 1
            ids.add(qid)
            out.append(record(it, topics[it["topic_id"]], qid))
        print(f"{domain}: {len(out)} new written items")
        if out and not a.dry_run and not problems:
            _write(seed_file, rows + out)
    for p in problems:
        print("PROBLEM", p)
    if problems:
        raise SystemExit(f"{len(problems)} items have problems; nothing was written")


if __name__ == "__main__":
    main()
