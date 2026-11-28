"""Facts for notebook tasks: did every cell run, and the value of each graded variable.

The executor (apps/executor/engines/python/run.py, runner "notebook") runs the cells, then reports
the variables named in ``engine.extract``. Facts per variable ``x``:

- ``nb.x.defined``: the notebook defined it;
- ``nb.x``: its value (a number, text or list), for the generic checks (``tolerance``, ``exact``,
  ``set_equals``) with the expected value in the rubric;
- ``nb.x.matches``: for a table (a DataFrame), whether it equals ``expected/x.csv``.
"""

from __future__ import annotations

from typing import Any

from grader_core.challenges import LoadedChallenge
from grader_core.facts import register
from grader_core.facts.tables import Table, compare, read_csv


@register("notebook.values", "notebook", {"nb.completed"})
def notebook_facts(model: dict[str, Any], challenge: LoadedChallenge | None) -> dict[str, Any]:
	if challenge is None:
		raise ValueError("notebook.values needs the challenge")
	f: dict[str, Any] = {"_warnings": []}
	cells = [c for c in model.get("cells") or [] if isinstance(c, dict)]
	completed = bool(model.get("completed"))
	f["nb.completed"] = completed
	if completed:
		f["nb.completed.detail"] = f"All {len(cells)} code cell(s) ran without errors."
	else:
		bad = next((c for c in cells if c.get("status") == "error"), None)
		err = str((bad or {}).get("error") or "").strip().splitlines()
		where = f"Cell {bad['index']}" if bad and bad.get("index") else "The notebook"
		f["nb.completed.detail"] = f"{where} stopped with an error" + (f": {err[-1][:400]}" if err else "") + "."

	grading = challenge.definition.grading
	values = model.get("values") if isinstance(model.get("values"), dict) else {}
	for name in challenge.definition.engine.get("extract") or []:
		entry = values.get(name) if isinstance(values.get(name), dict) else {}
		defined = bool(entry.get("defined"))
		f[f"nb.{name}.defined"] = defined
		if not defined:
			why = f"`{name}` was not defined" + ("" if completed else " (the notebook stopped before defining it)")
			for key in (f"nb.{name}", f"nb.{name}.matches", f"nb.{name}.defined"):
				f[f"{key}.detail"] = why + "."
			f[f"nb.{name}"] = None
			f[f"nb.{name}.matches"] = None
			continue
		value = entry.get("value")
		is_table = isinstance(value, dict) and value.get("kind") == "table"
		f[f"nb.{name}"] = None if is_table else value
		expected_path = challenge.expected_table(name)
		if expected_path is None:
			f[f"nb.{name}.matches"] = None
			continue
		if not is_table:
			f[f"nb.{name}.matches"] = False
			f[f"nb.{name}.matches.detail"] = f"`{name}` should be a pandas DataFrame."
			continue
		actual = Table(columns=[str(c) for c in value.get("columns") or []], rows=[list(r) for r in value.get("rows") or [] if isinstance(r, list)])
		cmp = compare(
			read_csv(expected_path),
			actual,
			abs_tol=float(grading.get("abs_tol", 1e-6)),
			rel_tol=float(grading.get("rel_tol", 1e-6)),
			ordered_rows=bool(grading.get("ordered_rows", False)),
		)
		if int(value.get("total_rows") or 0) > len(actual.rows) and cmp.rows_match is False:
			cmp.note = f"the table has {value.get('total_rows')} rows; only the first {len(actual.rows)} were checked"
		f[f"nb.{name}.matches"] = cmp.columns_match and cmp.rows_match
		f[f"nb.{name}.matches.detail"] = f"`{name}` matches the expected table." if f[f"nb.{name}.matches"] else f"`{name}` is not the expected table: {cmp.note}."
	return f
