"""Question bank folders → seed JSON (docs/assessment/question-bank.md).

Reads a bank in the question generator's layout (index.json, and one folder per question with question.yaml,
statement.md, answer.yaml / marking.yaml / challenge.yaml and the grader's files) and writes one self-contained
record per question to <out>/<domain>.jsonl. A record carries everything:

- what a student sees: title, statement, options, languages, difficulty, level;
- what stays on the server: the MCQ answer and explanation, a written task's marking guide;
- `grading` for practicals: the grading rules (challenge.yaml as data) and every file the grader needs (test
  cases, datasets, expected outputs, reference solutions, starter files). Text files are kept as text, anything
  else as base64. The grader unpacks the challenge folders from it at startup (grader_core/seed.py).

Each record has a content hash. Run again and a question whose content changed gets version + 1 (the grader
reports the version, so the API can tell when the two are out of step); an unchanged one keeps its version.

    uv run python scripts/questions_to_seed.py                       # the generator's out/ → data/knowledge_base/questions
    uv run python scripts/questions_to_seed.py --bank DIR --out DIR  # any bank in this layout
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[3]
GENERATOR = ROOT.parent / "adobe-final-boss" / "question-generation" / "out"
DOMAINS = ("sde", "aiml", "cbf", "chemical")
# written from the record's own fields, so not repeated among the grader's files
FROM_FIELDS = {"challenge.yaml", "statement.md"}
KIND = {"mcq": "mcq", "manual": "written"}


def _yaml(path: Path) -> Any:
    return yaml.safe_load(path.read_text(encoding="utf-8")) if path.is_file() else None


def _text(path: Path) -> str | None:
    return path.read_text(encoding="utf-8") if path.is_file() else None


def _files(folder: Path) -> tuple[dict[str, str], dict[str, str]]:
    """Every file under the question's folder, by path: text as is, other files as base64."""
    text: dict[str, str] = {}
    binary: dict[str, str] = {}
    for p in sorted(folder.rglob("*")):
        rel = p.relative_to(folder).as_posix()
        if not p.is_file() or rel in FROM_FIELDS or p.name.startswith("."):
            continue
        raw = p.read_bytes()
        try:
            text[rel] = raw.decode("utf-8")
        except UnicodeDecodeError:
            binary[rel] = base64.b64encode(raw).decode("ascii")
    return text, binary


def _level(qid: str, meta: dict[str, Any]) -> int | None:
    m = re.search(r"-l(\d)-\d+$", qid)
    if m:
        return int(m.group(1))
    lv = str(meta.get("level") or "")
    return int(lv[1:]) if re.fullmatch(r"L\d", lv) else None


def _domain(qid: str) -> str:
    part = qid.split("-")[1] if qid.count("-") >= 2 else ""
    return part if part in DOMAINS else "other"


def content_hash(record: dict[str, Any]) -> str:
    body = {k: v for k, v in record.items() if k not in ("version", "hash")}
    if body.get("grading"):
        body["grading"] = {**body["grading"], "challenge": {k: v for k, v in body["grading"]["challenge"].items() if k != "version"}}
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def record(root: Path, entry: dict[str, Any], meta: dict[str, Any]) -> dict[str, Any] | None:
    statement_path = root / entry["statement"]
    folder = statement_path.parent
    q = _yaml(root / entry["metadata"]) if entry.get("metadata") else {}
    q = q or {}
    software = entry["software"]
    topic = entry["topic"] if "." in entry["topic"] else f"{entry['skill']}.{entry['topic']}"
    out: dict[str, Any] = {
        "id": entry["id"],
        "version": 1,
        "hash": "",
        "domain": _domain(entry["id"]),
        "skill_id": entry["skill"],
        "topic_id": topic,
        "topic_name": entry.get("topic_name"),
        "kind": KIND.get(software, "practical"),
        "software": software,
        "level": _level(entry["id"], meta),
        "title": q.get("title") or meta.get("title") or entry.get("topic_name") or entry["id"],
        "statement_md": _text(statement_path) or "",
        "options": [{"id": str(o["id"]), "text": str(o["text"])} for o in q.get("options") or []],
        "difficulty": None,
        "languages": [],
        "answer": None,
        "marking": None,
        "editorial_md": _text(folder / "editorial.md"),
        "objective": meta.get("objective"),
        "cognitive_action": meta.get("cognitive_action"),
        "references": q.get("references") or entry.get("references") or [],
        "sources": meta.get("sources") or [],
        "grading": None,
    }
    if software == "mcq":
        a = _yaml(folder / "answer.yaml") or {}
        if not out["options"] or a.get("correct_option_id") is None:
            return None  # an MCQ without options or an answer can't be asked
        out["answer"] = {"correct_option_id": str(a["correct_option_id"]), "explanation": a.get("explanation")}
    elif software == "manual":
        out["marking"] = _yaml(folder / "marking.yaml")
    if entry.get("spec"):
        challenge = _yaml(root / entry["spec"])
        if not isinstance(challenge, dict):
            raise SystemExit(f"{entry['id']}: unreadable {entry['spec']}")
        out["difficulty"] = challenge.get("difficulty")
        out["languages"] = [str(x) for x in challenge.get("languages") or []]
        text, binary = _files(folder)
        out["grading"] = {"challenge": challenge, "files": text, "binary_files": binary}
    return out


