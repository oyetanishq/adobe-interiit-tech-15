r"""The database seed: everything the app starts with that lives in Postgres, one CSV per table.

    data/seed/<schema>/<table>.csv      e.g. data/seed/public/students.csv, data/seed/memory/notes.csv

Each file has the table's own columns as its header and one line per row, as Postgres' COPY writes CSV: an empty
cell is NULL, "" is an empty string, arrays are {a,b} and JSON is JSON. In a text cell a line break is written \n
(a carriage return \r, a backslash \\), so no row runs over several lines; the loader turns them back. Ids are in
the files, so rows point at each other the way they do in the database. Two tables come from the knowledge base
instead (data/knowledge_base, one copy): courses, from courses.csv and open_electives.json; course_topics, from
course_topics.csv and open_electives.json; course_links, from course_links.json; and grade_scale, from rules.json.
Once loaded, the catalogue tables are what the app reads, and an admin edits them (docs/data-control/README.md).
Questions are synced from data/knowledge_base/questions at startup (api.questions), not seeded here.

- users.csv has no password_hash: every seeded account gets SEED_STUDENT_PASSWORD. The admin comes from the
  SEED_ADMIN_* settings.
- The files were written on SEED_AS_OF. Every date and time in them (columns, and ISO dates inside JSON, as values or
  keys) moves forward by the whole weeks since then (to the real date), so the sample history always ends in the
  last week and weekdays stay weekdays (a Monday is still a Monday). The academic calendar (data/knowledge_base) doesn't move, so
  after a few weeks the history no longer lines up with the exams it paused for.
- Tables load in foreign-key order. Rows that are already there (same key) are left as they are.

The API loads the seed at startup into a database with no accounts yet (a new one). To load it again into an
existing database, which first empties every table the seed fills and logs everyone out:

    uv run python -m api.seed --reset
"""

from __future__ import annotations

import argparse
import re
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import psycopg
from psycopg.rows import DictRow
from psycopg.types.json import Jsonb
from pwdlib import PasswordHash
from pydantic.networks import validate_email

from api import clock, seedfiles
from api.config import get_settings

SEED_AS_OF = date(2026, 12, 4)
SCHEMAS = ("public", "memory")
FROM_KB = ("public.courses", "public.course_topics", "public.course_links", "public.grade_scale")

Conn = psycopg.Connection[DictRow]
ISO_DATE = re.compile(r"^(\d{4}-\d{2}-\d{2})([T ][\d:.]+(?:Z|[+-]\d{2}:?\d{2})?)?$")


def files(seed_dir: str | Path | None = None) -> dict[str, Path]:
    """schema.table -> its CSV."""
    root = Path(seed_dir or get_settings().seed_dir)
    return {f"{schema}.{f.stem}": f for schema in SCHEMAS for f in sorted((root / schema).glob("*.csv"))}


def shift_days(today: date | None = None) -> int:
    """Days to move the seed's dates: whole weeks from SEED_AS_OF to today. The real today, not APP_TODAY (which only
    the tests pin): how fresh a record is, for one, is judged on the real date."""
    return ((today or clock.real_today()) - SEED_AS_OF).days // 7 * 7


def _shift_text(value: str, days: int) -> str:
    """An ISO date, or date and time, moved by whole days (the time and zone stay as written); anything else as is."""
    m = ISO_DATE.match(value)
    if not m:
        return value
    try:
        day = date.fromisoformat(m.group(1))
    except ValueError:
        return value
    return (day + timedelta(days=days)).isoformat() + (m.group(2) or "")


def shift_json(value: Any, days: int) -> Any:
    """ISO dates and times inside a JSON value moved by `days`, as values and as keys."""
    if isinstance(value, dict):
        return {_shift_text(k, days): shift_json(v, days) for k, v in value.items()}
    if isinstance(value, list):
        return [shift_json(v, days) for v in value]
    if isinstance(value, str):
        return _shift_text(value, days)
    return value


