"""Checks a case's chapters before any task folder is written (docs/sql-story-questions.md, 5.2).

Every query runs the way the grader runs it: the CSVs are loaded with DuckDB's read_csv (so the column types
are the ones a student gets), the same lockdown is set, cells are converted by the executor's own `cell`, and
results are compared by the grader's own `compare`. A chapter passes only if:

1. the reference runs on both variants, as one SELECT, and returns 1..max_rows rows with the declared columns;
2. its sample and hidden results differ (a hard-coded answer fails);
3. every trap's result differs from the reference on at least one variant, and at least half the traps already
   differ on the sample (the student can see the mistake while practising);
4. the reference really uses the chapter's concepts (parsed with sqlglot, not guessed from the text);
5. the reference is portable: it parses as Postgres and uses no DuckDB-only clause such as QUALIFY;
6. the task names only tables of the world, and every planted value it quotes appears in both variants;
7. every `alternate` (another fair reading of the task: an inclusive bound, LEFT for INNER where no row is lost)
   returns the same result on both variants, so the reading a student picks never decides the mark.
"""

from __future__ import annotations

import importlib.util
import re
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import duckdb
import sqlglot
from sqlglot import exp

REPO = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(REPO / "apps" / "grader" / "core" / "src"))
from grader_core.facts.tables import Comparison, compare  # noqa: E402
from grader_core.facts.tables import Table as GTable

_spec = importlib.util.spec_from_file_location("sql_kernel", REPO / "apps" / "executor" / "engines" / "python" / "sql_kernel.py")
assert _spec and _spec.loader
_kernel = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_kernel)
cell = _kernel.cell

LOCKDOWN = (
    "SET autoinstall_known_extensions = false",
    "SET autoload_known_extensions = false",
    "SET allow_community_extensions = false",
    "SET enable_external_access = false",
    "SET lock_configuration = true",
)


@dataclass
class Result:
    columns: list[str]
    rows: list[list[Any]]
    error: str | None = None

    def table(self) -> GTable:
        return GTable(columns=self.columns, rows=self.rows)


def connect(tables: dict[str, Any]) -> duckdb.DuckDBPyConnection:
    """A fresh in-memory database holding `tables` ({name: world.Table}), loaded the way the runner loads them."""
    con = duckdb.connect(":memory:", config={"threads": 1})
    with tempfile.TemporaryDirectory() as tmp:
        for name, t in tables.items():
            p = Path(tmp) / f"{name}.csv"
            p.write_text(t.csv(), encoding="utf-8")
            con.execute(f'CREATE TABLE "{name}" AS SELECT * FROM read_csv(?, header = true, auto_detect = true)', [str(p)])
    for stmt in LOCKDOWN:
        con.execute(stmt)
    return con


def run(con: duckdb.DuckDBPyConnection, sql: str, max_rows: int = 1000) -> Result:
    try:
        stmts = con.extract_statements(sql)
        if len(stmts) != 1 or stmts[0].type != duckdb.StatementType.SELECT:
            return Result([], [], "not exactly one SELECT")
        cur = con.execute(sql)
        cols = [d[0] for d in cur.description or []]
        rows = [[cell(v) for v in r] for r in cur.fetchmany(max_rows + 1)]
    except duckdb.Error as e:
        return Result([], [], str(e).splitlines()[0])
    return Result(cols, rows)


def same(a: Result, b: Result, opts: dict[str, Any]) -> Comparison:
    return compare(a.table(), b.table(), **opts)


# ----------------------------------------------------------------------------------------- concepts

def _windows(t: exp.Expression, fn: type[exp.Expression] | tuple[type[exp.Expression], ...], partitioned: bool) -> bool:
    for w in t.find_all(exp.Window):
        if isinstance(w.this, fn) and (not partitioned or w.args.get("partition_by")):
            return True
    return False


def _left_join(t: exp.Expression) -> bool:
    return any((j.side or "").upper() == "LEFT" for j in t.find_all(exp.Join))


