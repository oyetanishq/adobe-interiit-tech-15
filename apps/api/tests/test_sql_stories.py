"""SQL story cases (docs/sql-story-questions.md): what a student sees of a chapter, the case board, the hints
after a wrong run, and the offline validator that every chapter must pass before it reaches the seed."""

from __future__ import annotations

from typing import Any

import pytest

from api import bank, stories

STORY = {"case_id": "c1", "case_title": "The Case", "chapter": 2, "chapters": 3, "clue": "It was the butler.",
         "hints": ["Look at the join.", "Use LEFT JOIN.", "Then IS NULL."]}


def _q(qid: str, chapter: int | None = None, kind: str = "sql", **story: Any) -> bank.Question:
    s = {**STORY, **story}
    if chapter is not None:
        s["chapter"] = chapter
    return bank.Question(id=qid, topic_id="core_data.sql_querying", skill_id="core_data", software=kind, title=qid, level=1, story=s)


def test_public_story_never_carries_hints_or_the_clue() -> None:
    pub = bank.public(_q("sql-core-x-l1-01"))
    assert pub["story"] == {"case_id": "c1", "case_title": "The Case", "chapter": 2, "chapters": 3}
    assert bank.public(bank.Question(id="m", topic_id="t", skill_id="s", software="mcq", title="m"))["story"] is None


def test_hints_step_up_and_then_repeat_the_last() -> None:
    q = _q("a")
    assert stories.hint(q, 0) is None
    assert stories.hint(q, 1) == {"text": "Look at the join.", "step": 1, "of": 3}
    assert stories.hint(q, 3)["text"] == "Then IS NULL."
    assert stories.hint(q, 9)["step"] == 3


def _visual(expected: list[list[Any]], actual: list[list[Any]], ecols=("a",), acols=("a",), verdict="wrong_answer") -> dict[str, Any]:
    return {"kind": "sql", "datasets": [{
        "group": "sample", "visible": True, "verdict": verdict,
        "expected": {"columns": list(ecols), "rows": expected, "total": len(expected)},
        "actual": {"columns": list(acols), "rows": actual, "total": len(actual)},
    }]}


def test_diagnosis_names_what_differs_on_the_sample() -> None:
    assert stories.diagnose(_visual([[1]], [[1]], verdict="accepted")) is None
    assert "no column named `a`" in stories.diagnose(_visual([[1]], [[1]], acols=("cnt",)))
    assert "more than once" in stories.diagnose(_visual([[1], [2]], [[1], [1], [2]]))
    assert "lets in rows" in stories.diagnose(_visual([[1]], [[1], [2]]))
    assert "no rows" in stories.diagnose(_visual([[1]], []))
    assert "inner join drops" in stories.diagnose(_visual([[1], [2]], [[1]]))
    assert "NULL" in stories.diagnose(_visual([[1]], [[None]]))
    assert stories.diagnose({"kind": "tests"}) is None


def test_story_help_only_for_story_practicals() -> None:
    assert stories.story_help(bank.Question(id="p", topic_id="t", skill_id="s", software="sql", title="p"), None, 1) is None
    h = stories.story_help(_q("a"), {"visual": _visual([[1]], [])}, 2)
    assert h["hint"]["step"] == 2 and "no rows" in h["diagnosis"]


def test_board_orders_chapters_and_reveals_a_clue_only_when_solved(monkeypatch: pytest.MonkeyPatch) -> None:
    qs = [_q("ch3", 3, clue="c3"), _q("ch1", 1, clue="c1"), _q("ch2", 2, clue="c2"),
          _q("w1", kind="manual", after_chapter=2, chapter=None)]
    qs[3].story = {"case_id": "c1", "case_title": "The Case", "after_chapter": 2}
    monkeypatch.setattr(stories, "case_questions", lambda: {"c1": qs})
    done = {"ch1": {"status": "graded", "score": 1.0}, "ch2": {"status": "graded", "score": 0.3}}
    (case,) = stories.board(done)
    assert [c["id"] for c in case["chapters"]] == ["ch1", "ch2", "ch3"]
    assert [c["state"] for c in case["chapters"]] == ["solved", "tried", "new"]
    assert [c["clue"] for c in case["chapters"]] == ["c1", None, None]
    assert case["next"] == "ch2" and case["solved"] == 1 and not case["closed"]
    assert case["debriefs"] == [{"id": "w1", "after_chapter": 2, "title": "w1", "level": 1, "state": "new"}]


def test_a_run_that_matches_the_sample_is_not_a_miss() -> None:
    ok_run = {"status": "graded", "context": "run", "score": None, "result": {"visual": _visual([[1]], [[1]], verdict="accepted")}}
    bad_run = {"status": "graded", "context": "run", "score": None, "result": {"visual": _visual([[1]], [])}}
    assert not stories.missed(ok_run) and stories.missed(bad_run)
    assert stories.missed({"status": "graded", "context": "practice", "score": 0.3})
    assert not stories.missed({"status": "graded", "context": "practice", "score": 1.0})
    assert not stories.missed({"status": "pending", "context": "run"})
