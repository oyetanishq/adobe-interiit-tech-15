"""Checks (api/checks.py, api/routes/checks.py; docs/assessment/mastery-checks.md 2.1-2.7).

The ladder runs on the fixture bank without a database; the routes run against the throwaway database (skipped
without one, see conftest.py)."""

from __future__ import annotations

import itertools
from collections.abc import Iterator
from datetime import datetime, timedelta
from typing import Any

import pytest

from api import answers, bank, checks, difficulty, llm
from api.roadmap.evidence import P0
from tests.seeded import plain_students

GRAPHS = "dsa.graphs"
WRITTEN = "interview_communication.explaining_work"
NOW = datetime(2025, 8, 4, 10, 0)


def pools(topic: str) -> dict[str, list[bank.Question]]:
    return {k: bank.topic_questions(topic, k) for k in ("mcq", "written", "practical")}


def run(state: dict[str, Any], topic: str, answer, met: set[str] = frozenset(), seed: str = "s") -> list[bank.Question]:
    """Drive a check to its end; `answer(q)` gives the score of each item."""
    asked = []
    for _ in range(20):
        q = checks.next_item(state, pools(topic), set(met), {}, {}, NOW, seed)
        if q is None:
            break
        asked.append(q)
        checks.record(state, q, answer(q), True, 60_000)
        checks.advance(state)
    return asked


# ---------------------------------------------------------------- the ladder


def test_two_right_climbs_to_a_written_item_and_ends_after_it():
    state = checks.new_state(WRITTEN, "practice", P0, (1, 3), None, 10)
    asked = run(state, WRITTEN, lambda q: 1.0 if q.kind == "mcq" else 0.8)
    kinds = [q.kind for q in asked]
    if not pools(WRITTEN)["mcq"]:
        assert kinds == ["written"]
    else:
        assert kinds[-1] == "written" and kinds.count("written") == 1
    assert state["ended"] == "done" and checks.produced(state)
    assert "explain" in checks.shown_by(state)


def test_a_struggling_student_stops_early():
    state = checks.new_state(GRAPHS, "practice", P0, (1, 3), None, 15)
    asked = run(state, GRAPHS, lambda q: 0.0)
    assert len(asked) == 2 and state["ended"] == "struggling"


def test_a_daily_check_stays_on_mcqs():
    state = checks.new_state(GRAPHS, "daily", 0.5, (1, 3), None, 10)
    asked = run(state, GRAPHS, lambda q: 1.0)
    assert asked and all(q.kind == "mcq" for q in asked) and len(asked) <= checks.DAILY_MCQ


def test_a_module_check_ends_on_its_written_item_even_when_time_runs_out():
    state = checks.new_state(WRITTEN, "checkpoint", P0, (1, 3), None, 3)
    asked = run(state, WRITTEN, lambda q: 1.0 if q.kind == "written" else (0.0 if len([a for a in state["asked"]]) % 2 else 1.0))
    if pools(WRITTEN)["written"]:
        assert asked[-1].kind == "written" and checks.produced(state)


def test_no_model_skips_the_explain_rung_and_says_so():
    state = checks.new_state(WRITTEN, "recheck", 0.96, (1, 3), None, 5, llm=False)
    run(state, WRITTEN, lambda q: 1.0)
    assert "2" in state["skipped"] and "assistant" in state["skipped"]["2"]


def test_prove_it_asks_one_practical():
    state = checks.new_state(GRAPHS, "prove", 0.85, (1, 1), None, 40)
    asked = run(state, GRAPHS, lambda q: 1.0)
    assert [q.kind for q in asked] == ["practical"] and state["band"] == [1, 3]


def test_nothing_met_is_asked_again_and_the_same_seed_gives_the_same_items():
    met = {q.id for q in pools(GRAPHS)["mcq"][:3]}
    a = run(checks.new_state(GRAPHS, "practice", 0.5, (1, 3), None, 10), GRAPHS, lambda q: 1.0, met, seed="x")
    b = run(checks.new_state(GRAPHS, "practice", 0.5, (1, 3), None, 10), GRAPHS, lambda q: 1.0, met, seed="x")
    assert [q.id for q in a] == [q.id for q in b]
    assert not {q.id for q in a} & met
    assert len({q.id for q in a}) == len(a)


def test_the_next_mcq_is_the_one_closest_to_a_70_percent_chance():
    state = checks.new_state(GRAPHS, "practice", 0.5, (1, 3), None, 10)
    q = checks.pick_mcq(state, pools(GRAPHS)["mcq"], set(), {}, "s")
    assert q is not None
    gap = lambda x: abs(difficulty.p_right(0.5, difficulty.start_b(x), difficulty.guess(x)) - checks.TARGET)
    assert round(gap(q), 3) == min(round(gap(x), 3) for x in pools(GRAPHS)["mcq"] if (x.level or 1) >= 1)


