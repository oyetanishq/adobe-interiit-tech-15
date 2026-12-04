"""Strategy B19: coming back after a break (api/comeback.py; handoff F-057, F-058). The formulas are pure; the
last part runs against the throwaway database (skipped without one; see conftest.py)."""

from __future__ import annotations

import math

import pytest

from api import comeback as cb
from tests.seeded import plain_students

# ---------------------------------------------------------------- F-057, the reason


def test_reason_posterior_is_dirichlet_one() -> None:
    mu = cb.reason_posterior({})
    assert all(math.isclose(v, 0.25) for v in mu.values())
    mu = cb.reason_posterior({"busy": 3, "content": 1})
    assert math.isclose(mu["busy"], 4 / 8) and math.isclose(mu["content"], 2 / 8) and math.isclose(mu["navigation"], 1 / 8)
    assert math.isclose(sum(mu.values()), 1.0)


def test_likely_reason_needs_three_answers_and_060() -> None:
    assert cb.likely_reason([]) is None
    assert cb.likely_reason(["busy", "busy"]) is None  # fewer than 3 direct answers
    assert cb.likely_reason(["busy", "busy", "busy"]) is None  # mu = 4/7 = 0.571 < 0.60
    assert cb.likely_reason(["busy"] * 4) == "busy"  # mu = 5/8 = 0.625
    assert cb.likely_reason(["busy", "busy", "busy", "content"]) is None  # 4/8 = 0.5
    assert cb.likely_reason(["busy"] * 6 + ["other"]) == "busy"  # 7/11 = 0.636


def test_skipped_answers_are_not_reasons() -> None:
    assert cb.likely_reason([None, None, None, "busy"]) is None  # type: ignore[list-item]


# ---------------------------------------------------------------- F-058, the first task's size


def test_falls_back_to_three_minutes_without_history() -> None:
    out = cb.choose_size({}, available=120, weight=1.0)
    assert out == {**out, "minutes": 3, "fallback": True}
    assert all(not r["eligible"] for r in out["sizes"])


def test_needs_four_tries_and_065() -> None:
    # 3 of 3 finished: mu = 0.8 but n < 4
    assert cb.choose_size({10: (3, 3)}, 120, 1.0)["fallback"]
    # 2 of 4: mu = 0.5 < 0.65
    assert cb.choose_size({10: (2, 4)}, 120, 1.0)["fallback"]
    out = cb.choose_size({10: (4, 4)}, 120, 1.0)
    assert (out["minutes"], out["fallback"]) == (10, False)


def test_chooses_by_utility_not_by_size() -> None:
    # both reliable: 20 has more value at a small extra cost
    out = cb.choose_size({10: (8, 8), 20: (8, 8)}, 120, 1.0)
    assert out["minutes"] == 20
    # 20 only just passes (mu 0.667): U20 = 0.667*0.667-0.04 = 0.404 < U10 = 0.9*0.5-0.02 = 0.43
    out = cb.choose_size({10: (8, 8), 20: (3, 4)}, 120, 1.0)
    sizes = {r["minutes"]: r for r in out["sizes"]}
    assert sizes[20]["eligible"] and out["minutes"] == 10
    assert sizes[10]["utility"] > sizes[20]["utility"]


def test_respects_available_minutes() -> None:
    assert cb.choose_size({10: (8, 8), 20: (8, 8)}, 15, 1.0)["minutes"] == 10
    assert cb.choose_size({10: (8, 8)}, 0, 1.0)["fallback"]


def test_must_work_is_worth_more() -> None:
    assert cb.size_value(10, cb.CLASS_VALUE["MUST"]) > cb.size_value(10, cb.CLASS_VALUE["COULD"])
    assert math.isclose(cb.size_value(10, 1.0), 0.5)


def test_bucket() -> None:
    assert [cb.bucket(m) for m in (2, 3, 4, 10, 15, 20, 21, 60)] == [3, 3, 5, 10, 20, 20, None, None]


# ---------------------------------------------------------------- days passing (needs the throwaway database)


def _db():
    from api.db import connect

    return connect()


