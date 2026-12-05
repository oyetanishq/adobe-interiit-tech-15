"""The question bank's seed (data/knowledge_base/questions/*.jsonl, docs/assessment/question-bank.md): one source, two readers.

- `sync` writes it into the `questions` table at startup (only rows whose content hash changed, and it removes
  questions the seed no longer has). api.bank reads the table.
- The practical grader reads the same files itself (apps/grader/core/src/grader_core/seed.py): it makes no
  outside calls, so it is given the seed folder, not the database.

The seed is made by scripts/questions_to_seed.py from the question generator's output.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from psycopg.types.json import Jsonb

from api.config import get_settings

log = logging.getLogger(__name__)


def records(seed: Path | str | None = None) -> list[dict[str, Any]]:
    folder = Path(seed or get_settings().questions_dir)
    out: list[dict[str, Any]] = []
    for f in sorted(folder.glob("*.jsonl")):
        out += [json.loads(line) for line in f.read_text(encoding="utf-8").splitlines() if line.strip()]
    return out


def sync(db: Any, seed: Path | str | None = None) -> dict[str, int]:
    """Make the table match the seed. A missing seed folder changes nothing (a misconfigured path must not wipe it)."""
    folder = Path(seed or get_settings().questions_dir)
    if not folder.is_dir():
        log.warning("question seed %s not found: the questions table is left as it is", folder)
        return {"written": 0, "removed": 0, "total": db.execute("SELECT count(*) AS n FROM questions").fetchone()["n"]}
    rows = records(folder)
    have = {r["id"]: r["hash"] for r in db.execute("SELECT id, hash FROM questions").fetchall()}
    written = 0
    with db.transaction():
        for r in rows:
            if have.get(r["id"]) == r["hash"]:
                continue
            grading = r.get("grading")
            body = {k: v for k, v in r.items() if k != "grading"}
            db.execute(
                "INSERT INTO questions (id, version, hash, domain, topic_id, kind, software, level, title, record, grading, updated_at) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, now()) "
                "ON CONFLICT (id) DO UPDATE SET version = EXCLUDED.version, hash = EXCLUDED.hash, domain = EXCLUDED.domain, "
                "topic_id = EXCLUDED.topic_id, kind = EXCLUDED.kind, software = EXCLUDED.software, level = EXCLUDED.level, "
                "title = EXCLUDED.title, record = EXCLUDED.record, grading = EXCLUDED.grading, updated_at = now()",
                (r["id"], r["version"], r["hash"], r["domain"], r["topic_id"], r["kind"], r["software"], r.get("level"), r["title"],
                 Jsonb(body), Jsonb(grading) if grading else None),
            )
            written += 1
        gone = sorted(set(have) - {r["id"] for r in rows})
        if gone:
            db.execute("DELETE FROM questions WHERE id = ANY(%s)", (gone,))
    return {"written": written, "removed": len(gone), "total": len(rows)}
