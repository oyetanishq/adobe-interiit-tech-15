"""Challenges from the question seed (data/knowledge_base/questions/*.jsonl, docs/assessment/question-bank.md).

Each line is one question. A practical carries ``grading``: ``challenge`` (the challenge.yaml as data),
``files`` (text files by path) and ``binary_files`` (base64 by path). ``unpack`` writes them out as the
challenge folders the rest of the grader reads (see challenges.py), into a private folder of this process.
"""

from __future__ import annotations

import atexit
import base64
import json
import shutil
import tempfile
from pathlib import Path, PurePosixPath
from typing import Any

import yaml


def is_seed(root: Path) -> bool:
	return root.is_dir() and any(root.glob("*.jsonl"))


def practicals(root: Path) -> list[dict[str, Any]]:
	rows: list[dict[str, Any]] = []
	for f in sorted(root.glob("*.jsonl")):
		for line in f.read_text(encoding="utf-8").splitlines():
			if line.strip():
				r = json.loads(line)
				if r.get("grading"):
					rows.append(r)
	return rows


def _safe(rel: str) -> PurePosixPath:
	p = PurePosixPath(rel)
	if p.is_absolute() or ".." in p.parts or not p.parts:
		raise ValueError(f"refusing file path {rel!r}")
	return p


def write(rows: list[dict[str, Any]], out: Path) -> None:
	"""One folder per practical: challenge.yaml (with the record's id and version), statement.md, its files."""
	for r in rows:
		folder = out / str(_safe(r["id"]))
		folder.mkdir(parents=True)
		challenge = {**r["grading"]["challenge"], "id": r["id"], "version": r["version"]}
		(folder / "challenge.yaml").write_text(yaml.safe_dump(challenge, sort_keys=False, allow_unicode=True), encoding="utf-8")
		(folder / "statement.md").write_text(r.get("statement_md") or "", encoding="utf-8")
		for rel, text in (r["grading"].get("files") or {}).items():
			p = folder / str(_safe(rel))
			p.parent.mkdir(parents=True, exist_ok=True)
			p.write_text(text, encoding="utf-8")
		for rel, b64 in (r["grading"].get("binary_files") or {}).items():
			p = folder / str(_safe(rel))
			p.parent.mkdir(parents=True, exist_ok=True)
			p.write_bytes(base64.b64decode(b64))


def unpack(root: Path) -> Path:
	"""The seed's practicals as challenge folders in a new temporary folder, removed when the process exits."""
	out = Path(tempfile.mkdtemp(prefix="grader-challenges-"))
	atexit.register(shutil.rmtree, out, ignore_errors=True)
	try:
		write(practicals(root), out)
	except Exception:
		shutil.rmtree(out, ignore_errors=True)
		raise
	return out
