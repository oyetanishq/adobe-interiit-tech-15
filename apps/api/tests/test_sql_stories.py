"""SQL story cases (docs/assessment/sql-game/sql-story-questions.md): what a student sees of a chapter, the case board, the hints
after a wrong run, and the offline validator that every chapter must pass before it reaches the seed."""

from __future__ import annotations

from datetime import datetime, timedelta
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


def test_hints_are_shown_only_as_far_as_revealed() -> None:
    q = _q("a")
    assert stories.hint_state(q, 0) == {"shown": [], "total": 3}
    assert stories.hint_state(q, 2) == {"shown": ["Look at the join.", "Use LEFT JOIN."], "total": 3}
    assert stories.hint_state(bank.Question(id="p", topic_id="t", skill_id="s", software="sql", title="p"), 1) is None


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
    assert "no rows" in h["diagnosis"] and h["hints"] == {"shown": ["Look at the join.", "Use LEFT JOIN."], "total": 3}
    assert h["nudge"] is None


def test_a_sample_result_that_is_exactly_a_trap_names_the_mistake() -> None:
    trap = {"why": "> instead of >= drops the boundary", **stories.fingerprint(["a"], [[2], [3]])}
    q = _q("a", traps=[trap])
    assert stories.nudge(q, _visual([[1], [2], [3]], [[3], [2]])) == trap["why"]  # row order doesn't matter
    assert stories.nudge(q, _visual([[1], [2], [3]], [[2], [4]])) is None
    assert stories.nudge(q, _visual([[1], [2], [3]], [[2], [3]], acols=("b",))) is None  # other columns
    assert stories.nudge(q, _visual([[2], [3]], [[2], [3]], verdict="accepted")) is None
    big = stories.fingerprint(["a"], [[i] for i in range(60)])
    assert big["digest"] is None  # more rows than the grader shows: never matched


def test_board_orders_chapters_and_reveals_a_clue_only_when_solved(monkeypatch: pytest.MonkeyPatch) -> None:
    qs = [_q("ch3", 3, clue="c3"), _q("ch1", 1, clue="c1"), _q("ch2", 2, clue="c2"),
          _q("w1", kind="manual", after_chapter=2, chapter=None)]
    qs[3].story = {"case_id": "c1", "case_title": "The Case", "after_chapter": 2}
    monkeypatch.setattr(stories, "case_questions", lambda: {"c1": qs})
    history = {"ch1": [_a("practice", 1.0)], "ch2": [_a("practice", 0.3)], "ch3": [_a("run", None)]}
    (case,) = stories.board(history)
    assert [c["id"] for c in case["chapters"]] == ["ch1", "ch2", "ch3"]
    assert [c["state"] for c in case["chapters"]] == ["solved", "tried", "tried"]
    assert [c["clue"] for c in case["chapters"]] == ["c1", None, None]
    assert case["next"] == "ch2" and case["solved"] == 1 and not case["closed"]
    # solved stays solved after a later miss
    (case,) = stories.board({"ch1": [_a("practice", 1.0), _a("practice", 0.2)]})
    assert case["chapters"][0]["state"] == "solved"
    assert case["debriefs"] == [{"id": "w1", "after_chapter": 2, "title": "w1", "level": 1, "state": "new"}]


def test_a_run_that_matches_the_sample_is_not_a_miss() -> None:
    ok_run = {"status": "graded", "context": "run", "score": None, "result": {"visual": _visual([[1]], [[1]], verdict="accepted")}}
    bad_run = {"status": "graded", "context": "run", "score": None, "result": {"visual": _visual([[1]], [])}}
    assert not stories.missed(ok_run) and stories.missed(bad_run)
    assert stories.missed({"status": "graded", "context": "practice", "score": 0.3})
    assert not stories.missed({"status": "graded", "context": "practice", "score": 1.0})
    assert not stories.missed({"status": "pending", "context": "run"})


def _a(context: str, score: float | None, at: datetime | None = None, status: str = "graded") -> dict[str, Any]:
    return {"context": context, "status": status, "score": score, "at": at}