CONCEPTS: dict[str, Callable[[exp.Expression], bool]] = {
    "where": lambda t: t.find(exp.Where) is not None,
    "order_by": lambda t: t.find(exp.Order) is not None,
    "limit": lambda t: t.find(exp.Limit) is not None,
    "group_by": lambda t: t.find(exp.Group) is not None,
    "having": lambda t: t.find(exp.Having) is not None,
    "count_distinct": lambda t: any(isinstance(c.this, exp.Distinct) for c in t.find_all(exp.Count)),
    "join": lambda t: t.find(exp.Join) is not None,
    "join3": lambda t: len(list(t.find_all(exp.Join))) >= 2,
    "left_join": _left_join,
    "anti_join": lambda t: (_left_join(t) and t.find(exp.Is) is not None) or any(isinstance(e.parent, exp.Not) for e in t.find_all(exp.Exists)),
    "subquery": lambda t: t.find(exp.Subquery) is not None or any(isinstance(i.args.get("query"), exp.Expression) for i in t.find_all(exp.In)) or t.find(exp.Exists) is not None,
    "exists": lambda t: t.find(exp.Exists) is not None,
    "cte": lambda t: t.find(exp.With) is not None,
    "rank": lambda t: _windows(t, (exp.Rank, exp.DenseRank), True),
    "row_number": lambda t: _windows(t, exp.RowNumber, True),
    "lag": lambda t: _windows(t, (exp.Lag, exp.Lead), True),
    "case": lambda t: t.find(exp.Case) is not None,
}


def concept_errors(sql: str, concepts: list[str]) -> list[str]:
    try:
        tree = sqlglot.parse_one(sql, read="duckdb")
    except sqlglot.errors.ParseError as e:
        return [f"sqlglot can't parse the reference: {e}"]
    errs = [f"unknown concept {c!r}" for c in concepts if c not in CONCEPTS]
    errs += [f"the reference doesn't use {c}" for c in concepts if c in CONCEPTS and not CONCEPTS[c](tree)]
    if tree.find(exp.Qualify) is not None:
        errs.append("QUALIFY is DuckDB-only; use a CTE or subquery")
    try:
        pg = sqlglot.transpile(sql, read="duckdb", write="postgres")[0]
        sqlglot.parse_one(pg, read="postgres")
    except Exception as e:  # noqa: BLE001
        errs.append(f"not portable to Postgres: {e}")
    return errs


# ----------------------------------------------------------------------------------------- chapters

@dataclass
class Checked:
    chapter: dict[str, Any]
    errors: list[str] = field(default_factory=list)
    results: dict[str, Result] = field(default_factory=dict)  # variant -> reference result
    traps: list[dict[str, Any]] = field(default_factory=list)  # [{why, sample: bool, hidden: bool}] (True = differs)


def grading_opts(ch: dict[str, Any]) -> dict[str, Any]:
    return {"abs_tol": float(ch.get("abs_tol", 0.01)), "rel_tol": 0.0, "ordered_rows": bool(ch.get("ordered_rows", False))}


def _show(r: Result, n: int = 6) -> str:
    head = ", ".join(r.columns)
    body = "\n".join("      " + " | ".join("NULL" if v is None else str(v) for v in row) for row in r.rows[:n])
    more = f"\n      … {len(r.rows) - n} more" if len(r.rows) > n else ""
    return f"    [{head}] {len(r.rows)} row(s)\n{body}{more}"


