"""Checks a case's chapters before any task folder is written (docs/assessment/sql-game/sql-story-questions.md, 5.2).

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

REPO = Path(__file__).resolve().parents[3]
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


# ------------------------------------------------------------------------------- the case room's content

BOARD_W, BOARD_H = 1280, 760
KINDS = {"photo": ("person", "cap"), "doc": ("head", "title"), "note": ("hand",), "log": ("head", "rows"), "receipt": ("head", "lines")}
TONES = {"", "red", "teal", "grey"}
LOOKS = {"skin", "hair", "bob", "long", "slick", "bald", "hat", "glasses", "beard", "mous", "tie", "bow", "ear"}
HTML = re.compile(r"<[a-z/][^>]*>", re.IGNORECASE)


def case_errors(meta: dict[str, Any], chapters: list[dict[str, Any]], sample: dict[str, Any]) -> list[str]:
    """The briefing, people, board and verdict of case.yaml (docs/assessment/sql-game/sql-case-room.md, section 3). Each
    piece is revealed by a chapter (`after`: its number, 0 from the start, "v" once the case is closed), so every
    `after` must name a chapter, and nothing may appear before what it depends on. People in the data must be in
    the sample world under the id and name the dossier gives."""
    e: list[str] = []
    n = len(chapters)
    cells = {str(v) for t in sample.values() for r in t.rows for v in r}

    def after_ok(a: Any, where: str) -> Any:
        if a == "v" or (isinstance(a, int) and 0 <= a <= n):
            return a
        e.append(f"{where}: after {a!r} is not 0..{n} or 'v'")
        return 0

    def order(a: Any) -> float:  # "v" comes after every chapter
        return n + 1 if a == "v" else float(a)

    def text(v: Any, where: str) -> None:
        for s in v if isinstance(v, list) else [v]:
            if isinstance(s, list):
                text(s, where)
            elif isinstance(s, str) and HTML.search(s):
                e.append(f"{where}: no HTML in case text ({s[:40]!r})")

    brief = meta.get("brief")
    if brief is not None:
        for k in ("case_no", "tag", "lines", "org", "facts", "objective", "cards"):
            if not brief.get(k):
                e.append(f"brief: missing {k}")
        if len(brief.get("cards") or []) != 3:
            e.append("brief: exactly 3 cards for the intro screen")
        text(list(brief.values()), "brief")

    people = {p.get("key"): p for p in meta.get("people") or []}
    if len(people) != len(meta.get("people") or []):
        e.append("people: duplicate keys")
    for key, p in people.items():
        w = f"person {key}"
        if not re.fullmatch(r"[a-z0-9_]+", str(key)):
            e.append(f"{w}: key must be [a-z0-9_]+")
        for k in ("name", "role"):
            if not p.get(k):
                e.append(f"{w}: missing {k}")
        pa = after_ok(p.get("after", 0), w)
        for f in p.get("facts") or []:
            fa = after_ok(f[0], f"{w} fact")
            if order(fa) < order(pa):
                e.append(f"{w}: fact {f[1][:40]!r} is revealed before the person is")
        for st in p.get("status") or []:
            sa = after_ok(st[0], f"{w} status")
            if order(sa) < order(pa):
                e.append(f"{w}: status {st[1]!r} is revealed before the person is")
            if len(st) > 2 and st[2] not in TONES:
                e.append(f"{w}: status tone {st[2]!r} (one of {sorted(TONES)})")
        if p.get("id") is not None:
            if str(p["id"]) not in cells:
                e.append(f"{w}: id {p['id']!r} is not in the sample data")
            if str(p["name"]) not in cells:
                e.append(f"{w}: name {p['name']!r} is not in the sample data, though the person has an id")
        bad_look = set(p.get("look") or {}) - LOOKS
        if bad_look:
            e.append(f"{w}: unknown look options {sorted(bad_look)}")
        text([p.get("name"), p.get("role"), p.get("statement"), p.get("facts"), p.get("status")], w)
    if people and not any(p.get("after", 0) == 0 for p in people.values()):
        e.append("people: nobody is known from the start (after: 0); the dossier would open empty")

    board = meta.get("board") or {}
    items = {i.get("id"): i for i in board.get("items") or []}
    if len(items) != len(board.get("items") or []):
        e.append("board: duplicate item ids")
    for iid, i in items.items():
        w = f"board item {iid}"
        ia = after_ok(i.get("after", 0), w)
        kind = i.get("kind")
        if kind not in KINDS:
            e.append(f"{w}: kind {kind!r} (one of {sorted(KINDS)})")
            continue
        for k in KINDS[kind]:
            if not i.get(k):
                e.append(f"{w}: a {kind} needs {k}")
        x, y, wd = i.get("x"), i.get("y"), i.get("w")
        if not all(isinstance(v, (int, float)) for v in (x, y, wd)) or x < 0 or y < 0 or x + wd > BOARD_W - 4 or y > BOARD_H - 90:
            e.append(f"{w}: x {x}, y {y}, w {wd} is off the {BOARD_W} x {BOARD_H} board")
        if abs(float(i.get("tilt", 0))) > 6:
            e.append(f"{w}: tilt {i.get('tilt')} (keep within ±6)")
        if kind == "photo":
            p = people.get(i.get("person"))
            if p is None:
                e.append(f"{w}: person {i.get('person')!r} isn't in people")
            elif order(ia) < order(p.get("after", 0)):
                e.append(f"{w}: the photo is pinned before the person is revealed")
            for s in i.get("stamps") or []:
                if order(after_ok(s.get("after", 0), f"{w} stamp")) < order(ia):
                    e.append(f"{w}: stamp {s.get('text')!r} comes before the photo")
                if (s.get("tone") or "") not in TONES:
                    e.append(f"{w}: stamp tone {s.get('tone')!r}")
            if i.get("ring") is not None:
                after_ok(i["ring"], f"{w} ring")
        if kind == "note" and i.get("color") not in (None, "yellow", "pink", "cream"):
            e.append(f"{w}: note color {i.get('color')!r} (yellow, pink or cream)")
        text([v for k, v in i.items() if isinstance(v, (str, list))], w)
    for lk in board.get("links") or []:
        if len(lk) < 3 or lk[0] not in items or lk[1] not in items:
            e.append(f"board link {lk}: both ends must be board items")
            continue
        la = after_ok(lk[2], f"board link {lk[0]}-{lk[1]}")
        if order(la) < max(order(items[lk[0]].get("after", 0)), order(items[lk[1]].get("after", 0))):
            e.append(f"board link {lk[0]}-{lk[1]}: the string appears before one of its ends")
        if len(lk) > 3 and lk[3] not in ("", "dash", "grey"):
            e.append(f"board link {lk[0]}-{lk[1]}: style {lk[3]!r} ('', dash or grey)")

    v = meta.get("verdict")
    if v is not None:
        if v.get("culprit") not in people:
            e.append(f"verdict: culprit {v.get('culprit')!r} isn't in people")
        for k in ("question", "name", "intro", "chain", "motive", "timeline"):
            if not v.get(k):
                e.append(f"verdict: missing {k}")
        for link in v.get("chain") or []:
            if not isinstance(link.get("chapter"), int) or not 1 <= link["chapter"] <= n:
                e.append(f"verdict: chain cites chapter {link.get('chapter')!r}")
        text(list(v.values()), "verdict")

    for ch in chapters:
        note = ch.get("clue_note") or ""
        if len(note) > 90:
            e.append(f"chapter {ch['chapter']}: clue_note is {len(note)} characters (90 at most)")
        text([ch.get("clue_title"), note], f"chapter {ch['chapter']}")
    return e
