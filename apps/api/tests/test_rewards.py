"""Streak rewards and skill trophies (api/rewards.py, api/routes/rewards.py; docs/achievements/README.md).

The rules run without a database; the routes run against the throwaway database (skipped without one, see
conftest.py)."""

from __future__ import annotations

import itertools
from collections.abc import Iterator
from datetime import date, timedelta
from typing import Any

import pytest

from api import rewards as r
from api.routes import dashboard
from tests.seeded import plain_students

TODAY = date(2026, 12, 4)  # a Friday


def days(last: date, n: int) -> set[str]:
    return {(last - timedelta(days=i)).isoformat() for i in range(n)}


def streak(monkeypatch, learned: set[str], data: dict[str, Any] | None = None) -> dict[str, Any]:
    monkeypatch.setattr(dashboard, "_learning_days", lambda db, uid, today: set(learned))
    return dashboard._streak(None, 1, TODAY, {"grace": {}, "repairs": {}, **(data or {})}, set())


def test_longest_run_finds_the_best_run_not_the_current_one():
    assert r.longest_run(set()) == 0
    assert r.longest_run(days(date(2026, 10, 1), 30) | days(TODAY, 3)) == 30


def test_exp_pays_every_learning_day_and_each_milestone_once(monkeypatch):
    learned = days(date(2026, 10, 1), 25) | days(TODAY, 2)  # a 25-day run that ended, and two days now
    w = r.wallet({}, learned, streak(monkeypatch, learned))
    assert w["best"] == 25 and w["current"] == 2
    assert [a["earned"] for a in w["awards"]] == [True, True, False, False, False]
    assert w["balance"] == 27 * 100 + 1000 + 1500
    # the next collectible counts from today's run
    assert w["next"] == {"id": "crystal-fox", "day": 45, "remaining": 43}


def test_a_cosmetic_is_bought_once_and_worn_at_once(monkeypatch):
    learned = days(TODAY, 30)
    s = streak(monkeypatch, learned)
    state = r.redeem({}, learned, s, "frame")
    assert state["redeemed"]["frame"] == 1 and state["equipped"]["frame"] is True
    data = {"rewards": state}
    assert r.wallet(data, learned, s)["balance"] == 30 * 100 + 1000 + 1500 - 2500
    with pytest.raises(r.Refused):
        r.redeem(data, learned, s, "frame")


def test_too_little_exp_is_refused(monkeypatch):
    learned = days(TODAY, 3)
    with pytest.raises(r.Refused, match="5,000 EXP"):
        r.redeem({}, learned, streak(monkeypatch, learned), "scout")


def test_only_unlocked_rewards_can_be_worn(monkeypatch):
    learned = days(TODAY, 21)
    s = streak(monkeypatch, learned)
    assert r.equip({}, learned, s, "scarf", True)["equipped"] == {"scarf": True}
    for item in ("victory", "frame", "scout"):
        with pytest.raises(r.Refused):
            r.equip({}, learned, s, item, True)
    # taking off is always allowed
    assert r.equip({"rewards": {"equipped": {"scarf": True}}}, learned, s, "scarf", False)["equipped"] == {}


def test_a_worn_reward_that_is_no_longer_owned_is_not_shown(monkeypatch):
    learned = days(TODAY, 5)  # stored as worn, but the run that earned the scarf is gone (an admin voided it)
    w = r.wallet({"rewards": {"equipped": {"scarf": True}}}, learned, streak(monkeypatch, learned))
    assert w["equipped"]["scarf"] is False


def test_a_shield_covers_the_missed_day_and_the_run_counts_it(monkeypatch):
    learned = days(TODAY, 1) | days(TODAY - timedelta(days=2), 12)  # 3 December missed
    s = streak(monkeypatch, learned)
    assert s["learning"] == 1
    data = {"rewards": r.redeem({}, learned, s, "shield")}
    w = r.wallet(data, learned, s)
    assert w["shields"] == {"available": 1, "used": [], "target": "2026-12-03"}
    with pytest.raises(r.Refused):
        r.use_shield(data, learned, s, "2026-11-20", TODAY.isoformat())
    data["shields"] = r.use_shield(data, learned, s, "2026-12-03", TODAY.isoformat())
    after = streak(monkeypatch, learned, data)
    assert after["learning"] == 14  # 12 + the shielded day + today
    assert next(d for d in after["days"] if d["key"] == "2026-12-03")["state"] == "shield"
    w = r.wallet(data, learned, after)
    assert w["shields"]["available"] == 0 and w["best"] == 14
    with pytest.raises(r.Refused, match="no Streak Shield"):
        r.use_shield(data, learned, after, "2026-12-03", TODAY.isoformat())


