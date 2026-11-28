"""Facts for coding tasks (C++ or Python): compile/syntax result and per-group test verdicts.

The executor (apps/executor/engines/cpp/run.py or engines/python/run.py) compiles or
syntax-checks the program, runs it, and reports raw stdout per test. Expected outputs never leave the coordinator:
comparison happens here, against ``challenges/<id>/cases/<group>/<name>.out``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from grader_core.challenges import CASE_GROUPS, LoadedChallenge, TestCase
from grader_core.facts import register

VERDICT_TEXT = {
	"accepted": "accepted",
	"wrong_answer": "wrong answer",
	"time_limit": "time limit exceeded",
	"memory_limit": "memory limit exceeded",
	"runtime_error": "runtime error",
	"output_limit": "output limit exceeded",
	"not_run": "not run",
}


@dataclass
class Verdict:
	case: TestCase
	verdict: str
	time_ms: float | None
	note: str  # human-readable reason (only detailed for visible tests)
	actual: str


def _tokens(text: str) -> list[str]:
	return text.split()


def _num(tok: str) -> float | None:
	try:
		v = float(tok)
	except ValueError:
		return None
	return v if math.isfinite(v) else None


def compare_outputs(expected: str, actual: str, abs_tol: float, rel_tol: float) -> tuple[bool, str]:
	"""Whitespace-insensitive, numbers within tolerance, everything else exact."""
	exp, act = _tokens(expected), _tokens(actual)
	for i, e in enumerate(exp):
		if i >= len(act):
			return False, f"output ended after {len(act)} value(s); expected {len(exp)}"
		a = act[i]
		ev, av = _num(e), _num(a)
		if ev is not None and av is not None:
			if abs(av - ev) > max(abs_tol, rel_tol * abs(ev)):
				return False, f"value {i + 1}: expected {e}, got {a}"
		elif e != a:
			return False, f"value {i + 1}: expected '{e}', got '{a[:40]}'"
	if len(act) > len(exp):
		return False, f"{len(act) - len(exp)} unexpected extra value(s) after the expected output"
	return True, ""


def judge_all(challenge: LoadedChallenge, model: dict[str, Any]) -> list[Verdict]:
	grading = challenge.definition.grading
	abs_tol = float(grading.get("abs_tol", 1e-6))
	rel_tol = float(grading.get("rel_tol", 1e-6))
	runs = {t.get("id"): t for t in model.get("tests") or [] if isinstance(t, dict)}
	out: list[Verdict] = []
	for case in challenge.cases:
		run = runs.get(case.id)
		if not model.get("compiled") or run is None:
			out.append(Verdict(case, "not_run", None, "the program was not run", ""))
			continue
		status = run.get("status")
		actual = str(run.get("stdout") or "")
		time_ms = run.get("time_ms")
		if status == "ok":
			ok, why = compare_outputs(case.output_path.read_text(), actual, abs_tol, rel_tol)
			out.append(Verdict(case, "accepted" if ok else "wrong_answer", time_ms, why, actual))
		elif status in VERDICT_TEXT:
			note = ""
			if status == "runtime_error":
				note = str(run.get("error") or "")[:300] or (f"signal {run['signal']}" if run.get("signal") else f"exit code {run.get('exit_code')}")
			out.append(Verdict(case, status, time_ms, note, actual))
		else:
			out.append(Verdict(case, "runtime_error", time_ms, "unknown result", actual))
	return out


def language(model: dict[str, Any]) -> str:
	return "python" if model.get("application") == "python" else "cpp"


@register("code.tests", "code", {"code.compiled", "code.warning_free", *(f"tests.{g}" for g in CASE_GROUPS)})
def code_facts(model: dict[str, Any], challenge: LoadedChallenge | None) -> dict[str, Any]:
	if challenge is None:
		raise ValueError("code.tests needs the challenge's test cases")
	f: dict[str, Any] = {"_warnings": []}
	compiled = bool(model.get("compiled"))
	tool = model.get("app_version") or ("Python" if language(model) == "python" else "the compiler")
	diagnostics = str(model.get("diagnostics") or "").strip()
	f["code.compiled"] = compiled
	first = "\n".join(diagnostics.splitlines()[:6])[:700]
	if language(model) == "python":  # "compiles" means the file parses
		f["code.compiled.detail"] = f"The code is valid {tool}." if compiled else (f"Syntax error ({tool}): {first}" if first else f"Syntax error ({tool}).")
	elif compiled:
		f["code.compiled.detail"] = f"Compiled successfully with {tool}."
	else:
		f["code.compiled.detail"] = f"Compilation failed with {tool}: {first}" if first else f"Compilation failed with {tool}."
	warnings = int(model.get("warnings") or 0)
	f["code.warning_free"] = compiled and warnings == 0
	f["code.warning_free.detail"] = "No compiler warnings." if f["code.warning_free"] else (f"{warnings} compiler warning(s)." if compiled else "Did not compile.")

	verdicts = judge_all(challenge, model)
	for group in CASE_GROUPS:
		group_verdicts = [v for v in verdicts if v.case.group == group]
		if not group_verdicts:
			f[f"tests.{group}"] = None
			continue
		passed = sum(v.verdict == "accepted" for v in group_verdicts)
		f[f"tests.{group}"] = {"passed": passed, "total": len(group_verdicts)}
		failures = []
		for v in group_verdicts:
			if v.verdict == "accepted":
				continue
			reason = VERDICT_TEXT[v.verdict]
			if v.case.visible and v.note:
				reason += f": {v.note}"
			elif v.verdict == "runtime_error" and v.note:
				reason += f" ({v.note})"
			failures.append(f"{v.case.id} ({reason})")
		f[f"tests.{group}.detail"] = ("Failed: " + "; ".join(failures) + ".") if failures else "All tests passed."
	return f