def check_chapter(ch: dict[str, Any], cons: dict[str, duckdb.DuckDBPyConnection], worlds: dict[str, dict[str, Any]]) -> Checked:
    out = Checked(ch)
    e = out.errors
    opts = grading_opts(ch)
    lo, hi = ch.get("min_rows", 1), ch.get("max_rows", 50)
    cols = [c.lower() for c in ch["columns"]]
    for variant, con in cons.items():
        r = run(con, ch["reference"])
        out.results[variant] = r
        if r.error:
            e.append(f"reference fails on {variant}: {r.error}")
            continue
        if [c.lower() for c in r.columns] != cols:
            e.append(f"reference on {variant} returns columns {r.columns}, the chapter declares {ch['columns']}")
        if not lo <= len(r.rows) <= hi:
            e.append(f"reference on {variant} returns {len(r.rows)} rows (want {lo}..{hi})")
        if any(v is None for row in r.rows for v in row) and not ch.get("nulls_ok"):
            e.append(f"reference on {variant} returns NULL cells; set nulls_ok if that's intended")
    if e:
        return out
    if same(out.results["sample"], out.results["hidden"], opts).rows_match:
        e.append("sample and hidden results are the same: a hard-coded answer would pass")
    traps = ch.get("traps") or []
    if len(traps) < 2:
        e.append("needs at least 2 traps")
    for t in traps:
        differs = {}
        for variant, con in cons.items():
            r = run(con, t["sql"])
            differs[variant] = bool(r.error) or not same(out.results[variant], r, opts).rows_match or not same(out.results[variant], r, opts).columns_match
            if r.error:
                e.append(f"trap {t['why']!r} errors on {variant} ({r.error}): a trap should run and be wrong")
        out.traps.append({"why": t["why"], **differs})
        if not any(differs.values()):
            e.append(f"trap passes on both variants: {t['why']!r}\n" + _show(run(cons['sample'], t['sql'])))
    if traps and sum(1 for t in out.traps if t["sample"]) * 2 < len(traps):
        e.append("fewer than half the traps differ on the sample data")
    for alt in ch.get("alternates") or []:  # another fair reading of the task: it must get full marks too
        for variant, con in cons.items():
            r = run(con, alt["sql"])
            cmp = None if r.error else same(out.results[variant], r, opts)
            if cmp is None or not (cmp.columns_match and cmp.rows_match):
                e.append(f"alternate {alt['why']!r} differs on {variant}: the task reads two ways\n" + (r.error or _show(r)))
    e.extend(concept_errors(ch["reference"], ch.get("concepts") or []))
    text = f"{ch.get('task_md', '')}\n{ch.get('story_md', '')}"
    for value in ch.get("planted") or []:
        for variant, w in worlds.items():
            if not any(str(value) in t.csv() for t in w.values()):
                e.append(f"planted value {value!r} quoted by the task is missing from {variant}")
        if str(value) not in text:
            e.append(f"planted value {value!r} isn't quoted in the task or story")
    known = set(worlds["sample"]) | {c.lower() for c in ch["columns"]} | {c for t in worlds["sample"].values() for c in t.columns}
    values = {str(v) for t in worlds["sample"].values() for r in t.rows for v in r}
    for tname in re.findall(r"`([a-z_]+)`", ch.get("task_md", "")):
        if tname not in known and tname not in values:  # a typo'd table or column, not a value such as `offer`
            e.append(f"the task names `{tname}`, which is not a table, column, output column or value in the data")
    e.extend(type_errors(cons["sample"], worlds["sample"]))
    return out


ISO = re.compile(r"^\d{4}-\d{2}-\d{2}")


def type_errors(con: duckdb.DuckDBPyConnection, tables: dict[str, Any]) -> list[str]:
    """The grader loads CSVs with read_csv's type sniffing, as here. A column it reads as a date or time whose
    values aren't ISO dates was misread (DuckDB reads '10.5.4' as 2010-05-04): the student would get it too."""
    errs = []
    for name, t in tables.items():
        for col, typ, *_ in con.execute(f'DESCRIBE "{name}"').fetchall():
            if typ.startswith(("DATE", "TIMESTAMP", "TIME")):
                i = t.columns.index(col)
                bad = [r[i] for r in t.rows if r[i] not in (None, "") and not ISO.match(str(r[i]) if not hasattr(r[i], "strftime") else "2000-01-01")]
                if bad:
                    errs.append(f"{name}.{col} loads as {typ} though its values aren't dates (e.g. {bad[0]!r})")
    return errs


def report(checked: list[Checked]) -> bool:
    ok = True
    for c in checked:
        ch = c.chapter
        status = "ok " if not c.errors else "FAIL"
        traps = " ".join(("S" if t["sample"] else "-") + ("H" if t["hidden"] else "-") for t in c.traps)
        rows = "/".join(str(len(r.rows)) for r in c.results.values())
        print(f"{status} ch{ch['chapter']:>2} L{ch['level']} {ch['id']:<32} rows {rows:<8} traps {traps}")
        for err in c.errors:
            ok = False
            print(f"     - {err}")
    return ok
