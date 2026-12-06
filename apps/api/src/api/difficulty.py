"""How hard each item is, and the chance a student answers it right (docs/assessment/mastery-checks.md, 2.3).

Every item has a difficulty b on the same scale as the student's ability θ = ln(p / (1 − p)):

    P(right) = g + (1 − g) · 1 / (1 + e^−(θ − b))        g: the item's guess chance (evidence.guess_slip)

To start, b comes from the bank: level 1, 2, 3 give −1, 0, +1; "remember" or "understand" make it 0.25 easier,
"analyse", "evaluate" or "create" 0.25 harder. Once an item has MIN_ANSWERS first answers, its measured b is used
instead. That comes from an Elo update over every first answer, in the order given:

    b ← b − K · (result − P(right))        and the student's θ on that topic moves the other way, θ ← θ + K · (…)

`refresh` recomputes it from scratch, so the result depends only on the answers. It runs at most once a day, on the
first check started after the last run went stale (there is no job runner), and `scripts/refresh_difficulty.py`
runs it by hand. Every run gets a new version number, saved with each b, so an old check can be told apart.
"""

from __future__ import annotations

import math
import time
from datetime import datetime
from typing import Any

import psycopg
from psycopg.rows import DictRow

from api import bank
from api.roadmap.evidence import P0, guess_slip

Conn = psycopg.Connection[DictRow]

START_B = {1: -1.0, 2: 0.0, 3: 1.0}
EASIER = {"remember", "understand"}
HARDER = {"analyze", "analyse", "evaluate", "create"}
SHIFT = 0.25
K = 0.10
MIN_ANSWERS = 30
STALE_HOURS = 24
CACHE_SECONDS = 300
_LOCK = 37_037  # pg advisory lock: one refresh at a time
_cache: dict[str, Any] = {"at": float("-inf"), "values": {}}


def start_b(q: bank.Question) -> float:
    """The starting difficulty, from the item's level and cognitive action."""
    b = START_B.get(q.level or 2, 0.0)
    if q.cognitive_action in EASIER:
        b -= SHIFT
    elif q.cognitive_action in HARDER:
        b += SHIFT
    return b


def theta(p: float) -> float:
    p = min(0.99, max(0.01, p))
    return math.log(p / (1 - p))


def p_right(p: float, b: float, g: float) -> float:
    """The chance a student at estimate p answers an item of difficulty b right."""
    return g + (1 - g) / (1 + math.exp(-(theta(p) - b)))


def guess(q: bank.Question) -> float:
    return guess_slip(q.kind, q.level, q.cognitive_action)[0]


def measured(db: Conn) -> dict[str, float]:
    """Measured difficulties with enough answers behind them: question id -> b. Cached for a few minutes."""
    now = time.monotonic()
    if now - _cache["at"] < CACHE_SECONDS:
        return _cache["values"]
    rows = db.execute("SELECT question_id, b FROM item_difficulty WHERE n >= %s", (MIN_ANSWERS,)).fetchall()
    _cache.update(at=now, values={r["question_id"]: float(r["b"]) for r in rows})
    return _cache["values"]


def forget() -> None:
    _cache.update(at=float("-inf"), values={})


def b_of(q: bank.Question, known: dict[str, float]) -> float:
    return known.get(q.id, start_b(q))


def first_answers(db: Conn) -> list[dict[str, Any]]:
    """Every student's first graded answer to every item, oldest first, when it counted: not a rapid guess and not
    given after the item was shown as a worked example (B22: those trained the Elo too, so items looked easier than
    they are). The same rules decide whether an answer counts for mastery (answers.judge)."""
    from api import answers

    rows = db.execute(
        "SELECT * FROM (SELECT DISTINCT ON (user_id, question_id) user_id, question_id, topic_id, kind, correct, score, answer, response_ms, at, id "
        "FROM live_attempts WHERE context <> 'run' AND status = 'graded' ORDER BY user_id, question_id, id) t ORDER BY id"
    ).fetchall()
    medians = answers.item_medians(db)
    shown = {r["user_id"]: r["e"] or {} for r in db.execute("SELECT user_id, data->'examples' AS e FROM dashboard_state").fetchall()}

    def counted(r: dict[str, Any]) -> bool:
        if r["kind"] == "mcq" and r["answer"] != answers.NOT_SURE and r["response_ms"] is not None and r["response_ms"] < answers.rapid_threshold(medians.get(r["question_id"])):
            return False
        example_at = shown.get(r["user_id"], {}).get(r["question_id"])
        return not (example_at and r["at"] is not None and example_at <= r["at"].isoformat())

    return [r for r in rows if counted(r)]


def elo(rows: list[dict[str, Any]]) -> dict[str, tuple[float, int]]:
    """The Elo pass over first answers: question id -> (b, answers it rests on). Pure."""
    items: dict[str, tuple[float, int]] = {}
    ability: dict[tuple[int, str], float] = {}
    for r in rows:
        q = bank.get(r["question_id"])
        if q is None:
            continue
        b, n = items.get(q.id, (start_b(q), 0))
        th = ability.get((r["user_id"], r["topic_id"]), theta(P0))
        g = guess(q)
        expected = g + (1 - g) / (1 + math.exp(-(th - b)))
        result = float(r["correct"]) if r["kind"] == "mcq" else float(r["score"] or 0)
        items[q.id] = (b - K * (result - expected), n + 1)
        ability[(r["user_id"], r["topic_id"])] = th + K * (result - expected)
    return items


def refresh(db: Conn, at: datetime) -> int:
    """Recompute every item's measured difficulty. Returns the new version number."""
    if not db.execute("SELECT pg_try_advisory_xact_lock(%s) AS ok", (_LOCK,)).fetchone()["ok"]:
        return 0
    version = int(db.execute("SELECT coalesce(max(version), 0) + 1 AS v FROM item_difficulty").fetchone()["v"])
    items = elo(first_answers(db))
    db.execute("DELETE FROM item_difficulty")
    for qid, (b, n) in sorted(items.items()):
        db.execute("INSERT INTO item_difficulty (question_id, b, n, version, at) VALUES (%s, %s, %s, %s, %s)", (qid, round(b, 4), n, version, at))
    forget()
    return version


def maybe_refresh(db: Conn, at: datetime) -> None:
    """Run the update when the last run is a day old (or there was none and there are answers to learn from)."""
    last = db.execute("SELECT max(at) AS at FROM item_difficulty").fetchone()["at"]
    if last is None:
        if db.execute("SELECT 1 FROM live_attempts WHERE status = 'graded' AND context <> 'run' LIMIT 1").fetchone() is None:
            return
    elif (at - last).total_seconds() < STALE_HOURS * 3600:
        return
    refresh(db, at)