def mastery_view(**over: Any) -> dict[str, Any]:
    skill = lambda status, importance="MUST", mastered=2: {"status": status, "importance": importance, "topics_mastered": mastered}
    view = {
        "skills": [skill("mastered"), skill("mastered", "SHOULD"), skill("in_progress"), skill("in_progress", "COULD", 1), skill("unknown", "MUST", 0)],
        "counts": {"rechecks_due": 0},
        "confidence": {"certain": 25, "right": 18},
        "ready": {"passed": 4, "total": 7},
    }
    return {**view, **over}


def test_trophies_read_the_mastery_view():
    t = {x["id"]: x for x in r.trophies(mastery_view(), {})}
    assert [k for k, x in t.items() if x["earned"]] == ["first", "depth", "breadth", "recheck"]
    assert (t["must"]["current"], t["must"]["target"]) == (1, 3)
    assert (t["judge"]["current"], t["judge"]["target"], t["judge"]["unit"]) == (72, 80, "%")
    assert (t["ready"]["current"], t["ready"]["target"]) == (4, 7)


def test_a_trophy_keeps_the_day_it_was_won():
    t = {x["id"]: x for x in r.trophies(mastery_view(counts={"rechecks_due": 2}), {"recheck": "2026-11-02"})}
    assert t["recheck"]["earned"] is False and t["recheck"]["earned_on"] == "2026-11-02"


def test_without_a_goal_every_trophy_is_locked():
    assert not any(x["earned"] for x in r.trophies(None, {}))


# ---------------------------------------------------------------- the routes

_n = itertools.count()


@pytest.fixture
def student(api_client: Any, monkeypatch) -> Iterator[dict[str, Any]]:
    from fastapi.testclient import TestClient

    from api import engine
    from api.config import get_settings
    from api.db import connect
    from api.main import app

    p = plain_students()[next(_n) % len(plain_students())]
    with connect() as db:
        uid = db.execute("SELECT id FROM users WHERE email = %s", (p["email"],)).fetchone()["id"]
        db.execute("DELETE FROM dashboard_state WHERE user_id = %s", (uid,))
        today = engine.today_for(db, uid)
    # 30 learning days in a row up to today; the rest of the app reads the real tables
    monkeypatch.setattr(dashboard, "_learning_days", lambda db, u, t: days(today, 30) if u == uid else set())
    c = TestClient(app)
    assert c.post("/api/auth/login", json={"email": p["email"], "password": get_settings().seed_student_password}).status_code == 200
    yield {"id": uid, "client": c}
    with connect() as db:
        db.execute("DELETE FROM dashboard_state WHERE user_id = %s", (uid,))


def test_the_wallet_buys_and_wears_through_the_api(student: dict[str, Any]) -> None:
    c = student["client"]
    w = c.get("/api/me/rewards").json()
    assert w["best"] == 30 and w["balance"] == 3000 + 1000 + 1500
    w = c.post("/api/me/rewards/redeem", json={"item": "frame"}).json()
    assert w["balance"] == 3000 and w["equipped"]["frame"] is True
    again = c.post("/api/me/rewards/redeem", json={"item": "frame"})
    assert again.status_code == 409 and "already" in again.json()["detail"]
    assert c.post("/api/me/rewards/equip", json={"item": "victory", "on": True}).status_code == 409
    assert c.post("/api/me/rewards/equip", json={"item": "scarf", "on": True}).json()["equipped"]["scarf"] is True
    # the other keys of dashboard_state are left alone
    assert c.get("/api/me/rewards").json()["equipped"] == {"scarf": True, "victory": False, "frame": True, "scout": False}


def test_trophies_come_back_for_a_student_without_a_goal_too(student: dict[str, Any]) -> None:
    body = student["client"].get("/api/me/rewards/trophies").json()
    assert len(body["trophies"]) == len(r.TROPHIES)