def _order(db: Conn, tables: list[str]) -> list[str]:
    """The tables, each after the tables it points at."""
    deps: dict[str, set[str]] = {t: set() for t in tables}
    for r in db.execute(
        "SELECT conrelid::regclass::text AS child, confrelid::regclass::text AS parent FROM pg_constraint WHERE contype = 'f'"
    ).fetchall():
        child, parent = _qualified(r["child"]), _qualified(r["parent"])
        if child in deps and parent in deps and child != parent:
            deps[child].add(parent)
    out: list[str] = []
    while deps:
        ready = sorted(t for t, d in deps.items() if not d - set(out))
        if not ready:
            raise RuntimeError(f"seed tables point at each other: {sorted(deps)}")
        out += ready
        for t in ready:
            del deps[t]
    return out


def _qualified(name: str) -> str:
    return name if "." in name else f"public.{name}"


def _columns(db: Conn, table: str) -> dict[str, str]:
    schema, name = table.split(".")
    rows = db.execute(
        "SELECT column_name, data_type FROM information_schema.columns WHERE table_schema = %s AND table_name = %s ORDER BY ordinal_position",
        (schema, name),
    ).fetchall()
    return {r["column_name"]: r["data_type"] for r in rows}


def _unescape(col: str) -> str:
    r"""SQL for a text cell as written in the files: \\ is a backslash, \n a line break, \r a carriage return."""
    held = f"replace({col}, chr(92) || chr(92), chr(1))"  # chr(1) holds a written backslash while the rest is read
    return f"replace(replace(replace({held}, chr(92) || 'n', chr(10)), chr(92) || 'r', chr(13)), chr(1), chr(92))"


def _kb_rows(table: str) -> list[dict[str, Any]]:
    if table == "public.courses":
        return seedfiles.courses() + seedfiles.open_elective_courses()
    if table == "public.course_topics":
        known = {c["id"] for c in _kb_rows("public.courses")}
        return [r for r in seedfiles.course_topic_rows() if r["course_id"] in known]
    if table == "public.course_links":
        known = {c["id"] for c in _kb_rows("public.courses")}
        return [r for r in seedfiles.course_link_rows() if r["course_id"] in known and r["needs_course_id"] in known]
    return seedfiles.grade_scale()


def _load_table(db: Conn, table: str, path: Path | None, days: int, password_hash: str) -> int:
    columns = _columns(db, table)
    if not columns:
        raise RuntimeError(f"data/seed has {table}.csv but the database has no such table")
    db.execute("DROP TABLE IF EXISTS seed_stage")
    db.execute(f"CREATE TEMP TABLE seed_stage AS SELECT * FROM {table} WITH NO DATA")
    if path is None:
        rows = _kb_rows(table)
        if not rows:
            db.execute("DROP TABLE seed_stage")
            return 0
        header = list(rows[0])
        with db.cursor().copy(f"COPY seed_stage ({', '.join(header)}) FROM STDIN") as copy:
            for row in rows:
                copy.write_row([row[c] for c in header])
    else:
        with path.open(encoding="utf-8") as f:
            header = [c.strip() for c in f.readline().strip().split(",")]
        unknown = [c for c in header if c not in columns]
        if unknown:
            raise RuntimeError(f"{path}: no column {', '.join(unknown)} in {table}")
        with db.cursor().copy(f"COPY seed_stage ({', '.join(header)}) FROM STDIN WITH (FORMAT csv, HEADER true)") as copy:
            copy.write(path.read_bytes())
        for col in header:
            if columns[col] in ("text", "character varying"):
                db.execute(f"UPDATE seed_stage SET {col} = {_unescape(col)} WHERE strpos({col}, chr(92)) > 0")
        if days:
            for col in header:
                kind = columns[col]
                if kind == "date" or kind.startswith("timestamp"):
                    db.execute(f"UPDATE seed_stage SET {col} = {col} + make_interval(days => %s)", (days,))
                elif kind == "jsonb":
                    for r in db.execute(f"SELECT ctid::text AS at, {col} AS v FROM seed_stage WHERE {col} IS NOT NULL").fetchall():
                        moved = shift_json(r["v"], days)
                        if moved != r["v"]:
                            db.execute(f"UPDATE seed_stage SET {col} = %s WHERE ctid = %s::tid", (Jsonb(moved), r["at"]))
        if table == "public.users" and "password_hash" not in header:
            db.execute("UPDATE seed_stage SET password_hash = %s", (password_hash,))
            header.append("password_hash")
    cols = ", ".join(header)
    n = db.execute(f"INSERT INTO {table} ({cols}) SELECT {cols} FROM seed_stage ON CONFLICT DO NOTHING").rowcount
    db.execute("DROP TABLE seed_stage")
    return n


