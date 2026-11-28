"""Deterministic evaluator: model.json → facts → checks → report.

Marks are computed here and only here. Nothing downstream (LLM included) may
change them.
"""

from __future__ import annotations

import logging
from typing import Any

from grader_core import EVALUATOR_VERSION
from grader_core.challenges import Challenge, LoadedChallenge
from grader_core.checks import run_check
from grader_core.facts import FACTS
from grader_core.report import AppInfo, CriterionResult, Report

log = logging.getLogger(__name__)

APP_NAMES = {"dwsim": "DWSIM", "freecad": "FreeCAD", "openfoam": "OpenFOAM", "sql": "DuckDB", "notebook": "Python"}
# Coding tasks name the tool from what actually ran (model.json "application").
CODE_APP_NAMES = {"cpp": "GCC", "python": "Python"}


def _app_name(challenge: Challenge, model: dict[str, Any]) -> str:
	if challenge.software == "code":
		return CODE_APP_NAMES.get(str(model.get("application")), "GCC")
	return APP_NAMES.get(challenge.software, challenge.software)


def compute_facts(challenge: Challenge, model: dict[str, Any], loaded: LoadedChallenge | None = None) -> dict[str, Any]:
	return FACTS[challenge.facts](model, loaded)


def evaluate(challenge: Challenge, model: dict[str, Any], *, challenge_files: LoadedChallenge | None = None) -> Report:
	"""Grade ``model`` against ``challenge``. ``challenge_files`` gives facts modules access to
	challenge data on disk (e.g. expected outputs of hidden C++ tests)."""
	facts = compute_facts(challenge, model, challenge_files)
	results: dict[str, CriterionResult] = {}
	warnings: list[str] = list(facts.get("_warnings", []))

	for c in challenge.rubric:
		blocked = [d for d in c.depends_on if results[d].status != "passed"]
		if blocked:
			labels = ", ".join(results[d].label for d in blocked)
			results[c.id] = CriterionResult(
				id=c.id,
				label=c.label,
				max_marks=c.marks,
				awarded_marks=0,
				status="not_evaluated",
				unit=c.unit,
				explanation=f"Not evaluated because a prerequisite failed: {labels}.",
			)
			continue
		try:
			o = run_check(c, facts)
		except Exception:  # a broken rule must never crash grading
			log.exception("check %s failed for challenge %s", c.id, challenge.id)
			warnings.append(f"Internal error while evaluating '{c.label}'.")
			results[c.id] = CriterionResult(
				id=c.id, label=c.label, max_marks=c.marks, awarded_marks=0, status="failed", unit=c.unit, explanation="This criterion could not be evaluated."
			)
			continue
		if o.score is not None:
			awarded = round(c.marks * max(0.0, min(1.0, o.score)))
			status = "passed" if o.passed else ("partial" if awarded > 0 else "failed")
		else:
			awarded = c.marks if o.passed else 0
			status = "passed" if o.passed else "failed"
		results[c.id] = CriterionResult(
			id=c.id,
			label=c.label,
			max_marks=c.marks,
			awarded_marks=awarded,
			status=status,
			expected=o.expected,
			actual=o.actual,
			unit=c.unit,
			tolerance=o.tolerance,
			explanation=o.explanation,
		)

	criteria = [results[c.id] for c in challenge.rubric]
	total = sum(c.max_marks for c in criteria)
	obtained = sum(c.awarded_marks for c in criteria)
	return Report(
		challenge_id=challenge.id,
		challenge_version=challenge.version,
		total_marks=total,
		obtained_marks=obtained,
		percentage=round(100.0 * obtained / total, 1) if total else 0.0,
		criteria=criteria,
		app=AppInfo(name=_app_name(challenge, model), version=model.get("app_version")),
		evaluator_version=EVALUATOR_VERSION,
		warnings=warnings,
	)