def test_a_chapters_score_counts_paid_hints_and_missed_submits() -> None:
    t = datetime(2026, 3, 1, 10, 0)
    rows = [_a("run", None, t), _a("practice", 0.3, t + timedelta(minutes=2)), _a("practice", 0.0, t + timedelta(minutes=3)),
            _a("practice", 1.0, t + timedelta(minutes=5)), _a("practice", 0.0, t + timedelta(minutes=9))]
    r = stories.record(rows, [t + timedelta(minutes=1), t + timedelta(minutes=8)])  # the second hint came after the solve
    assert r["state"] == "solved" and r["misses"] == 2 and r["paid_hints"] == 1 and r["hints"] == 2
    assert r["xp"] == 100 - 20 - 2 * 5 and r["seconds"] == 300
    assert stories.record([_a("practice", 0.0)] * 30)["xp"] == stories.FLOOR
    assert stories.record([])["state"] == "new"
    assert stories.rank(900, 900) == "Lead investigator" and stories.rank(600, 900) == "Investigator" and stories.rank(10, 900) == "Analyst"


CASE = {
    "intro_md": "It began.", "setting": "Campus", "brief": {"case_no": "002"},
    "tables": {"t1": {"about": "one", "columns": {"a": "the a"}}, "t2": {"about": "two", "columns": {"b": "the b"}}},
    "people": [
        {"key": "sec", "name": "The Secretary", "role": "Club secretary", "after": 0, "facts": [[0, "Called us in."]]},
        {"key": "kabir", "name": "Kabir", "role": "Competitor", "after": 2, "statement": "Not me.",
         "facts": [[2, "Opened the file."], [3, "From home."]], "status": [[2, "Person of interest", ""], ["v", "Responsible", "red"]]},
    ],
    "board": {
        "items": [
            {"id": "memo", "after": 0, "kind": "doc", "x": 10, "y": 10, "w": 200, "head": "MEMO", "title": "It began"},
            {"id": "k", "after": 2, "kind": "photo", "person": "kabir", "x": 300, "y": 400, "w": 150, "cap": "Kabir",
             "stamps": [{"after": 3, "text": "Prime suspect", "tone": "red"}], "ring": "v"},
            {"id": "log", "after": 3, "kind": "log", "x": 600, "y": 10, "w": 300, "head": "LOG", "rows": [["1", "2"]]},
        ],
        "links": [["memo", "k", 2], ["k", "log", 3, "dash"]],
    },
    "verdict": {"culprit": "kabir", "question": "WHO?", "name": "Kabir"},
}


def _case(monkeypatch: pytest.MonkeyPatch) -> list[bank.Question]:
    qs = [_q(f"ch{n}", n, clue=f"c{n}", chapters=3, tables=["t1"] if n == 1 else ["t1", "t2"], concept_label=f"C{n}",
             clue_title=f"T{n}", case=CASE) for n in (1, 2, 3)]
    monkeypatch.setattr(stories, "case_questions", lambda: {"c1": qs})
    return qs


def test_the_room_reveals_nothing_before_its_chapter_is_solved(monkeypatch: pytest.MonkeyPatch) -> None:
    _case(monkeypatch)
    r = stories.room("c1", {}, {})
    assert [c["open"] for c in r["chapters"]] == [True, False, False]
    assert [p["key"] for p in r["people"]] == ["sec"]
    assert [i["id"] for i in r["board"]["items"]] == ["memo"] and r["board"]["links"] == []
    assert r["verdict"] is None and r["score"]["rank"] is None
    assert [(t["name"], t["open"], bool(t["columns"])) for t in r["tables"]] == [("t1", True, True), ("t2", False, False)]
    assert all(c["clue"] is None for c in r["chapters"])
    assert stories.room("nope", {}, {}) is None