# ---------------------------------------------------------------- difficulty and retries


def test_starting_difficulty_and_elo():
    q = pools(GRAPHS)["mcq"][0]
    assert difficulty.start_b(q) in {-1.25, -1.0, -0.75, -0.25, 0.0, 0.25, 0.75, 1.0, 1.25}
    rows = [{"user_id": u, "question_id": q.id, "topic_id": GRAPHS, "kind": "mcq", "correct": False, "score": 0} for u in range(40)]
    b, n = difficulty.elo(rows)[q.id]
    assert n == 40 and b > difficulty.start_b(q)  # everyone got it wrong: it is harder than its level said


def test_a_practical_counts_again_a_day_later_up_to_three_times():
    t = NOW
    assert answers.practical_retry([], t) is None
    assert answers.practical_retry([t], t + timedelta(hours=2)) == "retry_soon"
    assert answers.practical_retry([t], t + timedelta(days=1)) is None
    assert answers.practical_retry([t, t, t], t + timedelta(days=5)) == "retry_spent"


def test_a_pasted_written_answer_does_not_count():
    assert answers.judge("written", "x", None, "graded", False, False, signals={"paste_share": 0.9}) == "pasted"
    assert answers.judge("written", "x", None, "graded", False, False, signals={"cps": 40}) == "pasted"
    assert answers.judge("written", "x", None, "graded", False, False, signals={"paste_share": 0.1, "cps": 5}) is None


def test_marking_twice_counts_a_point_only_when_both_runs_give_it():
    guide = {"criteria": [{"rubric": "r", "checks": [{"id": "a", "earns": "A", "not_enough": "-"}, {"id": "b", "earns": "B", "not_enough": "-"}]}]}
    text = "the answer says alpha beta gamma and delta epsilon zeta"
    one = {"checks": [{"id": "a", "found": True, "quote": "alpha beta gamma"}, {"id": "b", "found": True, "quote": "delta epsilon zeta"}]}
    two = {"checks": [{"id": "a", "found": True, "quote": "alpha beta gamma"}, {"id": "b", "found": False, "quote": ""}]}
    out = llm.agree(guide, text, one, two)
    assert out["points"] == 1 and out["score"] == 0.5 and out["disagreed"] == ["b"]


# ---------------------------------------------------------------- the routes

_n = itertools.count(7)  # past test_plan_consent's first students


@pytest.fixture
def student(api_client: Any) -> Iterator[dict[str, Any]]:
    from datetime import timedelta as td

    from fastapi.testclient import TestClient

    from api import engine
    from api.config import get_settings
    from api.db import connect
    from api.main import app

    profiles = plain_students()
    p = profiles[next(_n) % len(profiles)]
    with connect() as db:
        uid = db.execute("SELECT id FROM users WHERE email = %s", (p["email"],)).fetchone()["id"]
        for table in ("plans", "learner_events", "attempts", "checks"):
            db.execute(f"DELETE FROM {table} WHERE user_id = %s", (uid,))
        engine.update_settings(db, uid, goal_variant_id="sde_entry_level", hard_date=engine.today_for(db, uid) + td(days=300), mode="full", weekday_minutes=[180, 180, 180, 180, 180, 300, 300], include_semester=False)
        engine.save_plan(db, uid, engine.build(db, uid), "First roadmap (test)")
        db.execute("UPDATE users SET onboarded_at = now() WHERE id = %s", (uid,))
    c = TestClient(app)
    assert c.post("/api/auth/login", json={"email": p["email"], "password": get_settings().seed_student_password}).status_code == 200
    yield {"id": uid, "client": c}


def test_a_check_runs_through_the_api_and_resumes(student: dict[str, Any]) -> None:
    c = student["client"]
    r = c.post("/api/me/checks", json={"topic_id": GRAPHS, "purpose": "practice"})
    assert r.status_code == 200, r.text
    check = r.json()
    assert check["item"]["kind"] == "mcq" and check["status"] == "open"
    again = c.post("/api/me/checks", json={"topic_id": GRAPHS, "purpose": "practice"}).json()
    assert again["check_id"] == check["check_id"] and again["item"]["id"] == check["item"]["id"]  # resumed
    for _ in range(12):
        q = bank.get(check["item"]["id"])
        r = c.post(f"/api/me/checks/{check['check_id']}/answer", json={"question_id": q.id, "option_id": q.answer, "response_ms": 30_000, "confidence": 2})
        assert r.status_code == 200, r.text
        check = r.json()
        if check["status"] == "done" or check["item"] is None or check["item"]["kind"] != "mcq":
            break
    if check["status"] != "done":
        check = c.post(f"/api/me/checks/{check['check_id']}/finish").json()
    assert check["status"] == "done" and check["result"]["shown_by"] == ["recognise"]
    assert check["asked"] and all(a["counted"] for a in check["asked"])
    from api.db import connect

    with connect() as db:
        rows = db.execute("SELECT confidence, check_id FROM attempts WHERE user_id = %s", (student["id"],)).fetchall()
    assert rows and all(r["confidence"] == 2 and r["check_id"] == check["check_id"] for r in rows)


