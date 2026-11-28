"""Runs one student SQL query in DuckDB. Started by run.py as the sandbox user, in a folder holding
the dataset CSVs, query.sql and kernel.json. Prints one JSON object on stdout:
{"version", "columns", "rows", "truncated"} or {"version", "error"}.

DuckDB is locked down before the student's query runs: no file or URL access, no extensions,
and the configuration can't be changed back.
"""

import datetime
import decimal
import json
import math
import sys
import uuid
from pathlib import Path

import duckdb


def cell(v):
	if v is None or isinstance(v, (bool, int, str)):
		return v
	if isinstance(v, float):
		return v if math.isfinite(v) else None
	if isinstance(v, decimal.Decimal):
		return float(v)
	if isinstance(v, (datetime.date, datetime.datetime, datetime.time)):
		return v.isoformat()
	if isinstance(v, datetime.timedelta):
		return str(v)
	if isinstance(v, (bytes, bytearray, memoryview)):
		return bytes(v).hex()
	if isinstance(v, uuid.UUID):
		return str(v)
	if isinstance(v, (list, tuple)):
		return [cell(x) for x in v]
	if isinstance(v, dict):
		return {str(k): cell(x) for k, x in v.items()}
	return str(v)


def scratch(con, statements, max_rows: int) -> dict:
	"""Playground: run every statement in order (CREATE, INSERT, UPDATE, SELECT, ...) in this throwaway
	in-memory database. Reports each statement and the table of the last one that returned rows. The
	lockdown above still applies, so nothing reaches files, URLs or extensions."""
	done, last = [], None
	for stmt in statements:
		text = " ".join(stmt.query.split())
		try:
			cur = con.execute(stmt.query)
			if stmt.type.name in ("INSERT", "UPDATE", "DELETE"):  # DuckDB answers these with a one-cell count
				row = cur.fetchone()
				done.append({"sql": text[:120], "type": stmt.type.name, "rows": int(row[0]) if row else None})
			elif cur.description and stmt.type.name in ("SELECT", "EXPLAIN", "PRAGMA", "CALL"):
				rows = cur.fetchmany(max_rows + 1)
				last = {"columns": [d[0] for d in cur.description], "rows": [[cell(v) for v in r] for r in rows[:max_rows]], "truncated": len(rows) > max_rows}
				done.append({"sql": text[:120], "type": stmt.type.name, "rows": len(rows[:max_rows])})
			else:
				done.append({"sql": text[:120], "type": stmt.type.name, "rows": None})
		except duckdb.Error as e:
			return {**(last or {}), "statements": done, "error": f"Statement {len(done) + 1}: {e}"}
	return {**(last or {"columns": [], "rows": [], "truncated": False}), "statements": done}


def main() -> dict:
	cfg = json.loads(Path("kernel.json").read_text())
	query = Path("query.sql").read_text(encoding="utf-8", errors="replace")
	out: dict = {"version": duckdb.__version__}
	con = duckdb.connect(":memory:", config={"threads": 1, "memory_limit": f"{int(cfg['duckdb_memory_mb'])}MB", "temp_directory": ""})
	for name in cfg.get("tables", []):
		table = name[: -len(".csv")]
		con.execute(f'CREATE TABLE "{table}" AS SELECT * FROM read_csv(?, header = true, auto_detect = true)', [str(Path(name).resolve())])
	for name in cfg.get("tables", []):
		Path(name).unlink(missing_ok=True)  # the data is loaded; nothing on disk for the query to reach
	for stmt in (
		"SET autoinstall_known_extensions = false",
		"SET autoload_known_extensions = false",
		"SET allow_community_extensions = false",
		"SET enable_external_access = false",
		"SET lock_configuration = true",
	):
		con.execute(stmt)

	try:
		statements = con.extract_statements(query)
	except duckdb.Error as e:
		return {**out, "error": str(e)}
	if cfg.get("playground"):
		return {**out, **scratch(con, statements, int(cfg["max_rows"]))}
	if len(statements) != 1:
		return {**out, "error": f"Write exactly one SELECT statement (found {len(statements)})."}
	if statements[0].type != duckdb.StatementType.SELECT:
		return {**out, "error": f"Only a SELECT query is allowed here, not {statements[0].type.name}."}
	try:
		cur = con.execute(query)
		columns = [d[0] for d in cur.description or []]
		rows = cur.fetchmany(int(cfg["max_rows"]) + 1)
	except duckdb.Error as e:
		return {**out, "error": str(e)}
	truncated = len(rows) > int(cfg["max_rows"])
	return {**out, "columns": columns, "rows": [[cell(v) for v in r] for r in rows[: int(cfg["max_rows"])]], "truncated": truncated}


if __name__ == "__main__":
	sys.stdout.write(json.dumps(main()))
