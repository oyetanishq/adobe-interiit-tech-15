"""File-based job queue on the shared /jobs volume (docs/PLAN.md §11).

Executors have no network, so they cannot read Redis; the queue is a folder
per engine and ``rename()`` provides atomic hand-offs:

    staging/<token>  →  inbox/<token>  →  running/<token>  →  done/<token>
         API              API              executor            executor → coordinator

The executor side is implemented separately (stdlib only) in apps/executor/executor.py.
"""

from __future__ import annotations

import json
import os
import shutil
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

STAGES = ("staging", "inbox", "running", "done")


@dataclass(frozen=True)
class DoneJob:
	token: str
	path: Path

	def result(self) -> dict[str, Any]:
		try:
			return json.loads((self.path / "result.json").read_text())
		except (FileNotFoundError, json.JSONDecodeError):
			return {"status": "crash", "message": "The executor returned no result."}

	def output(self, name: str) -> Path | None:
		p = self.path / "out" / name
		return p if p.is_file() and not p.is_symlink() else None


class JobQueue:
	def __init__(self, root: Path, engines: list[str] | tuple[str, ...]):
		self.root = Path(root)
		self.engines = tuple(engines)

	def ensure(self) -> None:
		for engine in self.engines:
			for stage in STAGES:
				(self.root / engine / stage).mkdir(parents=True, exist_ok=True)

	def dir(self, engine: str, stage: str) -> Path:
		return self.root / engine / stage

	# ── API side ─────────────────────────────────────────────────────────────

	def staging_dir(self, engine: str, token: str) -> Path:
		d = self.dir(engine, "staging") / token
		d.mkdir(parents=True)
		return d

	def submit(self, engine: str, token: str, job: dict[str, Any]) -> None:
		"""Write job.json into the staged folder and publish it atomically."""
		staged = self.dir(engine, "staging") / token
		(staged / "job.json").write_text(json.dumps(job))
		os.rename(staged, self.dir(engine, "inbox") / token)

	def discard_staged(self, engine: str, token: str) -> None:
		shutil.rmtree(self.dir(engine, "staging") / token, ignore_errors=True)

	def depth(self, engine: str) -> int:
		try:
			return sum(1 for _ in os.scandir(self.dir(engine, "inbox")))
		except FileNotFoundError:
			return 0

	# ── coordinator side ─────────────────────────────────────────────────────

	def tokens(self, engine: str, stage: str) -> list[str]:
		try:
			return [e.name for e in os.scandir(self.dir(engine, stage)) if e.is_dir(follow_symlinks=False)]
		except FileNotFoundError:
			return []

	def done(self, engine: str) -> list[DoneJob]:
		return [DoneJob(t, self.dir(engine, "done") / t) for t in self.tokens(engine, "done")]

	def age_s(self, engine: str, stage: str, token: str) -> float:
		try:
			return time.time() - (self.dir(engine, stage) / token).stat().st_mtime
		except FileNotFoundError:
			return 0.0

	def remove(self, engine: str, stage: str, token: str) -> None:
		shutil.rmtree(self.dir(engine, stage) / token, ignore_errors=True)