def _reset_identities(db: Conn, tables: list[str]) -> None:
    for t in tables:
        schema, name = t.split(".")
        for r in db.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_schema = %s AND table_name = %s AND (is_identity = 'YES' OR column_default LIKE 'nextval%%')",
            (schema, name),
        ).fetchall():
            col = r["column_name"]
            db.execute(f"SELECT setval(pg_get_serial_sequence(%s, %s), coalesce((SELECT max({col}) FROM {t}), 0) + 1, false)", (t, col))


def _admin(db: Conn) -> None:
    s = get_settings()
    db.execute(
        "INSERT INTO users (email, password_hash, role, name) VALUES (%s, %s, 'admin', %s) ON CONFLICT (email) DO NOTHING",
        (validate_email(s.seed_admin_email)[1].lower(), PasswordHash.recommended().hash(s.seed_admin_password), s.seed_admin_name),
    )


def load(db: Conn, seed_dir: str | Path | None = None, today: date | None = None) -> dict[str, int]:
    """Load every seed table, in one transaction. Returns the rows added per table."""
    found = files(seed_dir)
    days = shift_days(today)
    password_hash = PasswordHash.recommended().hash(get_settings().seed_student_password)
    added: dict[str, int] = {}
    with db.transaction():
        db.execute("SET LOCAL kibo.source = 'seed'")  # loading the seed is not an admin edit (docs/data-control)
        order = _order(db, [*found, *FROM_KB])
        for table in order:
            added[table] = _load_table(db, table, found.get(table), days, password_hash)
        _reset_identities(db, order)
        _admin(db)
    return added


def load_if_empty(db: Conn) -> dict[str, int] | None:
    """At startup: load the seed into a database with no accounts yet."""
    if db.execute("SELECT EXISTS (SELECT 1 FROM users) AS any").fetchone()["any"]:  # type: ignore[index]
        return None
    return load(db)


def reset(db: Conn) -> dict[str, int]:
    """Empty every table the seed fills (and the tables that point at them), then load the seed again."""
    tables = [*files(), *FROM_KB, "public.users", "public.data_changes"]
    with db.transaction():
        db.execute(f"TRUNCATE {', '.join(sorted(set(tables)))} RESTART IDENTITY CASCADE")
    added = load(db)
    from api import reprocess

    reprocess.bump_generation(db)  # a running api reloads the catalogue it just got back
    return added


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--reset", action="store_true", help="empty the seeded tables (all accounts and their data) and load the seed again")
    args = ap.parse_args()
    from api.db import connect, redis_client
    from api.migrate import run_migrations

    run_migrations()
    with connect() as db:
        if args.reset:
            added = reset(db)
            redis_client.flushdb()  # sessions and caches of the accounts just removed
        else:
            added = load_if_empty(db)
            if added is None:
                raise SystemExit("The database has accounts already. Use --reset to empty it and load the seed again.")
    for table, n in added.items():
        if n:
            print(f"{table:40} {n}")


if __name__ == "__main__":
    main()