def test_an_answer_to_another_question_is_refused(student: dict[str, Any]) -> None:
    c = student["client"]
    check = c.post("/api/me/checks", json={"topic_id": GRAPHS, "purpose": "daily"}).json()
    other = next(q for q in bank.topic_questions(GRAPHS, "mcq") if q.id != check["item"]["id"])
    r = c.post(f"/api/me/checks/{check['check_id']}/answer", json={"question_id": other.id, "option_id": other.answer})
    assert r.status_code == 409


def test_a_recheck_asks_one_written_item_marked_twice(student: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []

    def marked(statement: str, text: str, guide: dict | None = None) -> dict[str, Any]:
        calls.append(text)
        return {"score": 0.8, "points": 4, "out_of": 5, "criteria": [{"criterion": "c", "met": "yes", "comment": ""}], "feedback": "Good.", "disagreed": [], "marked": 2}

    monkeypatch.setattr(llm, "enabled", lambda: True)
    monkeypatch.setattr(llm, "grade_written_twice", marked)
    c = student["client"]
    check = c.post("/api/me/checks", json={"topic_id": WRITTEN, "purpose": "recheck"}).json()
    assert check["purpose"] == "recheck" and check["item"]["kind"] == "written" and check["rung"] == 2
    text = "I would explain the work by starting with the problem, then what I did and what changed because of it."
    r = c.post(f"/api/me/checks/{check['check_id']}/answer", json={"question_id": check["item"]["id"], "text": text, "signals": {"paste_share": 0, "cps": 4}})
    assert r.status_code == 200, r.text
    done = r.json()
    assert calls == [text] and done["status"] == "done" and done["result"]["shown_by"] == ["explain"]
    assert done["asked"][0]["counted"] and done["asked"][0]["criteria"]
    pasted = c.post("/api/me/checks", json={"topic_id": WRITTEN, "purpose": "recheck"}).json()
    r = c.post(f"/api/me/checks/{pasted['check_id']}/answer", json={"question_id": pasted["item"]["id"], "text": text, "signals": {"paste_share": 1}})
    assert not r.json()["asked"][0]["counted"] and "pasted" in r.json()["asked"][0]["why"]


def test_a_check_meant_to_start_by_explaining_falls_back_to_mcqs_without_a_model():
    state = checks.new_state(GRAPHS, "practice", 0.5, (1, 3), None, 10, explain_first=True, llm=False)
    asked = run(state, GRAPHS, lambda q: 1.0)
    assert asked and asked[0].kind == "mcq" and "2" in state["skipped"]


def test_a_module_check_found_by_its_module_completes_it_with_its_minutes(student: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    from api.db import connect
    from api.engine import kb

    monkeypatch.setattr(llm, "enabled", lambda: False)  # no model: the explain rung is skipped and says so
    module = kb().chain[GRAPHS][0].module_id
    c = student["client"]
    check = c.post("/api/me/checks", json={"task_id": module, "activity_minutes": 30}).json()
    assert check["topic_id"] == GRAPHS and check["purpose"] == "checkpoint"
    for _ in range(12):
        if check["status"] == "done":
            break
        q = bank.get(check["item"]["id"])
        check = c.post(f"/api/me/checks/{check['check_id']}/answer", json={"question_id": q.id, "option_id": q.answer, "response_ms": 30_000}).json()
    assert check["status"] == "done" and check["result"]["ticked"] and "2" in check["skipped"]
    with connect() as db:
        ev = db.execute("SELECT payload FROM learner_events WHERE user_id = %s AND type = 'finished' ORDER BY id DESC LIMIT 1", (student["id"],)).fetchone()
        seen = db.execute("SELECT data->'verified' ? %s AS ok FROM dashboard_state WHERE user_id = %s", (module, student["id"])).fetchone()
    assert ev["payload"]["module_id"] == module and ev["payload"]["spent_minutes"] >= 30 and seen["ok"]


def test_a_written_answer_passes_at_half_marks_and_a_task_at_70_percent():
    assert answers.passes("written", 0.5) and not answers.passes("written", 0.49)
    assert answers.passes("practical", 0.7) and not answers.passes("practical", 0.6)
    assert checks.passed({"kind": "written", "s": 0.5}) and not checks.passed({"kind": "practical", "s": 0.6})
    assert not checks.passed({"kind": "mcq", "s": 0.0}) and checks.passed({"kind": "mcq", "s": 1.0})
