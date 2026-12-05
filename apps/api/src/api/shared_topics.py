"""Move stored data to the current topic and module ids after a merge (docs/roadmap/shared-skills.md, section 3.2).

When topics from several domains become one shared topic (data/knowledge_base/domains/core/aliases.csv), rows saved
before the merge still name the old ids. `apply` runs at startup and rewrites them, once per set of aliases (the
set's hash goes into `shared_topic_runs`, migration 0038), so a restart with the same aliases does nothing.

What is rewritten, and how:

| Where | How |
|---|---|
| attempts.topic_id, circle_posts.topic, circle_links.topic | plain UPDATE |
| weekly_checks (user_id, monday, topic_id) | moved to the new id; when the student has a row for both, they are added up |
| circle_skill_overrides.item ("topic:<id>") | moved; when the new item is already there, the old row is dropped |
| checks.topics (text[]) | each element replaced |
| JSON: plans.plan, proposals.change/preview, learner_events.payload, checks.state, learner_settings.goals | every string walked: a goal id is upgraded to its canonical form (tracks.upgrade); any other string has old ids replaced where they stand alone |
| learner_settings.goal_variant_id | tracks.upgrade |

Mastery is never copied: it is worked out from the answers each time, so once the answers carry the new id the
estimate for the shared topic simply includes them all, in time order.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from typing import Any

from psycopg.types.json import Jsonb

from api.db import redis_client
from api.engine import Conn, kb
from api.roadmap import tracks as T
from api.roadmap.canon import fingerprint

log = logging.getLogger(__name__)


def aliases_hash(aliases: dict[str, str]) -> str:
    return hashlib.sha256(json.dumps(sorted(aliases.items())).encode()).hexdigest()


def _pattern(aliases: dict[str, str]) -> re.Pattern[str]:
    # An old id counts only where it stands alone: not inside a longer id such as a module id that starts with the
    # old topic id and a dot (those modules kept their ids when they moved).
    ids = sorted(aliases, key=len, reverse=True)
    return re.compile(r"(?<![\w.])(" + "|".join(re.escape(i) for i in ids) + r")(?![\w.])")


def rewrite(value: Any, aliases: dict[str, str], pattern: re.Pattern[str] | None = None) -> Any:
    """The value with every old id replaced. Goal ids are upgraded whole, so they stay canonical."""
    pattern = pattern or _pattern(aliases)

    def one(s: str) -> str:
        if s in aliases:
            return aliases[s]
        if T.is_domain_goal(s) and "=" in s:
            try:
                return T.upgrade(kb(), s)
            except Exception:  # noqa: BLE001 - not a goal id after all: treat it as text
                pass
        return pattern.sub(lambda m: aliases[m.group(1)], s) if pattern.search(s) else s

    if isinstance(value, dict):
        return {one(k): rewrite(v, aliases, pattern) for k, v in value.items()}
    if isinstance(value, list):
        return [rewrite(v, aliases, pattern) for v in value]
    if isinstance(value, str):
        return one(value)
    return value


def _json_column(db: Conn, table: str, key: str, column: str, aliases: dict[str, str], pattern: re.Pattern[str]) -> int:
    """Rewrite one JSON column, only in rows whose text mentions an old id."""
    like = [f"%{old}%" for old in aliases]
    rows = db.execute(f"SELECT {key}, {column} AS v FROM {table} WHERE {column}::text LIKE ANY(%s)", (like,)).fetchall()
    changed = 0
    keys = [k.strip() for k in key.split(",")]
    for r in rows:
        new = rewrite(r["v"], aliases, pattern)
        if new == r["v"]:
            continue
        extra, params = "", [Jsonb(new)]
        if table == "plans" and column == "plan" and isinstance(new, dict) and "fingerprint" in new:
            new["fingerprint"] = fingerprint(new)
            params = [Jsonb(new)]
            extra = ", fingerprint = %s"
            params.append(new["fingerprint"])
        where = " AND ".join(f"{k} = %s" for k in keys)
        db.execute(f"UPDATE {table} SET {column} = %s{extra} WHERE {where}", (*params, *(r[k] for k in keys)))
        changed += 1
    return changed


def apply(db: Conn) -> dict[str, int] | None:
    """Rewrite stored ids for the current aliases, if this set has not been applied yet. Returns the counts, or
    None when there was nothing to do."""
    aliases = dict(kb().aliases)
    if not aliases:
        return None
    digest = aliases_hash(aliases)
    if db.execute("SELECT 1 FROM shared_topic_runs WHERE aliases_hash = %s", (digest,)).fetchone():
        return None
    pattern = _pattern(aliases)
    topic_aliases = {o: n for o, n in aliases.items() if n in kb().topics}
    olds = list(topic_aliases)
    counts: dict[str, int] = {}
    with db.transaction():
        # plain text columns
        for table, column in (("attempts", "topic_id"), ("circle_posts", "topic"), ("circle_links", "topic")):
            n = 0
            for old, new in topic_aliases.items():
                n += db.execute(f"UPDATE {table} SET {column} = %s WHERE {column} = %s", (new, old)).rowcount
            counts[f"{table}.{column}"] = n
        # weekly checks: add up when both ids have a row for the same week
        n = 0
        for old, new in topic_aliases.items():
            n += db.execute(
                """
                INSERT INTO weekly_checks (user_id, monday, topic_id, correct, total, answers, at)
                SELECT user_id, monday, %s, correct, total, answers, at FROM weekly_checks WHERE topic_id = %s
                ON CONFLICT (user_id, monday, topic_id) DO UPDATE SET
                    correct = weekly_checks.correct + EXCLUDED.correct,
                    total = weekly_checks.total + EXCLUDED.total,
                    answers = weekly_checks.answers || EXCLUDED.answers,
                    at = GREATEST(weekly_checks.at, EXCLUDED.at)
                """,
                (new, old),
            ).rowcount
            db.execute("DELETE FROM weekly_checks WHERE topic_id = %s", (old,))
        counts["weekly_checks"] = n
        # circle items: move, unless the student already has the new one on that side
        n = 0
        for old, new in topic_aliases.items():
            n += db.execute(
                """
                UPDATE circle_skill_overrides o SET item = %s WHERE item = %s AND NOT EXISTS (
                    SELECT 1 FROM circle_skill_overrides x WHERE x.user_id = o.user_id AND x.side = o.side AND x.item = %s)
                """,
                (f"topic:{new}", f"topic:{old}", f"topic:{new}"),
            ).rowcount
            db.execute("DELETE FROM circle_skill_overrides WHERE item = %s", (f"topic:{old}",))
        counts["circle_skill_overrides"] = n
        n = 0
        for old, new in topic_aliases.items():
            n += db.execute("UPDATE checks SET topics = array_replace(topics, %s, %s) WHERE %s = ANY(topics)", (old, new, old)).rowcount
        counts["checks.topics"] = n
        # goal ids
        n = 0
        for r in db.execute("SELECT user_id, goal_variant_id FROM learner_settings WHERE goal_variant_id LIKE ANY(%s)", ([f"%{o}%" for o in olds],)).fetchall():
            new = T.upgrade(kb(), r["goal_variant_id"])
            if new != r["goal_variant_id"]:
                db.execute("UPDATE learner_settings SET goal_variant_id = %s WHERE user_id = %s", (new, r["user_id"]))
                n += 1
        counts["learner_settings.goal_variant_id"] = n
        # JSON columns
        for table, key, column in (
            ("learner_settings", "user_id", "goals"),
            ("plans", "user_id, version", "plan"),
            ("proposals", "id", "change"),
            ("proposals", "id", "preview"),
            ("learner_events", "id", "payload"),
            ("checks", "id", "state"),
        ):
            counts[f"{table}.{column}"] = _json_column(db, table, key, column, aliases, pattern)
        db.execute(
            "INSERT INTO shared_topic_runs (aliases_hash, aliases, counts) VALUES (%s, %s, %s)",
            (digest, Jsonb(aliases), Jsonb(counts)),
        )
    # cached circle items were worked out from the old ids
    for key in redis_client.scan_iter("circles:skills:*"):
        redis_client.delete(key)
    log.info("shared topics: stored ids moved to the current ones %s", counts)
    return counts
