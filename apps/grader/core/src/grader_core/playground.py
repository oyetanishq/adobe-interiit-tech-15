"""Playground runs: code sent straight to an executor and its raw output sent back. There's no challenge,
no rubric and no AI feedback.

A run is stored like a submission (same token, status and result keys), with
``challenge_id = "playground:<tool>"``, so the status and result endpoints and the coordinator's
bookkeeping stay shared. The executors run it in the same sandbox as graded work, with
``params["playground"] = True`` so they also report stderr and (for SQL) run any statements in a
throwaway database.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

PREFIX = "playground:"
DATA = Path(__file__).parent / "playground_data"
MAX_SOURCE_BYTES = 256 * 1024
MAX_STDIN_BYTES = 1024 * 1024


@dataclass(frozen=True)
class Tool:
	engine: str  # executor queue
	ext: str
	runner: str
	limits: dict[str, Any]


TOOLS: dict[str, Tool] = {
	"cpp": Tool("cpp", ".cpp", "code", {"std": "c++20", "time_limit_s": 5, "memory_mb": 512, "output_kb": 256}),
	"python": Tool("python", ".py", "code", {"time_limit_s": 5, "memory_mb": 512, "output_kb": 256}),
	"sql": Tool("python", ".sql", "sql", {"time_limit_s": 10, "memory_mb": 1024, "max_rows": 500}),
	"notebook": Tool("python", ".ipynb", "notebook", {"time_limit_s": 30, "memory_mb": 1536}),
}


def datasets() -> list[str]:
	"""Sample databases for SQL (folders of CSV tables), plus "empty"."""
	return ["empty", *sorted(d.name for d in DATA.iterdir() if d.is_dir())] if DATA.is_dir() else ["empty"]


def job_params(tool: str, stdin: str = "", dataset: str = "empty") -> dict[str, Any]:
	t = TOOLS[tool]
	params: dict[str, Any] = {**t.limits, "runner": t.runner, "playground": True}
	if t.runner == "code":
		params["tests"] = [{"id": "run", "group": "run", "input": stdin}]
	elif t.runner == "sql":
		folder = DATA / dataset
		files = {p.name: p.read_text() for p in sorted(folder.glob("*.csv"))} if dataset != "empty" and folder.is_dir() else {}
		params["datasets"] = {"run": files}
	elif t.runner == "notebook":
		params["extract"] = []
	return params


def is_run(challenge_id: str) -> bool:
	return challenge_id.startswith(PREFIX)


def output(tool: str, model: dict[str, Any]) -> dict[str, Any]:
	"""What the playground page shows, from the executor's model.json (untrusted: copy known fields only)."""
	t = TOOLS[tool]
	if t.runner == "code":
		test = next((x for x in model.get("tests") or [] if isinstance(x, dict)), {})
		return {
			"kind": "program",
			"language": tool,
			"version": model.get("app_version"),
			"compiled": bool(model.get("compiled")),
			"diagnostics": str(model.get("diagnostics") or "")[:20_000],
			"status": test.get("status") if test else None,
			"exit_code": test.get("exit_code"),
			"signal": test.get("signal"),
			"time_ms": test.get("time_ms"),
			"memory_mb": test.get("max_rss_mb"),
			"stdout": str(test.get("stdout") or "")[:256 * 1024],
			"stderr": str(test.get("stderr") or test.get("error") or "")[:16_000],
		}
	if t.runner == "sql":
		r = next((x for x in model.get("results") or [] if isinstance(x, dict)), {})
		return {
			"kind": "sql",
			"version": model.get("app_version"),
			"status": r.get("status"),
			"error": str(r.get("error") or "")[:4000] or None,
			"columns": [str(c) for c in r.get("columns") or []],
			"rows": [row for row in (r.get("rows") or []) if isinstance(row, list)][:500],
			"truncated": bool(r.get("truncated")),
			"statements": [s for s in r.get("statements") or [] if isinstance(s, dict)][:200],
			"time_ms": r.get("time_ms"),
		}
	cells = []
	for c in model.get("cells") or []:
		if isinstance(c, dict):
			images = [i for i in c.get("images") or [] if isinstance(i, str) and i.startswith("data:image/png;base64,")][:3]
			cells.append(
				{
					"index": c.get("index"),
					"status": c.get("status"),
					"output": str(c.get("output") or "")[:6000],
					"result": str(c.get("result") or "")[:6000] or None,
					"error": str(c.get("error") or "")[:4000] or None,
					"images": images,
				}
			)
	return {"kind": "notebook", "version": model.get("app_version"), "completed": bool(model.get("completed")), "cells": cells}
