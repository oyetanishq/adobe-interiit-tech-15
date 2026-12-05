"""The built task folders through the real grading code, without Docker: the grader's own `load_challenge` reads
each folder, the executor's `sql_kernel.py` runs the query in a fresh process per dataset (as the executor does,
from kernel.json and query.sql in a scratch folder), and the grader's `sql_facts` marks the result.

The reference must earn every fact (runs, columns, rows on every dataset); every trap must lose the rows fact.
What this skips is only the transport: the coordinator's queue and the executor's container.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from .validate import REPO  # first: it puts the grader's package on sys.path

# isort: split
from grader_core.challenges import load_challenge
from grader_core.facts.sql import sql_facts

KERNEL = REPO / "apps" / "executor" / "engines" / "python" / "sql_kernel.py"


def kernel(datasets: list[Path], query: str, max_rows: int, memory_mb: int = 512) -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        for p in datasets:
            shutil.copy(p, work / p.name)
        (work / "query.sql").write_text(query, encoding="utf-8")
        (work / "kernel.json").write_text(json.dumps({"tables": [p.name for p in datasets], "max_rows": max_rows, "duckdb_memory_mb": memory_mb}))
        proc = subprocess.run([sys.executable, str(KERNEL)], cwd=work, capture_output=True, text=True, timeout=60, check=False)
    if proc.returncode != 0:
        return {"status": "runtime_error", "error": proc.stderr.strip()[-500:]}
    out = json.loads(proc.stdout)
    if out.get("error"):
        return {"status": "runtime_error", "error": out["error"]}
    return {"status": "ok", "columns": out["columns"], "rows": out["rows"], "truncated": out["truncated"]}


def grade(folder: Path, query: str) -> dict[str, Any]:
    ch = load_challenge(folder)
    max_rows = int(ch.definition.engine.get("max_rows", 1000))
    results = [{"group": g, **kernel(files, query, max_rows)} for g, files in ch.datasets.items()]
    return sql_facts({"results": results}, ch)


def sample_print(folder: Path, query: str) -> dict[str, Any]:
    """A query's sample result as the executor returns it, fingerprinted as the case room matches traps."""
    from api.stories import fingerprint

    ch = load_challenge(folder)
    out = kernel(ch.datasets["sample"], query, int(ch.definition.engine.get("max_rows", 1000)))
    return fingerprint(out.get("columns") or [], out.get("rows") or [])


def full_marks(f: dict[str, Any]) -> bool:
    return bool(f["sql.runs"] and f["sql.columns"] and f["sql.rows"]["passed"] == f["sql.rows"]["total"])