def test_the_room_after_two_chapters_and_after_the_last(monkeypatch: pytest.MonkeyPatch) -> None:
    _case(monkeypatch)
    win = [_a("practice", 1.0)]
    r = stories.room("c1", {"ch1": win, "ch2": win}, {"ch1": [None]})
    assert [c["open"] for c in r["chapters"]] == [True, True, True]
    assert r["chapters"][0]["clue"] == {"title": "T1", "text": "c1", "note": ""} and r["chapters"][2]["clue"] is None
    kabir = next(p for p in r["people"] if p["key"] == "kabir")
    assert kabir["facts"] == ["Opened the file."] and kabir["status"]["text"] == "Person of interest"
    photo = next(i for i in r["board"]["items"] if i["id"] == "k")
    assert photo["stamp"] is None and photo["ring"] is False
    assert [(lk["from"], lk["to"]) for lk in r["board"]["links"]] == [("memo", "k")]
    assert r["chapters"][0]["hints"] == ["Look at the join."] and r["chapters"][0]["xp"] == 80
    assert r["verdict"] is None

    closed = stories.room("c1", {"ch1": win, "ch2": win, "ch3": win}, {})
    assert closed["closed"] and closed["verdict"]["culprit"] == "kabir" and closed["score"]["rank"] == "Lead investigator"
    kabir = next(p for p in closed["people"] if p["key"] == "kabir")
    assert kabir["status"] == {"text": "Responsible", "tone": "red"}
    photo = next(i for i in closed["board"]["items"] if i["id"] == "k")
    assert photo["stamp"]["text"] == "Prime suspect" and photo["ring"] is True


def test_a_chapter_started_elsewhere_opens_but_reveals_only_its_own_finds(monkeypatch: pytest.MonkeyPatch) -> None:
    _case(monkeypatch)
    r = stories.room("c1", {"ch3": [_a("practice", 1.0)]}, {})
    assert [c["open"] for c in r["chapters"]] == [True, False, True]
    assert [i["id"] for i in r["board"]["items"]] == ["memo", "log"]  # chapter 3's find is pinned
    assert r["board"]["links"] == []  # but its string to Kabir's photo waits for chapter 2
    assert "kabir" not in [p["key"] for p in r["people"]]  # Kabir is revealed by chapter 2


# --- through the API, against the throwaway database (skipped without one: see conftest.py) -----------------


def test_the_room_and_its_hints_through_the_api(api_client: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from fastapi.testclient import TestClient

    from api.config import get_settings
    from api.db import connect
    from api.main import app
    from tests.seeded import plain_students

    qs = {q.id: q for q in _case(monkeypatch)}
    real_get = bank.get
    monkeypatch.setattr(bank, "get", lambda qid: qs.get(qid) or real_get(qid))
    p = plain_students()[3 % len(plain_students())]
    c = TestClient(app)
    assert c.post("/api/auth/login", json={"email": p["email"], "password": get_settings().seed_student_password}).status_code == 200
    with connect() as db:
        uid = db.execute("SELECT id FROM users WHERE email = %s", (p["email"],)).fetchone()["id"]
        db.execute("DELETE FROM story_hints WHERE user_id = %s", (uid,))
    try:
        room = c.get("/api/me/practice/cases/c1").json()
        one, two = room["chapters"][0], room["chapters"][1]
        assert (one["open"], two["open"]) == (True, False)
        assert (one["hints"], one["hints_total"], one["hints_paid"]) == ([], 3, 0)
        assert [t["open"] for t in room["tables"]] == [True, False] and room["tables"][1]["columns"] == []
        assert room["verdict"] is None and room["score"]["xp"] == 0

        assert c.post("/api/me/questions/ch1/hint").json() == {"shown": ["Look at the join."], "total": 3}
        for _ in range(4):  # one at a time, never past the last
            last = c.post("/api/me/questions/ch1/hint").json()
        assert last == {"shown": ["Look at the join.", "Use LEFT JOIN.", "Then IS NULL."], "total": 3}
        one = c.get("/api/me/practice/cases/c1").json()["chapters"][0]
        assert (len(one["hints"]), one["hints_paid"], one["state"]) == (3, 3, "new")

        assert c.get("/api/me/practice/cases/no-such-case").status_code == 404
        assert c.post("/api/me/questions/no-such-question/hint").status_code == 404
    finally:
        with connect() as db:
            db.execute("DELETE FROM story_hints WHERE user_id = %s", (uid,))
