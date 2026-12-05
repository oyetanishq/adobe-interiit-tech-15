"""Append hands-on tasks (code, notebook, sql, dwsim, freecad, openfoam) to the question seed (data/knowledge_base/questions/<domain>.jsonl).

Each argument is a task folder in the question generator's bank layout (question.yaml, challenge.yaml,
statement.md, editorial.md and the grader's files: cases/, data/, starter/, expected/, reference/), as
apps/executor/templates shows. question.yaml may also carry `objective`, `cognitive_action` and `module_id`.
Non-text files (a reference .dwxmz, .FCStd or case .zip) go into the record's binary_files as base64.

The record is built by questions_to_seed.record, so it has the same shape as every other practical. This script
checks that the id is new, the topic and module exist, and the rubric's marks sum to 100. The grader checks the
rest when it starts (it refuses an invalid challenge), so restart it and grade the reference solution afterwards.

Note: questions_to_seed.py rebuilds <domain>.jsonl from the generator's bank, so a later run of it drops what
this script appended (docs/assessment/question-bank.md).

    uv run python scripts/append_practicals.py TASK_DIR [TASK_DIR ...] [--dry-run]
    uv run python scripts/append_practicals.py --remove ID [ID ...]      # take appended tasks out again
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from questions_to_seed import _files, content_hash, record  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
KB = ROOT / "data" / "knowledge_base"
SOFTWARE = {"code", "notebook", "sql", "dwsim", "freecad", "openfoam"}
DIFFICULTY = {"beginner", "beginner-intermediate", "intermediate"}
ACTIONS = {"remember", "understand", "apply", "analyze", "evaluate", "create"}


def _roadmap(domain: str) -> tuple[dict[str, dict[str, str]], dict[str, str]]:
    dom = KB / "domains" / domain
    topics = {r["topic_id"]: r for r in csv.DictReader((dom / "topics.csv").open())}
    modules = {r["module_id"]: r["topic_id"] for r in csv.DictReader((dom / "modules.csv").open())}
    return topics, modules


def build(folder: Path) -> dict[str, Any]:
    q = yaml.safe_load((folder / "question.yaml").read_text(encoding="utf-8"))
    ch = yaml.safe_load((folder / "challenge.yaml").read_text(encoding="utf-8"))
    qid = folder.name
    if q.get("id") != qid or ch.get("id") != qid:
        raise SystemExit(f"{qid}: the folder name, question.yaml id and challenge.yaml id must be the same")
    if ch.get("software") not in SOFTWARE:
        raise SystemExit(f"{qid}: software {ch.get('software')!r} (only {sorted(SOFTWARE)})")
    marks = sum(int(c.get("marks") or 0) for c in ch.get("rubric") or [])
    if marks != 100:
        raise SystemExit(f"{qid}: rubric marks sum to {marks}, not 100")
    loose = [c.get("id") for c in ch.get("rubric") or [] if c.get("check") == "tolerance" and "tolerance" not in c]
    if loose:  # without one the grader uses 1e-9, which fails correct answers that differ in the last digits
        raise SystemExit(f"{qid}: tolerance checks without a tolerance: {', '.join(map(str, loose))}")
    if ch.get("difficulty") not in DIFFICULTY:  # the grader refuses to start on any other value
        raise SystemExit(f"{qid}: difficulty {ch.get('difficulty')!r} (one of {sorted(DIFFICULTY)})")
    if q.get("cognitive_action") not in ACTIONS:
        raise SystemExit(f"{qid}: cognitive_action {q.get('cognitive_action')!r}")
    text, _ = _files(folder)  # binary files (a .FCStd or .dwxmz is a zip) can hold \r\n bytes by chance
    crlf = [rel for rel, body in text.items() if "\r\n" in body]
    if crlf:  # the seed keeps text files as text and the grader would write them back with \n
        raise SystemExit(f"{qid}: CRLF line endings in {', '.join(crlf)}")
    domain = qid.split("-")[1]
    topics, modules = _roadmap(domain)
    topic_id = f"{q['skill']}.{q['topic']}"
    if topic_id not in topics:
        raise SystemExit(f"{qid}: unknown topic {topic_id}")
    module_id = q.get("module_id") or None
    if module_id and modules.get(module_id) != topic_id:
        raise SystemExit(f"{qid}: module_id {module_id} is not a module of {topic_id}")
    entry = {
        "id": qid,
        "skill": q["skill"],
        "topic": topic_id,
        "topic_name": topics[topic_id]["name"],
        "software": ch["software"],
        "spec": f"{qid}/challenge.yaml",
        "statement": f"{qid}/statement.md",
        "metadata": f"{qid}/question.yaml",
    }
    meta = {"objective": q.get("objective"), "cognitive_action": q["cognitive_action"],
            "sources": ["written from the topic name and description"]}
    r = record(folder.parent, entry, meta)
    assert r is not None
    r["module_id"] = module_id
    r["domain"] = domain  # questions_to_seed only knows the generator's four domains; "core" is ours
    if q.get("story"):  # a chapter of a SQL story case (docs/assessment/sql-game/sql-story-questions.md); its hints stay on the server
        r["story"] = q["story"]
    r["version"] = 1
    r["grading"]["challenge"]["version"] = 1
    r["hash"] = content_hash(r)
    return r


def _write(seed_file: Path, rows: list[dict[str, Any]]) -> None:
    rows.sort(key=lambda r: r["id"])
    seed_file.write_text("".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows), encoding="utf-8")
    print(f"wrote {seed_file.relative_to(ROOT)}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("folders", nargs="*", type=Path)
    ap.add_argument("--remove", nargs="*", default=[])
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    if a.remove:
        # look in every seed file: an id names the domain the item was written for, which may not be the file it
        # lives in now (shared topics moved e.g. code-aiml-sql-* into core.jsonl)
        left = set(a.remove)
        for seed_file in sorted((KB / "questions").glob("*.jsonl")):
            rows = [json.loads(x) for x in seed_file.read_text(encoding="utf-8").splitlines() if x.strip()]
            kept = [r for r in rows if r["id"] not in a.remove]
            if len(kept) != len(rows):
                left -= {r["id"] for r in rows}
                print(f"removed {len(rows) - len(kept)} from {seed_file.stem}")
                _write(seed_file, kept)
        if left:
            print(f"not in the seed: {', '.join(sorted(left))}")
        return

    new = [build(f.resolve()) for f in a.folders]
    for domain in sorted({r["domain"] for r in new}):
        seed_file = KB / "questions" / f"{domain}.jsonl"
        rows = [json.loads(x) for x in seed_file.read_text(encoding="utf-8").splitlines() if x.strip()]
        ids = {r["id"] for r in rows}
        mine = [r for r in new if r["domain"] == domain]
        clash = [r["id"] for r in mine if r["id"] in ids]
        if clash:
            raise SystemExit(f"already in the seed: {', '.join(clash)}")
        for r in mine:
            print(f"{r['id']}: {r['title']} ({len(r['grading']['files'])} text files, {len(r['grading'].get('binary_files') or {})} binary: {', '.join(sorted(r['grading'].get('binary_files') or {}))})")
        if not a.dry_run:
            _write(seed_file, rows + mine)


if __name__ == "__main__":
    main()