def convert(bank: Path, out: Path, meta_file: Path | None = None) -> dict[str, Any]:
    index = json.loads((bank / "index.json").read_text())
    meta: dict[str, dict[str, Any]] = {}
    if meta_file and meta_file.is_file():
        for line in meta_file.read_text().splitlines():
            if line.strip():
                r = json.loads(line)
                meta[r["id"]] = r
    # the versions already in the seed, so an unchanged question keeps its own
    before: dict[str, tuple[str, int]] = {}
    for f in out.glob("*.jsonl"):
        for line in f.read_text().splitlines():
            if line.strip():
                r = json.loads(line)
                before[r["id"]] = (r["hash"], r["version"])

    by_domain: dict[str, list[dict[str, Any]]] = defaultdict(list)
    skipped: list[str] = []
    changed = 0
    for e in index:
        r = record(bank, e, meta.get(e["id"], {}))
        if r is None:
            skipped.append(e["id"])
            continue
        r["hash"] = content_hash(r)
        old = before.get(r["id"])
        if old is None:
            r["version"] = int((r["grading"] or {}).get("challenge", {}).get("version") or 1)
        elif old[0] == r["hash"]:
            r["version"] = old[1]
        else:
            r["version"] = old[1] + 1
            changed += 1
        if r["grading"]:
            r["grading"]["challenge"]["version"] = r["version"]
        by_domain[r["domain"]].append(r)

    out.mkdir(parents=True, exist_ok=True)
    for f in out.glob("*.jsonl"):
        if f.stem not in by_domain:
            f.unlink()
    for domain, rows in by_domain.items():
        rows.sort(key=lambda r: r["id"])
        (out / f"{domain}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows))

    kinds = Counter((r["domain"], r["kind"]) for rows in by_domain.values() for r in rows)
    topics = Counter(r["topic_id"] for rows in by_domain.values() for r in rows)
    lines = ["# Question seed report", "", f"From `{bank}`.", "", "| Domain | MCQ | Written | Practical | Topics |", "|---|---|---|---|---|"]
    for d in sorted(by_domain):
        n_topics = len({r["topic_id"] for r in by_domain[d]})
        lines.append(f"| {d} | {kinds[(d, 'mcq')]} | {kinds[(d, 'written')]} | {kinds[(d, 'practical')]} | {n_topics} |")
    lines += ["", f"Skipped (no options or no answer): {len(skipped)}" + (f": {', '.join(skipped[:20])}" if skipped else ""), "",
              "## Questions per topic", "", *[f"- `{t}`: {n}" for t, n in sorted(topics.items())]]
    (out / "report.md").write_text("\n".join(lines) + "\n")
    return {"questions": sum(len(v) for v in by_domain.values()), "changed": changed, "skipped": len(skipped),
            "domains": {d: len(v) for d, v in sorted(by_domain.items())}}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--bank", type=Path, default=GENERATOR / "bank", help="a bank folder with index.json")
    ap.add_argument("--meta", type=Path, default=GENERATOR / "json" / "all.jsonl", help="the generator's JSON (objective, sources)")
    ap.add_argument("--out", type=Path, default=ROOT / "data" / "knowledge_base" / "questions")
    args = ap.parse_args()
    print(convert(args.bank, args.out, args.meta))
    if args.out == ROOT / "data" / "knowledge_base" / "questions":
        # the generator tags questions with each domain's own copy of a shared skill: move them back to the
        # shared topic (docs/roadmap/shared-skills.md)
        from apply_shared_topics import apply

        print(apply()["questions"])


if __name__ == "__main__":
    main()
