"""Compare a result table (from the executor, untrusted) with an expected CSV (from the challenge).

Used by SQL tasks (the query's result) and notebook tasks (a DataFrame variable).

- Column names match case-insensitively; column order doesn't matter unless ``ordered_columns``.
- Row order doesn't matter unless ``ordered_rows`` (for "sort by …" tasks).
- Numbers match within ``abs_tol``/``rel_tol``; an empty CSV cell matches NULL/None; text must match
  exactly after trimming spaces; true/false match booleans.
"""

from __future__ import annotations

import csv
import io
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class Table:
	columns: list[str]
	rows: list[list[Any]]


@dataclass
class Comparison:
	columns_match: bool
	rows_match: bool
	note: str  # why it failed, safe to show for a visible dataset only
	actual_rows: int
	expected_rows: int


def read_csv(path: Path) -> Table:
	reader = csv.reader(io.StringIO(path.read_text(encoding="utf-8")))
	rows = list(reader)
	return Table(columns=rows[0] if rows else [], rows=rows[1:])


def _number(v: Any) -> float | None:
	if isinstance(v, bool) or v is None:
		return None
	if isinstance(v, (int, float)):
		return float(v) if math.isfinite(float(v)) else None
	try:
		f = float(str(v).strip())
	except ValueError:
		return None
	return f if math.isfinite(f) else None


def _text(v: Any) -> str | None:
	if v is None:
		return None
	if isinstance(v, bool):
		return "true" if v else "false"
	s = str(v).strip()
	if s.lower() in ("true", "false"):
		return s.lower()
	return s or None  # an empty CSV cell is NULL


def cells_equal(expected: Any, actual: Any, abs_tol: float, rel_tol: float) -> bool:
	e, a = _number(expected), _number(actual)
	if e is not None and a is not None:
		return abs(a - e) <= max(abs_tol, rel_tol * abs(e)) + 1e-12
	return _text(expected) == _text(actual)


def _key(row: list[Any]) -> tuple:
	"""Sort key that puts equal rows next to each other: numbers rounded, then text."""
	out = []
	for v in row:
		n = _number(v)
		out.append((0, round(n, 6), "") if n is not None else (1, 0.0, _text(v) or ""))
	return tuple(out)


def compare(expected: Table, actual: Table, *, abs_tol: float = 1e-6, rel_tol: float = 1e-6, ordered_rows: bool = False, ordered_columns: bool = False) -> Comparison:
	exp_cols = [c.strip().lower() for c in expected.columns]
	act_cols = [str(c).strip().lower() for c in actual.columns]
	n_exp, n_act = len(expected.rows), len(actual.rows)

	def result(cols: bool, rows: bool, note: str) -> Comparison:
		return Comparison(cols, rows, note, n_act, n_exp)

	if ordered_columns:
		columns_match = exp_cols == act_cols
	else:
		columns_match = sorted(exp_cols) == sorted(act_cols)
	if not columns_match:
		missing = [c for c in exp_cols if c not in act_cols]
		extra = [c for c in act_cols if c not in exp_cols]
		parts = []
		if missing:
			parts.append("missing column(s) " + ", ".join(missing))
		if extra:
			parts.append("unexpected column(s) " + ", ".join(extra))
		if not parts:
			parts.append(f"columns should be in this order: {', '.join(exp_cols)}")
		return result(False, False, "; ".join(parts))

	# Reorder the actual columns to the expected order.
	idx = [act_cols.index(c) for c in exp_cols]
	act_rows = [[row[i] if i < len(row) else None for i in idx] for row in actual.rows]
	exp_rows = [list(r) + [None] * (len(exp_cols) - len(r)) for r in expected.rows]
	if n_act != n_exp:
		return result(True, False, f"expected {n_exp} row(s), got {n_act}")
	if not ordered_rows:
		exp_rows, act_rows = sorted(exp_rows, key=_key), sorted(act_rows, key=_key)
	for i, (e, a) in enumerate(zip(exp_rows, act_rows), 1):
		for col, ev, av in zip(exp_cols, e, a):
			if not cells_equal(ev, av, abs_tol, rel_tol):
				where = f"row {i}" if ordered_rows else "a row"
				return result(True, False, f"{where}, column {col}: expected {ev!r}, got {av!r}")
	return result(True, True, "")
