"""The question bank's seed (docs/assessment/question-bank.md): the converter, versions, the grader's folders, the table sync,
and the version check before grading."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml

from api import bank, grader, questions
from api.engine import kb
from tests.conftest import API

REAL_SEED = API.parents[1] / "data" / "knowledge_base" / "questions"
sys.path.insert(0, str(API.parent / "grader" / "core" / "src"))  # the grader's own reader (it has no test suite)
from grader_core import challenges as grader_challenges
from grader_core import seed as grader_seed

_spec = importlib.util.spec_from_file_location("questions_to_seed", API / "scripts" / "questions_to_seed.py")
conv = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(conv)


@pytest.mark.skipif(not REAL_SEED.is_dir(), reason="no question seed in data/knowledge_base/questions")
def test_every_seeded_question_is_complete_and_on_a_roadmap_topic() -> None:
    rows = questions.records(REAL_SEED)
    assert rows
    assert len({r["id"] for r in rows}) == len(rows)
    for r in rows:
        assert r["topic_id"] in kb().topics, r["id"]
        assert kb().topic_domain.get(r["topic_id"]) == r["domain"], r["id"]
        assert r["hash"] == conv.content_hash(r), f"{r['id']}: edited by hand? rerun the converter"
        if r["kind"] == "mcq":
            assert r["answer"]["correct_option_id"] in {o["id"] for o in r["options"]}, r["id"]
        if r["kind"] == "practical":
            g = r["grading"]
            assert g["challenge"]["rubric"] and g["challenge"]["version"] == r["version"], r["id"]
        else:
            assert r["grading"] is None, r["id"]
    # what students see never carries an answer
    q = bank.build(rows).questions[next(r["id"] for r in rows if r["kind"] == "mcq")]
    assert "answer" not in bank.public(q) and "correct_option_id" not in json.dumps(bank.public(q))


@pytest.mark.skipif(not REAL_SEED.is_dir(), reason="no question seed in data/knowledge_base/questions")
def test_the_grader_loads_every_practical_from_the_seed(tmp_path: Path) -> None:
    loaded = grader_challenges.load_challenges(REAL_SEED)  # validated the way the grader starts
    practicals = [r for r in questions.records(REAL_SEED) if r["kind"] == "practical"]
    assert set(loaded) == {r["id"] for r in practicals}
    grader_seed.write(practicals, tmp_path)
    for r in practicals:
        assert loaded[r["id"]].definition.version == r["version"]  # the version the grader will report
        folder = tmp_path / r["id"]
        assert yaml.safe_load((folder / "challenge.yaml").read_text())["id"] == r["id"]
        assert (folder / "statement.md").read_text() == r["statement_md"]
        for rel, text in r["grading"]["files"].items():
            assert (folder / rel).read_text() == text


def test_a_file_path_cant_leave_its_folder(tmp_path: Path) -> None:
    bad = {"id": "code-x-1", "version": 1, "statement_md": "", "grading": {"challenge": {}, "files": {"../escape.txt": "no"}}}
    with pytest.raises(ValueError):
        grader_seed.write([bad], tmp_path / "out")
    assert not (tmp_path / "escape.txt").exists()
    seed = tmp_path / "seed"
    seed.mkdir()
    (seed / "sde.jsonl").write_text(json.dumps(bad) + "\n")
    with pytest.raises(grader_challenges.ChallengeError):
        grader_challenges.load_challenges(seed)


def _tiny_bank(root: Path) -> list[dict[str, Any]]:
    """A bank in the generator's layout: one MCQ and one coding task."""
    mcq = root / "mcq" / "mcq-sde-x-l1-01"
    mcq.mkdir(parents=True)
    (mcq / "statement.md").write_text("Which one?\n")
    (mcq / "question.yaml").write_text(yaml.safe_dump({"title": "Pick", "options": [{"id": "a", "text": "A"}, {"id": "b", "text": "B"}]}))
    (mcq / "answer.yaml").write_text(yaml.safe_dump({"correct_option_id": "b", "explanation": "B is right."}))
    code = root / "code" / "code-sde-x-l2-01"
    (code / "tests").mkdir(parents=True)
    (code / "statement.md").write_text("Print the sum.\n")
    (code / "challenge.yaml").write_text(yaml.safe_dump({"id": "code-sde-x-l2-01", "languages": ["python"], "rubric": [{"id": "basic", "marks": 100}]}))
    (code / "tests" / "1.in").write_text("1 2\n")
    index = [
        {"id": "mcq-sde-x-l1-01", "software": "mcq", "skill": "sde_x", "topic": "sde_x.t", "statement": "mcq/mcq-sde-x-l1-01/statement.md",
         "metadata": "mcq/mcq-sde-x-l1-01/question.yaml"},
        {"id": "code-sde-x-l2-01", "software": "code", "skill": "sde_x", "topic": "sde_x.t", "statement": "code/code-sde-x-l2-01/statement.md",
         "spec": "code/code-sde-x-l2-01/challenge.yaml"},
    ]
    (root / "index.json").write_text(json.dumps(index))
    return index