@pytest.fixture
def returning(api_client):
    from datetime import timedelta

    from api import engine

    profiles = plain_students()
    p = profiles[5 % len(profiles)]
    with _db() as db:
        uid = db.execute("SELECT id FROM users WHERE email = %s", (p["email"],)).fetchone()["id"]
        for table in ("plans", "learner_events", "proposals", "dashboard_state", "buddy_notifications", "check_ins", "weekly_checks", "assessment_sets"):
            db.execute(f"DELETE FROM {table} WHERE user_id = %s", (uid,))  # noqa: S608 - fixed table names
        engine.update_settings(db, uid, goal_variant_id="sde_entry_level", hard_date=engine.today_for(db, uid) + timedelta(days=300), mode="full", weekday_minutes=[180] * 7, include_semester=False, routine={})
        engine.save_plan(db, uid, engine.build(db, uid), "First roadmap (test)")
        db.execute("UPDATE users SET onboarded_at = now() WHERE id = %s", (uid,))
    yield {"id": uid, "email": p["email"]}


_ahead = {"days": 0}


@pytest.fixture(autouse=True)
def _clock(monkeypatch):
    """Days pass in these tests by moving the app's date (the one clock) forward."""
    from datetime import timedelta

    from api import engine

    real = engine.base_today
    _ahead["days"] = 0
    monkeypatch.setattr(engine, "base_today", lambda: real() + timedelta(days=_ahead["days"]))


def _advance(uid: int, days: int) -> None:
    _ahead["days"] += days


def test_absence_after_days_away(returning) -> None:
    from api import engine, proactive

    uid = returning["id"]
    with _db() as db:
        assert cb.absence(db, uid) is None  # no activity yet: new, not returning
        module = next(e["module_id"] for d in engine.current_plan(db, uid)["plan"]["days"] for e in d["entries"] if e.get("module_id"))
        engine.add_event(db, uid, "finished", {"module_id": module}, "student")
    _advance(uid, 3)
    with _db() as db:
        assert cb.absence(db, uid) is None  # 3 days is not a break
    _advance(uid, 1)
    with _db() as db:
        away = cb.absence(db, uid)
        assert away and away["days"] == 4
        card = cb.view(db, uid)
        assert card and card["start"]["minutes"] == cb.FALLBACK_MINUTES and card["start"]["fallback"]
        assert card["start"]["title"] and not card["answered"]
        # the bell welcomes them back instead of counting what was missed
        found = proactive.candidates(db, uid, engine.today_for(db, uid), 12 * 60)
        families = [c.family for c in found]
        assert "comeback" in families and "goal" not in families and "missed" not in families
        welcome = next(c for c in found if c.family == "comeback")
        assert "missed" not in welcome.fallback.lower()

        # a reason is stored only when given; skip stores none; closing hides the card
        assert cb.answer(db, uid, "busy")
        assert cb.view(db, uid)["reason"] == "busy"
        assert cb.answer(db, uid, None)  # changed their mind: skip
        st = cb._state(db, uid)
        assert st["reasons"] == [] and len(st["starts"]) == 1
        assert cb.answer(db, uid, None, close=True)
        assert cb.view(db, uid) is None

        # doing anything ends the return
        engine.add_event(db, uid, "finished", {"module_id": module}, "student")
        assert cb.absence(db, uid) is None
        assert not cb.answer(db, uid, "busy")


def test_comeback_routes(returning) -> None:
    from fastapi.testclient import TestClient

    from api import engine
    from api.config import get_settings
    from api.main import app

    uid = returning["id"]
    with _db() as db:
        module = next(e["module_id"] for d in engine.current_plan(db, uid)["plan"]["days"] for e in d["entries"] if e.get("module_id"))
        engine.add_event(db, uid, "finished", {"module_id": module}, "student")
    c = TestClient(app)
    assert c.post("/api/auth/login", json={"email": returning["email"], "password": get_settings().seed_student_password}).status_code == 200
    assert c.get("/api/me/dashboard/comeback").json() == {"comeback": None}
    assert c.post("/api/me/dashboard/comeback", json={"reason": "busy"}).status_code == 409
    _advance(uid, 6)
    card = c.get("/api/me/dashboard/comeback").json()["comeback"]
    assert card["days"] == 6 and [r["id"] for r in card["reasons"]] == list(cb.REASONS)
    out = c.post("/api/me/dashboard/comeback", json={"reason": "content"}).json()["comeback"]
    assert out["answered"] and out["reason"] == "content" and "worked example" in out["tip"]
    assert c.post("/api/me/dashboard/comeback", json={"reason": "bored"}).status_code == 422
