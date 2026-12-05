"""SQLite run state: plans, slots and every model call, so a build can resume at any point."""

import json
import sqlite3
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS plans(
    track TEXT, skill_id TEXT, status TEXT, plan TEXT, attempts INTEGER DEFAULT 0, error TEXT,
    PRIMARY KEY(track, skill_id));
CREATE TABLE IF NOT EXISTS slots(
    id TEXT PRIMARY KEY, track TEXT, skill_id TEXT, level TEXT, kind TEXT, format TEXT, seq INTEGER,
    spec TEXT, status TEXT, attempts INTEGER DEFAULT 0, defects TEXT DEFAULT '[]', draft TEXT,
    result TEXT, flags TEXT DEFAULT '[]', updated REAL, replacements INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS slots_skill ON slots(track, skill_id);
CREATE TABLE IF NOT EXISTS spend(
    id INTEGER PRIMARY KEY, created REAL, backend TEXT, gpu TEXT, seconds REAL, usd REAL);
CREATE TABLE IF NOT EXISTS calls(
    key TEXT PRIMARY KEY, tag TEXT, reply TEXT, finish_reason TEXT, reasoning_tokens INTEGER,
    output_tokens INTEGER, created REAL);
"""

JSON_FIELDS = ("spec", "defects", "draft", "result", "flags")


class State:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        columns = {row[1] for row in self.conn.execute("PRAGMA table_info(slots)")}
        if "replacements" not in columns:  # state written before slot redesign existed
            self.conn.execute("ALTER TABLE slots ADD COLUMN replacements INTEGER DEFAULT 0")
        if "input_tokens" not in {row[1] for row in self.conn.execute("PRAGMA table_info(calls)")}:
            self.conn.execute("ALTER TABLE calls ADD COLUMN input_tokens INTEGER DEFAULT 0")

    def close(self):
        self.conn.close()

    # ---- calls
    def cached(self, key: str) -> dict | None:
        row = self.conn.execute("SELECT * FROM calls WHERE key = ?", (key,)).fetchone()
        if not row:
            return None
        return {"text": row["reply"], "finish_reason": row["finish_reason"],
                "reasoning_tokens": row["reasoning_tokens"], "output_tokens": row["output_tokens"]}

    def save_calls(self, rows: list[tuple[str, str, dict]]):
        with self.conn:
            self.conn.executemany(
                """INSERT OR REPLACE INTO calls(key, tag, reply, finish_reason, reasoning_tokens, output_tokens,
                                               created, input_tokens) VALUES (?,?,?,?,?,?,?,?)""",
                [(key, tag, r.get("text", ""), r.get("finish_reason"), r.get("reasoning_tokens", 0),
                  r.get("output_tokens", 0), time.time(), r.get("input_tokens", 0)) for key, tag, r in rows],
            )

    # ---- spending
    def add_spend(self, backend: str, gpu: str, seconds: float, usd: float):
        with self.conn:
            self.conn.execute("INSERT INTO spend(created, backend, gpu, seconds, usd) VALUES (?,?,?,?,?)",
                              (time.time(), backend, gpu, seconds, usd))

    def total_spend(self, backend: str | None = None) -> float:
        query, args = "SELECT COALESCE(SUM(usd), 0) FROM spend", []
        if backend:
            query += " WHERE backend = ?"
            args.append(backend)
        return float(self.conn.execute(query, args).fetchone()[0])

    # ---- plans
    def plan(self, track: str, skill_id: str) -> dict | None:
        row = self.conn.execute("SELECT * FROM plans WHERE track = ? AND skill_id = ?", (track, skill_id)).fetchone()
        return dict(row) if row else None

    def save_plan(self, track, skill_id, status, plan=None, error=None):
        with self.conn:
            self.conn.execute(
                """INSERT INTO plans(track, skill_id, status, plan, attempts, error) VALUES (?,?,?,?,1,?)
                   ON CONFLICT(track, skill_id) DO UPDATE SET status=excluded.status,
                   plan=COALESCE(excluded.plan, plans.plan), attempts=plans.attempts+1, error=excluded.error""",
                (track, skill_id, status, json.dumps(plan) if plan is not None else None, error),
            )

    # ---- slots
    def add_slots(self, slots: list[dict]):
        with self.conn:
            self.conn.executemany(
                """INSERT OR IGNORE INTO slots(id, track, skill_id, level, kind, format, seq, spec, status, updated)
                   VALUES (?,?,?,?,?,?,?,?, 'pending', ?)""",
                [(s["id"], s["track"], s["skill_id"], s["level"], s["kind"], s["format"], s["seq"],
                  json.dumps(s["spec"]), time.time()) for s in slots],
            )

    @staticmethod
    def _decode(row) -> dict:
        slot = dict(row)
        for field in JSON_FIELDS:
            slot[field] = json.loads(slot[field]) if slot[field] else None
        return slot

    def slots(self, statuses=None, track=None, skills=None) -> list[dict]:
        query, args = "SELECT * FROM slots WHERE 1=1", []
        if statuses:
            query += f" AND status IN ({','.join('?' * len(statuses))})"
            args += list(statuses)
        if track:
            query += " AND track = ?"
            args.append(track)
        if skills:
            query += f" AND skill_id IN ({','.join('?' * len(skills))})"
            args += list(skills)
        query += " ORDER BY track, skill_id, seq"
        return [self._decode(r) for r in self.conn.execute(query, args)]

    def update_slot(self, slot_id: str, **fields):
        fields["updated"] = time.time()
        for name in JSON_FIELDS:
            if name in fields:
                fields[name] = json.dumps(fields[name])
        assignments = ", ".join(f"{name} = ?" for name in fields)
        with self.conn:
            self.conn.execute(f"UPDATE slots SET {assignments} WHERE id = ?", (*fields.values(), slot_id))

    def counts(self) -> dict:
        return {row[0]: row[1] for row in self.conn.execute("SELECT status, COUNT(*) FROM slots GROUP BY status")}
