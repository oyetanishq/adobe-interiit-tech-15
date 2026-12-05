"""Semester courses and the roadmap through the api (docs/roadmap/semester-and-roadmap.md): a test-out check after a strongly
passed course, and a course's module on Today. Run against the throwaway database (skipped without one, conftest.py)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest

from api import bank
from api.roadmap.build import TESTOUT
from tests.seeded import plain_students


def _login(email: str) -> Any:
    from fastapi.testclient import TestClient

    from api.config import get_settings
    from api.main import app

    c = TestClient(app)
    assert c.post("/api/auth/login", json={"email": email, "password": get_settings().seed_student_password}).status_code == 200
    return c


def _fresh(db: Any, uid: int, include_semester: bool) -> None:
    from api import engine

    for table in ("plans", "learner_events", "attempts", "checks", "dashboard_state"):
        db.execute(f"DELETE FROM {table} WHERE user_id = %s", (uid,))
    engine.update_settings(
        db, uid, goal_variant_id="sde_entry_level", hard_date=engine.today_for(db, uid) + timedelta(days=300), mode="full",
        weekday_minutes=[180, 180, 180, 180, 180, 300, 300], include_semester=include_semester,
    )
    engine.save_plan(db, uid, engine.build(db, uid), "First roadmap (test)")
    db.execute("UPDATE users SET onboarded_at = now() WHERE id = %s", (uid,))


@pytest.fixture
def tested(api_client: Any) -> Iterator[dict[str, Any]]:
    """A seeded student with a test-out booked on a topic their goal needs."""
    from api import engine
    from api.db import connect
    from api.engine import kb
    from api.mastery import student_state

    goal = kb().variants["sde_entry_level"]
    with connect() as db:
        for p in plain_students():
            uid = db.execute("SELECT id FROM users WHERE email = %s", (p["email"],)).fetchone()["id"]
            st = student_state(db, uid)
            topic = next((t for t in sorted(st.testing) if goal.required(kb().topics[t]) is not None), None)
            if topic is not None:
                break
        else:
            pytest.skip("no seeded student with a strong grade on a goal topic")
        _fresh(db, uid, include_semester=False)
        plan = engine.current_plan(db, uid)["plan"]
    yield {"id": uid, "topic": topic, "level": st.testing[topic], "plan": plan, "client": _login(p["email"])}


def test_a_test_out_check_runs_through_the_api_and_keeps_the_modules_off(tested: dict[str, Any]) -> None:
    from api import engine
    from api.db import connect
    from api.engine import kb
    from api.mastery import student_state

    c, topic, level = tested["client"], tested["topic"], tested["level"]
    task = f"{TESTOUT}{topic}"
    first = tested["plan"]["days"][0]["entries"]
    assert task in {e.get("task_id") for e in first}  # booked first
    assert not {m for m in tested["plan"]["modules"] if kb().modules[m].topic_id == topic and kb().modules[m].level <= level}

    # only a booked test-out can be taken
    other = next(t for t in sorted(kb().checkable) if t not in student_state_testing(tested["id"]))
    assert c.post("/api/me/checks", json={"topic_id": other, "task_id": f"{TESTOUT}{other}"}).status_code == 409

    check = c.post("/api/me/checks", json={"topic_id": topic, "task_id": task}).json()
    assert check["purpose"] == "testout" and check["item"]["kind"] == "mcq"
    for _ in range(8):
        if check["status"] == "done":
            break
        q = bank.get(check["item"]["id"])
        check = c.post(f"/api/me/checks/{check['check_id']}/answer", json={"question_id": q.id, "option_id": q.answer, "response_ms": 30_000, "confidence": 2}).json()
    assert check["status"] == "done" and 3 <= len(check["asked"]) <= 6
    assert check["result"]["tested_out"] is True and check["result"]["level"] == level and check["result"]["ticked"]

    with connect() as db:
        ev = db.execute("SELECT payload FROM learner_events WHERE user_id = %s AND type = 'test_out'", (tested["id"],)).fetchall()
        assert [e["payload"] for e in ev] == [{"topic_id": topic, "task_id": task, "level": level, "passed": True}]
        st = student_state(db, tested["id"])
        assert topic not in st.testing and st.tested_out[topic] == level and st.level(topic) >= level
        plan = engine.build(db, tested["id"])
    assert task not in {e.get("task_id") for d in plan["days"] for e in d["entries"]}
    assert not {m for m in plan["modules"] if kb().modules[m].topic_id == topic and kb().modules[m].level <= level}


def student_state_testing(uid: int) -> set[str]:
    from api.db import connect
    from api.mastery import student_state

    with connect() as db:
        return set(student_state(db, uid).testing)


def test_a_courses_module_on_today_is_done_like_a_module(api_client: Any) -> None:
    """Today lists a course's module by its module id, opens it like a module and completes it with its check (or,
    with no questions on its topic, by ticking it, which writes `finished`); a revision block is still ticked."""
    from api import engine
    from api.db import connect
    from api.routes.plan import needs_check

    p = next(p for p in plain_students() if p["current_semester"] == 5)
    with connect() as db:
        uid = db.execute("SELECT id FROM users WHERE email = %s", (p["email"],)).fetchone()["id"]
        _fresh(db, uid, include_semester=True)
        plan = engine.current_plan(db, uid)["plan"]
    course = [(d["date"], e) for d in plan["days"] for e in d["entries"] if e["kind"] == "semester" and "module_id" in e]
    assert course, "the term's courses place their modules"
    c = _login(p["email"])
    acts = c.get("/api/me/dashboard").json()["activities"]
    mods = [a for a in acts if a["kind"] == "semester" and a["id"] in {e["module_id"] for _, e in course}]
    assert mods, acts
    a = mods[0]
    assert "block" not in a and a["route"].startswith("/journey") and " · " in a["title"] and a["check"] == needs_check(a["id"])
    r = c.post("/api/me/dashboard/outcome", json={"entry_id": a["id"], "outcome": "done"})
    if a["check"]:
        assert r.status_code == 409  # its short check completes it
    else:
        assert r.status_code == 200
        with connect() as db:
            done = db.execute("SELECT payload FROM learner_events WHERE user_id = %s AND type = 'finished'", (uid,)).fetchall()
        assert {"module_id": a["id"]} in [{k: v for k, v in e["payload"].items() if k == "module_id"} for e in done]
    blocks = [x for x in acts if x["kind"] == "semester" and x.get("block")]
    for b in blocks[:1]:
        assert c.post("/api/me/dashboard/outcome", json={"entry_id": b["id"], "outcome": "done"}).status_code == 200


@pytest.fixture
def chemical(api_client: Any) -> Iterator[dict[str, Any]]:
    """A semester-5 chemical student with an SDE goal and college courses in the roadmap."""
    from api import engine
    from api.db import connect

    p = next(p for p in plain_students() if p["current_semester"] == 5)
    with connect() as db:
        uid = db.execute("SELECT id FROM users WHERE email = %s", (p["email"],)).fetchone()["id"]
        assert engine.academic_profile(db, uid)["semester"] == 5
        _fresh(db, uid, include_semester=True)
        db.execute("UPDATE learner_settings SET course_halves = '{}' WHERE user_id = %s", (uid,))
    yield {"id": uid, "client": _login(p["email"])}
    with connect() as db:
        db.execute("UPDATE learner_settings SET course_halves = '{}' WHERE user_id = %s", (uid,))


def test_semester_planning_shows_what_an_elective_takes_off_the_roadmap(chemical: dict[str, Any]) -> None:
    view = chemical["client"].get("/api/me/acads/planning").json()
    view = view.get("view") or view
    options = {o["course_id"]: o["roadmap"] for slot in view["electives"]["this_term"] for o in slot["options"]}
    # the open elective in data structures teaches part of the SDE roadmap; the humanities one none of it
    assert options["OE-CS-201"]["modules"] > 0 and options["OE-CS-201"]["minutes"] > 0
    assert options["OE-HS-201"] == {"modules": 0, "minutes": 0}
    studied = [c for c in view["courses"] if c["study"]]
    assert studied and all(set(c["study"]) == {"before", "after"} and c["study"]["before"]["due"] < c["study"]["after"]["due"] for c in studied)


def test_a_courses_module_moves_to_the_other_half_on_a_card(chemical: dict[str, Any]) -> None:
    from api import engine
    from api.db import connect

    c = chemical["client"]
    view = c.get("/api/me/dashboard").json()
    assert view["summary"]["in_courses_hours"] > 0
    a = next(a for a in view["activities"] if a.get("course_id") and a.get("move_to") == "after")
    assert a["exams"] == "mid-sem" and a["due"] < "2025-09-03"

    card = c.post("/api/me/knows/propose", json={"tool": "move_course_module", "args": {"module_id": a["id"], "half": "after"}})
    assert card.status_code == 200, card.text
    assert c.post(f"/api/me/proposals/{card.json()['id']}", json={"accept": True}).status_code == 200
    with connect() as db:
        assert engine.settings_row(db, chemical["id"])["course_halves"] == {a["course_id"]: {a["id"]: "after"}}
        plan = engine.current_plan(db, chemical["id"])["plan"]
        assert engine.check(db, chemical["id"], plan) == []
    days = [d["date"] for d in plan["days"] for e in d["entries"] if e["kind"] == "semester" and e.get("module_id") == a["id"]]
    assert days and min(days) > "2025-09-09"  # after the mid-sem week
    with connect() as db:  # the move is kept: any later rebuild has it too
        again = engine.build(db, chemical["id"])
    assert min(d["date"] for d in again["days"] for e in d["entries"] if e["kind"] == "semester" and e.get("module_id") == a["id"]) > "2025-09-09"

    # already after it: refused; moving it back undoes the move
    assert c.post("/api/me/knows/propose", json={"tool": "move_course_module", "args": {"module_id": a["id"], "half": "after"}}).status_code == 409
    back = c.post("/api/me/knows/propose", json={"tool": "move_course_module", "args": {"module_id": a["id"], "half": "before"}})
    assert back.status_code == 200, back.text
    assert c.post(f"/api/me/proposals/{back.json()['id']}", json={"accept": True}).status_code == 200
    with connect() as db:
        assert engine.settings_row(db, chemical["id"])["course_halves"] == {}


def test_the_map_draws_a_goal_module_a_course_teaches_as_in_your_course(chemical: dict[str, Any]) -> None:
    from api import engine
    from api.db import connect

    m = chemical["client"].get("/api/me/plan/map").json()
    stops = [mod for sk in m["goal"]["variant"]["skills"] for tp in sk["topics"] for mod in tp["modules"]]
    course = [s for s in stops if s["kind"] == "course"]
    with connect() as db:
        booked = engine.current_plan(db, chemical["id"])["plan"]["booked"]
    assert {s["module_id"] for s in course} == set(booked)
    assert all(s["course"] == booked[s["module_id"]]["course"] and s["note"].startswith(f"Taught in {s['course']}") for s in course)


def test_the_map_draws_what_a_grade_vouches_for_as_known(chemical: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    """A topic the bank can't check is trusted at its grade's level (roadmap/state.py): never scheduled, so drawn as
    known, with the grade behind it."""
    from api.db import connect
    from api.engine import kb
    from api.mastery import student_state

    monkeypatch.setattr(kb(), "checkable", frozenset())
    with connect() as db:
        st = student_state(db, chemical["id"])
    assert st.trusted
    m = chemical["client"].get("/api/me/plan/map").json()
    stops = [mod for sk in m["goal"]["variant"]["skills"] for tp in sk["topics"] for mod in tp["modules"]]
    graded = [s for s in stops if s.get("grade")]
    assert graded and all(s["kind"] == "known" and s["status"] == "done" and s["note"].startswith(f"Not scheduled: {s['grade']}") for s in graded)
    assert all(kb().modules[s["module_id"]].level <= st.trusted[kb().modules[s["module_id"]].topic_id] for s in graded)