def test_a_changed_question_gets_a_new_version_and_an_unchanged_one_keeps_its_own(tmp_path: Path) -> None:
    src = tmp_path / "bank"
    _tiny_bank(src)
    out = tmp_path / "seed"
    conv.convert(src, out)
    first = {r["id"]: r for r in questions.records(out)}
    assert first["code-sde-x-l2-01"]["grading"]["files"] == {"tests/1.in": "1 2\n"}
    assert first["mcq-sde-x-l1-01"]["answer"]["correct_option_id"] == "b"
    assert conv.convert(src, out)["changed"] == 0  # nothing changed: same versions
    (src / "code" / "code-sde-x-l2-01" / "tests" / "1.in").write_text("3 4\n")  # a changed test case
    assert conv.convert(src, out)["changed"] == 1
    after = {r["id"]: r for r in questions.records(out)}
    assert after["code-sde-x-l2-01"]["version"] == first["code-sde-x-l2-01"]["version"] + 1
    assert after["code-sde-x-l2-01"]["grading"]["challenge"]["version"] == after["code-sde-x-l2-01"]["version"]
    assert after["mcq-sde-x-l1-01"]["version"] == first["mcq-sde-x-l1-01"]["version"]


def test_the_table_follows_the_seed(api_client: Any, tmp_path: Path) -> None:
    from api.db import connect

    seed = tmp_path / "seed"
    seed.mkdir()
    rows = questions.records()[:3]
    assert rows, "the test seed has questions"
    (seed / "other.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    try:
        with connect() as db:
            got = questions.sync(db, seed)
            assert got["total"] == 3 and got["removed"] > 0  # only the seed's questions remain
            assert questions.sync(db, seed) == {"written": 0, "removed": 0, "total": 3}  # unchanged: nothing rewritten
            changed = {**rows[0], "title": "Changed", "hash": "different"}
            (seed / "other.jsonl").write_text("".join(json.dumps(r) + "\n" for r in [changed, *rows[1:]]))
            assert questions.sync(db, seed)["written"] == 1
            assert db.execute("SELECT title FROM questions WHERE id = %s", (rows[0]["id"],)).fetchone()["title"] == "Changed"
            # a seed folder that isn't there changes nothing
            assert questions.sync(db, tmp_path / "missing")["total"] == 3
            bank.reload()
            assert set(bank.bank().questions) == {r["id"] for r in rows if r["kind"] != "mcq" or r.get("answer")}
    finally:
        with connect() as db:
            questions.sync(db)  # back to the test seed for the other tests
        bank.reload()


def test_grading_refuses_a_grader_copy_of_another_version(monkeypatch: pytest.MonkeyPatch) -> None:
    grader._versions.clear()
    monkeypatch.setattr(grader, "challenge", lambda cid: {"version": 2})
    grader.check_version("code-x", 2)  # same version: fine
    with pytest.raises(grader.GraderError, match="updated"):
        grader.check_version("code-y", 3)
