"""The offline validator every SQL story chapter must pass before it reaches the seed (docs/assessment/sql-game/sql-story-questions.md,
5.2): a trap that gives the right answer, a reference that skips its concept, DuckDB-only syntax, an answer that
hard-coding the sample would match, and a column DuckDB misreads as a date are all rejected."""

from __future__ import annotations

import sys
from typing import Any

import pytest

from tests.conftest import API

pytest.importorskip("duckdb")  # dev dependency: the validator runs offline, not in the api image
pytest.importorskip("sqlglot")
sys.path.insert(0, str(API.parents[1] / "questions-generator" / "part-b"))
from lib import validate  # noqa: E402
from lib.world import Table  # noqa: E402


def _world(extra: list[list[Any]]) -> dict[str, Table]:
    people = Table(["id", "name", "team"])
    for r in [[1, "Asha", "A"], [2, "Bo", "A"], [3, "Cy", "B"]] + extra:
        people.add(*r)
    subs = Table(["sub_id", "person_id"])
    subs.add(10, 1)
    subs.add(11, None)
    return {"people": people, "subs": subs}


def _check(ch: dict[str, Any]) -> list[str]:
    worlds = {"sample": _world([]), "hidden": _world([[4, "Di", "A"]])}
    cons = {v: validate.connect(w) for v, w in worlds.items()}
    return validate.check_chapter({"columns": ["name"], "level": 2, "chapter": 1, "id": "x", **ch}, cons, worlds).errors


GOOD = {
    "reference": "SELECT p.name FROM people p LEFT JOIN subs s ON s.person_id = p.id WHERE p.team = 'A' AND s.sub_id IS NULL",
    "concepts": ["anti_join"],
    "traps": [
        {"why": "inner join", "sql": "SELECT p.name FROM people p JOIN subs s ON s.person_id = p.id WHERE p.team = 'A'"},
        {"why": "NOT IN with NULL", "sql": "SELECT name FROM people WHERE team = 'A' AND id NOT IN (SELECT person_id FROM subs)"},
    ],
}


def test_a_good_chapter_passes() -> None:
    assert _check(GOOD) == []


def test_a_trap_that_gives_the_right_answer_is_rejected() -> None:
    errs = _check({**GOOD, "traps": GOOD["traps"] + [{"why": "same thing", "sql": GOOD["reference"].replace("p.name", "name")}]})
    assert any("trap passes" in e for e in errs)


def test_a_reference_that_skips_its_concept_or_is_duckdb_only_is_rejected() -> None:
    assert any("doesn't use rank" in e for e in _check({**GOOD, "concepts": ["rank"]}))
    qualify = "SELECT name FROM people QUALIFY ROW_NUMBER() OVER (PARTITION BY team ORDER BY id) = 1"
    assert any("QUALIFY" in e for e in _check({**GOOD, "reference": qualify, "concepts": []}))


def test_same_answer_on_both_datasets_is_rejected() -> None:
    errs = _check({**GOOD, "reference": "SELECT name FROM people WHERE id = 2"})
    assert any("hard-coded answer would pass" in e for e in errs)


def test_a_column_duckdb_reads_as_a_date_is_rejected() -> None:
    nets = Table(["ip_prefix"])
    nets.add("10.5.4")
    con = validate.connect({"nets": nets})
    assert validate.type_errors(con, {"nets": nets})


def test_an_alternate_reading_that_gets_another_answer_is_rejected() -> None:
    fair = {"why": "NOT EXISTS", "sql": "SELECT p.name FROM people p WHERE p.team = 'A' AND NOT EXISTS (SELECT 1 FROM subs s WHERE s.person_id = p.id)"}
    assert _check({**GOOD, "alternates": [fair]}) == []
    unfair = {"why": "any team", "sql": "SELECT p.name FROM people p WHERE NOT EXISTS (SELECT 1 FROM subs s WHERE s.person_id = p.id)"}
    assert any("reads two ways" in e for e in _check({**GOOD, "alternates": [unfair]}))
