"""Facts for SQL tasks: did the query run, are the columns right, are the rows right per dataset.

The executor (apps/executor/engines/python/run.py, runner "sql") runs the query in DuckDB once per
dataset group and reports the result table. The expected tables (``expected/<group>.csv``) never
leave the coordinator: comparison happens here.
"""

from __future__ import annotations

from typing import Any

from grader_core.challenges import DATASET_GROUPS, LoadedChallenge
from grader_core.facts import register
from grader_core.facts.tables import Comparison, Table, compare, read_csv

STATUS_TEXT = {
	"sql_error": "the query failed",
	"time_limit": "the query took too long",
	"memory_limit": "the query ran out of memory",
	"output_limit": "the result was too large",
	"runtime_error": "the query could not be run",
}


def judge(challenge: LoadedChallenge, model: dict[str, Any]) -> list[tuple[str, dict[str, Any], Comparison | None]]:
	"""One entry per dataset group: (group, the executor's result, the comparison or None if it didn't run)."""
	grading = challenge.definition.grading
	opts = {
		"abs_tol": float(grading.get("abs_tol", 1e-6)),
		"rel_tol": float(grading.get("rel_tol", 1e-6)),
		"ordered_rows": bool(grading.get("ordered_rows", False)),
		"ordered_columns": bool(grading.get("ordered_columns", False)),
	}
	runs = {r.get("group"): r for r in model.get("results") or [] if isinstance(r, dict)}
	out = []
	for group in DATASET_GROUPS:
		if group not in challenge.datasets:
			continue
		run = runs.get(group) or {"status": "runtime_error", "error": "not run"}
		cmp = None
		if run.get("status") == "ok":
			expected = read_csv(challenge.expected_table(group))
			actual = Table(columns=[str(c) for c in run.get("columns") or []], rows=[list(r) for r in run.get("rows") or [] if isinstance(r, list)])
			cmp = compare(expected, actual, **opts)
			if run.get("truncated") and cmp.rows_match is False:
				cmp.note = f"the result has more than {len(actual.rows)} rows"
		out.append((group, run, cmp))
	return out


@register("sql.result", "sql", {"sql.runs", "sql.columns", "sql.rows"})
def sql_facts(model: dict[str, Any], challenge: LoadedChallenge | None) -> dict[str, Any]:
	if challenge is None:
		raise ValueError("sql.result needs the challenge's datasets")
	f: dict[str, Any] = {"_warnings": []}
	judged = judge(challenge, model)
	sample = next((r for g, r, _ in judged if g == "sample"), {})
	ran = all(cmp is not None for _, _, cmp in judged)
	f["sql.runs"] = ran
	if ran:
		f["sql.runs.detail"] = "The query ran on every dataset."
	else:
		bad = next(r for _, r, cmp in judged if cmp is None)
		why = STATUS_TEXT.get(bad.get("status"), "the query could not be run")
		err = str(bad.get("error") or "").strip().splitlines()
		f["sql.runs.detail"] = why[:1].upper() + why[1:] + (f": {err[0][:500]}" if err else "") + "."
	sample_cmp = next((cmp for g, _, cmp in judged if g == "sample"), None)
	f["sql.columns"] = bool(sample_cmp and sample_cmp.columns_match)
	if sample_cmp is None:
		f["sql.columns.detail"] = "The query did not run on the sample data."
	else:
		f["sql.columns.detail"] = "The result has the expected columns." if sample_cmp.columns_match else f"The columns are wrong: {sample_cmp.note}."
	passed = sum(1 for _, _, cmp in judged if cmp and cmp.rows_match)
	f["sql.rows"] = {"passed": passed, "total": len(judged)}
	failures = []
	for group, run, cmp in judged:
		if cmp and cmp.rows_match:
			continue
		if cmp is None:
			failures.append(f"{group} data ({STATUS_TEXT.get(run.get('status'), 'not run')})")
		elif group == "sample":
			failures.append(f"sample data ({cmp.note})")
		else:  # hidden data: say that it's wrong, not what the right answer is
			failures.append(f"{group} data (wrong result)")
	f["sql.rows.detail"] = ("Failed: " + "; ".join(failures) + ".") if failures else "The result is correct on every dataset."
	if sample.get("truncated"):
		f["_warnings"].append("Only the first rows of the result were checked.")
	return f
