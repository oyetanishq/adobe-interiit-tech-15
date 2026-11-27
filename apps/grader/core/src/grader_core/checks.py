"""Generic deterministic checks.

A check compares a *fact* (a named value computed from the extracted engineering
model, see :mod:`grader_core.facts`) with the expected value declared in
``challenge.yaml``. Checks never award partial marks; the evaluator turns a
passed check into full marks for the criterion.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from grader_core.challenges import Criterion

Facts = dict[str, Any]


@dataclass
class Outcome:
	passed: bool
	explanation: str
	actual: Any = None
	expected: Any = None
	tolerance: float | None = None
	score: float | None = None  # 0..1 for proportional checks; None = all-or-nothing on ``passed``


CheckFn = Callable[[Criterion, Facts], Outcome]
CHECKS: dict[str, CheckFn] = {}


def register(name: str) -> Callable[[CheckFn], CheckFn]:
	def deco(fn: CheckFn) -> CheckFn:
		CHECKS[name] = fn
		return fn

	return deco


# ── helpers ──────────────────────────────────────────────────────────────────


def fmt(v: Any) -> str:
	if isinstance(v, bool):
		return "yes" if v else "no"
	if isinstance(v, float):
		if math.isnan(v):
			return "n/a"
		mag = abs(v)
		if mag == 0:
			return "0"
		if mag >= 100:
			s = f"{v:.2f}"
		elif mag >= 1:
			s = f"{v:.3f}"
		else:
			s = f"{v:.4g}"
		return s.rstrip("0").rstrip(".") if "." in s and "e" not in s else s
	if isinstance(v, (list, tuple)):
		return "[" + ", ".join(fmt(x) for x in v) + "]"
	return str(v)


def _u(c: Criterion) -> str:
	return f" {c.unit}" if c.unit else ""


def _num(v: Any) -> float | None:
	if isinstance(v, bool) or v is None:
		return None
	try:
		f = float(v)
	except (TypeError, ValueError):
		return None
	return None if math.isnan(f) else f


def _norm(v: Any) -> Any:
	return v.strip().lower() if isinstance(v, str) else v


def _round(v: Any) -> Any:
	if isinstance(v, float):
		return round(v, 6)
	if isinstance(v, list):
		return [_round(x) for x in v]
	if isinstance(v, dict):
		return {k: _round(x) for k, x in v.items()}
	return v


def _missing(c: Criterion, facts: Facts, what: str | None = None) -> Outcome:
	detail = facts.get(f"{c.fact}.detail")
	msg = f"Could not determine {what or c.label.lower()} from the submission."
	if detail:
		msg += f" {detail}"
	return Outcome(False, msg, actual=None, expected=_round(c.expected))


def _tol(c: Criterion, expected: float) -> float:
	if c.tolerance is not None:
		return float(c.tolerance)
	if c.tolerance_pct is not None:
		return abs(expected) * float(c.tolerance_pct) / 100.0
	return 1e-9


# ── checks ───────────────────────────────────────────────────────────────────


@register("tolerance")
def check_tolerance(c: Criterion, facts: Facts) -> Outcome:
	actual = _num(facts.get(c.fact))
	if c.expected_fact:
		expected = _num(facts.get(c.expected_fact))
		if expected is None:
			ref_detail = facts.get(f"{c.expected_fact}.detail") or "it could not be computed."
			if actual is None and c.params.get("allow_absent"):
				# e.g. no vapour phase in both the student's results and the reference flash
				return Outcome(True, f"Not applicable: {ref_detail}")
			return Outcome(False, f"Reference value is unavailable: {ref_detail}", actual=_round(actual))
	else:
		expected = _num(c.expected)
	if expected is None:
		raise ValueError(f"criterion {c.id}: expected value missing")
	if actual is None:
		return _missing(c, facts)
	tol = _tol(c, expected)
	passed = abs(actual - expected) <= tol + 1e-12
	verdict = "within" if passed else "outside"
	return Outcome(
		passed,
		f"Measured {fmt(actual)}{_u(c)}; expected {fmt(expected)} ± {fmt(tol)}{_u(c)} ({verdict} tolerance).",
		actual=_round(actual),
		expected=_round(expected),
		tolerance=_round(tol),
	)


@register("exact")
def check_exact(c: Criterion, facts: Facts) -> Outcome:
	actual = facts.get(c.fact)
	if actual is None:
		return _missing(c, facts)
	passed = _norm(actual) == _norm(c.expected)
	return Outcome(passed, f"Found {fmt(actual)}{_u(c)}; expected {fmt(c.expected)}{_u(c)}.", actual=_round(actual), expected=_round(c.expected))


@register("set_equals")
def check_set_equals(c: Criterion, facts: Facts) -> Outcome:
	actual = facts.get(c.fact)
	if actual is None:
		return _missing(c, facts)
	a = {_norm(x) for x in actual}
	e = {_norm(x) for x in c.expected}
	if a == e:
		return Outcome(True, f"Found exactly the required set: {', '.join(sorted(map(str, actual)))}.", actual=list(actual), expected=list(c.expected))
	parts = []
	if e - a:
		parts.append("missing " + ", ".join(sorted(map(str, e - a))))
	if a - e:
		parts.append("unexpected " + ", ".join(sorted(map(str, a - e))))
	return Outcome(False, f"Found {', '.join(map(str, actual)) or 'none'}: " + "; ".join(parts) + ".", actual=list(actual), expected=list(c.expected))


@register("one_of")
def check_one_of(c: Criterion, facts: Facts) -> Outcome:
	actual = facts.get(c.fact)
	if actual is None:
		return _missing(c, facts)
	allowed = [_norm(x) for x in c.expected]
	passed = _norm(actual) in allowed
	label = facts.get(f"{c.fact}.label", actual)
	accepted = ", ".join(map(str, c.params.get("display", c.expected)))
	return Outcome(passed, f"Found {label}; accepted: {accepted}.", actual=label, expected=c.params.get("display", c.expected))


@register("is_true")
def check_is_true(c: Criterion, facts: Facts) -> Outcome:
	actual = facts.get(c.fact)
	detail = facts.get(f"{c.fact}.detail")
	if actual is None:
		return _missing(c, facts)
	passed = bool(actual)
	msg = detail or ("Requirement met." if passed else "Requirement not met.")
	return Outcome(passed, msg, actual=passed, expected=True)


@register("list_within")
def check_list_within(c: Criterion, facts: Facts) -> Outcome:
	actual = facts.get(c.fact)
	if actual is None:
		return _missing(c, facts)
	a = sorted((_num(x) for x in actual if _num(x) is not None), reverse=True)
	e = sorted((float(x) for x in c.expected), reverse=True)
	tol = float(c.tolerance or 0.0)
	if len(a) != len(e):
		return Outcome(False, f"Found {len(a)} values {fmt(a)}{_u(c)}; expected {len(e)} values {fmt(e)}{_u(c)}.", actual=_round(a), expected=e, tolerance=tol)
	passed = all(abs(x - y) <= tol + 1e-12 for x, y in zip(a, e))
	return Outcome(passed, f"Measured {fmt(a)}{_u(c)}; expected {fmt(e)} ± {fmt(tol)}{_u(c)}.", actual=_round(a), expected=e, tolerance=tol)


STREAM_LABELS = {
	"temperature_c": "T (°C)",
	"pressure_kpa": "P (kPa)",
	"mass_flow_kg_h": "Mass flow (kg/h)",
	"molar_flow_kmol_h": "Molar flow (kmol/h)",
	"vapor_fraction": "Vapour fraction",
}


def stream_label(key: str) -> str:
	if key.startswith("x_"):
		return f"x {key[2:].capitalize()}"
	return STREAM_LABELS.get(key, key)


@register("match_streams")
def check_match_streams(c: Criterion, facts: Facts) -> Outcome:
	"""Order-independent match of a list of stream property dicts.

	``expected`` is a list of ``{property: value}`` or ``{property: [value, abs_tolerance]}``.
	Students may name and order streams however they like. Only the specified
	properties are reported back as evidence.
	"""
	actual = facts.get(c.fact)
	if actual is None:
		return _missing(c, facts)
	expected: list[dict[str, Any]] = c.expected or []

	def spec(want: Any) -> tuple[Any, float | None]:
		return (float(want[0]), float(want[1])) if isinstance(want, list) else (want, None)

	shown_expected = [{stream_label(k): (f"{fmt(spec(w)[0])} ± {fmt(spec(w)[1])}" if spec(w)[1] is not None else fmt(w)) for k, w in s.items()} for s in expected]

	def view(stream: dict[str, Any], keys: list[str]) -> dict[str, Any]:
		return {"Stream": stream.get("tag", "?"), **{stream_label(k): _round(stream.get(k)) for k in keys}}

	if len(actual) != len(expected):
		keys = sorted({k for s in expected for k in s})
		return Outcome(False, f"Found {len(actual)} feed stream(s); expected {len(expected)}.", actual=[view(s, keys) for s in actual], expected=shown_expected)

	def mismatches(stream: dict[str, Any], want_spec: dict[str, Any]) -> list[str]:
		out = []
		for key, want in want_spec.items():
			value, tol = spec(want)
			got = stream.get(key)
			name = f"{stream.get('tag', '?')}: {stream_label(key)}"
			if tol is None:
				if _norm(got) != _norm(value):
					out.append(f"{name} = {fmt(got)} (expected {fmt(value)})")
			else:
				g = _num(got)
				if g is None or abs(g - value) > tol + 1e-12:
					out.append(f"{name} = {fmt(g)} (expected {fmt(value)} ± {fmt(tol)})")
		return out

	best: tuple[list[str], tuple] | None = None
	for perm in itertools.permutations(actual):
		errs = [m for s, sp in zip(perm, expected) for m in mismatches(s, sp)]
		if best is None or len(errs) < len(best[0]):
			best = (errs, perm)
		if not errs:
			break
	errs, perm = best if best else ([], tuple(actual))
	shown_actual = [view(s, list(sp)) for s, sp in zip(perm, expected)]
	msg = "All streams match the specification." if not errs else "Mismatches: " + "; ".join(errs) + "."
	return Outcome(not errs, msg, actual=shown_actual, expected=shown_expected)


@register("fraction")
def check_fraction(c: Criterion, facts: Facts) -> Outcome:
	"""Proportional marks: the fact is ``{"passed": n, "total": m}`` (e.g. a group of test cases).

	Marks awarded = round(marks × n / m); this is a predefined rule, not judgement.
	"""
	value = facts.get(c.fact)
	if not isinstance(value, dict) or not value.get("total"):
		return _missing(c, facts)
	passed, total = int(value["passed"]), int(value["total"])
	detail = facts.get(f"{c.fact}.detail") or ""
	msg = f"{passed} of {total} passed." + (f" {detail}" if detail and passed < total else "")
	return Outcome(passed == total, msg, actual=f"{passed}/{total}", expected=f"{total}/{total}", score=passed / total)


@register("all")
def check_all(c: Criterion, facts: Facts) -> Outcome:
	"""Composite: passes only if every sub-check in ``items`` passes."""
	outcomes = [(item, run_check(item, facts)) for item in c.items]
	failed = [(i, o) for i, o in outcomes if not o.passed]
	actual = {i.label: o.actual for i, o in outcomes}
	expected = {i.label: o.expected for i, o in outcomes}
	if not failed:
		return Outcome(True, " ".join(f"{i.label}: {o.explanation}" for i, o in outcomes), actual=actual, expected=expected)
	return Outcome(False, " ".join(f"{i.label}: {o.explanation}" for i, o in failed), actual=actual, expected=expected)


def run_check(c: Criterion, facts: Facts) -> Outcome:
	return CHECKS[c.check](c, facts)
