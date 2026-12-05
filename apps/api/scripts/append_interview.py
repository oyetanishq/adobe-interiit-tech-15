"""Append interview items to Interview Studio's seed (data/knowledge_base/questions/interview/*.jsonl, docs/assessment/ai-interviewer.md, section 7).

The input is a JSON list of items:

    {"round": "pitch"|"motivation"|"behavioural"|"situational"|"format"|"resume"|"jd"|"explain",
     "id" (templates only: "tpl-..."; others get the next free id),
     "tracks": ["sde"|"aiml"|"chemical"|"finance"|"business"|"any", ...], "competency" (behavioural),
     "formats" (format items), "level" (1-3), "time_s", "title", "statement_md", "slots" (templates),
     "lead_in" (optional, default true),
     "marking": {"criteria": [{"id", "rubric", "checks": [{"id", "earns", "not_enough"}, x2]}, ...2-4],
                 "examples": [{"label": "strong"|"middle"|"weak", "answer", "found": [check ids], "from_task"}, x3]},
     "follow_ups": {"<check id>": "question", ...at most 2}}

Each item is checked by api.interview.items.check (2-4 criteria with 2 checks each, a strong example earning every
check, a middle one some, a weak one at most a quarter, follow-ups naming real checks, slots declared), and its
title must be new. Nothing is written if any item fails. Pitch, motivation, behavioural and situational items go to
hr.jsonl; templates to templates.jsonl; format items to formats.jsonl.

    uv run python scripts/append_interview.py FILE.json [FILE.json ...] [--dry-run]
    uv run python scripts/append_interview.py --remove ID [ID ...]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from api.interview.items import TEMPLATE_ROUNDS, check, content_hash, folder

FILES = {"pitch": "hr", "motivation": "hr", "behavioural": "hr", "situational": "hr", "format": "formats", "resume": "templates", "jd": "templates", "explain": "templates"}
ORDER = {"strong": 0, "middle": 1, "weak": 2}
KEYS = ("round", "tracks", "competency", "formats", "level", "time_s", "title", "statement_md", "slots", "lead_in", "follow_ups")


def seed_dir() -> Path:
    return folder()


def _load(path: Path) -> list[dict[str, Any]]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()] if path.exists() else []


def _write(path: Path, rows: list[dict[str, Any]]) -> None:
    rows.sort(key=lambda r: r["id"])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows), encoding="utf-8")
    print(f"wrote {path}")


def _prefix(it: dict[str, Any]) -> str:
    track = it["tracks"][0] if len(it["tracks"]) == 1 else "any"
    if it["round"] == "behavioural":
        return f"hr-{track}-{it['competency']}"
    if it["round"] == "format":
        return f"fmt-{it['formats'][0].replace('_', '-')}"
    return f"{it['round']}-{track}"


def record(it: dict[str, Any], item_id: str, version: int = 1) -> dict[str, Any]:
    r: dict[str, Any] = {k: it[k] for k in KEYS if it.get(k) not in (None, [], {})}
    r["title"] = it["title"].strip()
    r["statement_md"] = it["statement_md"].strip()
    r["marking"] = {
        "criteria": [
            {"id": c["id"], "rubric": c["rubric"].strip(), "checks": [{"id": ch["id"], "earns": ch["earns"].strip(), "not_enough": ch["not_enough"].strip()} for ch in c["checks"]]}
            for c in it["marking"]["criteria"]
        ],
        "examples": [
            {"label": x["label"], "answer": x["answer"].strip(), "found": list(x["found"]), **({"from_task": True} if x.get("from_task") else {})}
            for x in sorted(it["marking"]["examples"], key=lambda x: ORDER[x["label"]])
        ],
    }
    r["sources"] = it.get("sources") or ["claude-written"]
    r["id"] = item_id
    r["hash"] = content_hash(r)
    r["version"] = version
    return r


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="*", type=Path)
    ap.add_argument("--remove", nargs="*", default=[])
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    where = seed_dir()

    if a.remove:
        left = set(a.remove)
        for path in sorted(where.glob("*.jsonl")):
            rows = _load(path)
            kept = [r for r in rows if r["id"] not in a.remove]
            if len(kept) != len(rows):
                left -= {r["id"] for r in rows}
                _write(path, kept)
        if left:
            print(f"not in the seed: {', '.join(sorted(left))}")
        return

    seed = {name: _load(where / f"{name}.jsonl") for name in set(FILES.values())}
    have = {r["id"]: r for rows in seed.values() for r in rows}
    titles = {r["title"].strip().lower() for r in have.values()}
    problems, out = [], []
    for f in a.files:
        for n, it in enumerate(json.loads(f.read_text(encoding="utf-8"))):
            where_ = f"{f.name}[{n}] {it.get('title')!r}"
            errs = check(it)
            if it.get("round") in TEMPLATE_ROUNDS and not str(it.get("id") or "").startswith("tpl-"):
                errs.append("a template needs an id starting 'tpl-'")
            if it.get("round") not in TEMPLATE_ROUNDS and it.get("id"):
                errs.append("only templates choose their id; leave it out")
            key = str(it.get("title", "")).strip().lower()
            if key in titles and not (it.get("id") and it["id"] in have):
                errs.append("title already used")
            if errs:
                problems.append(f"{where_}: " + "; ".join(errs))
                continue
            titles.add(key)
            out.append(it)
    if problems:
        print("Not written. Fix these first:\n- " + "\n- ".join(problems))
        sys.exit(1)

    added = 0
    for it in out:
        if it.get("id"):
            old = have.get(it["id"])
            r = record(it, it["id"])
            if old:
                if old["hash"] == r["hash"]:
                    continue
                r = record(it, it["id"], old.get("version", 1) + 1)
        else:
            prefix = _prefix(it)
            k = 1
            while f"{prefix}-{k:02d}" in have:
                k += 1
            r = record(it, f"{prefix}-{k:02d}")
        have[r["id"]] = r
        rows = seed[FILES[r["round"]]]
        seed[FILES[r["round"]]] = [x for x in rows if x["id"] != r["id"]] + [r]
        added += 1
    print(f"{added} item(s) ready" + (" (dry run: nothing written)" if a.dry_run else ""))
    if not a.dry_run:
        for name, rows in sorted(seed.items()):
            if rows:
                _write(where / f"{name}.jsonl", rows)


if __name__ == "__main__":
    main()
