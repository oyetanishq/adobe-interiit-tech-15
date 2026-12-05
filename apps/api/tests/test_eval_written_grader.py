"""The marking test's counting (scripts/eval_written_grader.py; docs/assessment/mastery-checks.md 3), on replies made here from
the examples' known ticks, so no model is called. Real replies are recorded with --live --record and replayed the
same way."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "eval_written_grader.py"
spec = importlib.util.spec_from_file_location("eval_written_grader", SCRIPT)
grader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(grader)


def reply(case: dict[str, Any], found: set[str]) -> dict[str, Any]:
    """What a model would answer: the checks in `found` ticked, each quoting the start of the answer."""
    quote = case["answer"][:60]
    ids = [ch["id"] for crit in case["guide"]["criteria"] for ch in crit["checks"]]
    return {"checks": [{"id": i, "found": i in found, "quote": quote if i in found else ""} for i in ids], "feedback": ""}


@pytest.fixture(scope="module")
def cases() -> list[dict[str, Any]]:
    items = grader.cases()
    if not items:
        pytest.skip("the question bank has no marking guides")
    return items[:20]


def test_a_grader_that_matches_the_known_ticks_passes(cases):
    out = grader.evaluate(cases, {c["key"]: [reply(c, set(c["found"]))] for c in cases})
    assert out["agreement"] == 1.0 and out["score_error"] < 0.001 and out["pass"] and not out["missing"]


def test_a_grader_that_ticks_everything_fails(cases):
    every = {c["key"]: [reply(c, {ch["id"] for crit in c["guide"]["criteria"] for ch in crit["checks"]})] for c in cases}
    out = grader.evaluate(cases, every)
    assert out["agreement"] < grader.AGREEMENT and not out["pass"]


def test_a_quote_not_in_the_answer_earns_nothing(cases):
    c = cases[0]
    r = reply(c, set(c["found"]))
    for ch in r["checks"]:
        ch["quote"] = "words the student never wrote at all"
    out = grader.evaluate([c], {c["key"]: [r]})
    assert out["score_error"] == pytest.approx(len(c["found"]) / sum(len(x["checks"]) for x in c["guide"]["criteria"]), abs=1e-3)


def test_marking_twice_keeps_only_the_points_both_runs_gave(cases):
    c = next(x for x in cases if x["found"])
    first, second = reply(c, set(c["found"])), reply(c, set(c["found"][1:]))
    out = grader.evaluate([c], {c["key"]: [first, second]}, twice=True)
    assert out["runs_disagreed"] == 1.0
    assert out["score_error"] == pytest.approx(1 / sum(len(x["checks"]) for x in c["guide"]["criteria"]), abs=1e-3)
