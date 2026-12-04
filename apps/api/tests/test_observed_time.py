"""Observed time (strategy B7, handoff F-026 and F-027) and answer timing (strategy B11).

Pure tests run on the seed files with a made-up student. The tests at the bottom need the throwaway database
(see conftest.py) and are skipped without it.
"""

from __future__ import annotations

import itertools
from collections.abc import Iterator
from datetime import date, datetime, timedelta
from typing import Any

import pytest
from psycopg.types.json import Jsonb

from api import answers, capacity, engine
from api.engine import kb
from api.roadmap.build import build_plan
from api.roadmap.state import build_state, clamp_minutes, shrunk_duration
from api.roadmap.verify import verify
from tests.seeded import plain_students

T0 = datetime(2025, 8, 4, 10, 0)
TODAY = date(2025, 8, 20)


def profile() -> dict:
    return {
        "student_id": "test", "programme": "btech_chemical", "semester": 5, "honours": False, "electives": {}, "grades": {},
        "hours": {"weekday_minutes": [180] * 5 + [300, 300]}, "breaks": [], "include_semester": True, "extra_tasks": [],
        "goal": {"variant_id": "sde_entry_level", "hard_date": "2026-03-31"},
    }


def _modules(level: int, n: int, most: int = 130) -> list:
    """n modules of one level whose 1.3x time stays under the 180-minute cap."""
    old = [m for m in kb().modules.values() if m.topic_id not in kb().topic_domain]  # the fixture's old catalogue
    out = [m for m in sorted(old, key=lambda m: m.module_id) if m.level == level and m.minutes <= most]
    assert len(out) >= n
    return out[:n]


def _finished(mods: list, ratio: float | None) -> list[dict]:
    return [
        {"type": "finished", "at": (T0 + timedelta(hours=i)).isoformat(), "module_id": m.module_id, **({"spent_minutes": round(m.minutes * ratio)} if ratio else {})}
        for i, m in enumerate(mods)
    ]


# ---------------------------------------------------------------- F-026 capacity


def test_capacity_handoff_example_is_under_capacity():
    out = capacity.observed_capacity([180, 240, 120], 300)  # H = 5 h, x = 3, 4, 2 h
    assert out["ewma_minutes"] == pytest.approx(165)  # 2.75 h
    assert out["capacity_minutes"] == pytest.approx(165)
    assert out["ratio"] == pytest.approx(0.55)
    assert out["band"] == "UNDER_CAPACITY"


def test_capacity_bands_and_low_confidence():
    assert capacity.observed_capacity([], 300)["band"] == "LOW_CONFIDENCE"
    one = capacity.observed_capacity([60], 300)
    assert one["band"] == "LOW_CONFIDENCE" and one["capacity_minutes"] == 300  # C = H until two weeks
    assert capacity.observed_capacity([200, 220], 300)["band"] == "AT_RISK"  # E 210, R 0.70
    full = capacity.observed_capacity([400, 500], 300)
    assert full["band"] == "SUSTAINABLE" and full["capacity_minutes"] == 300  # C = min(H, E)
    assert capacity.band(0.5999) == "UNDER_CAPACITY" and capacity.band(0.60) == "AT_RISK" and capacity.band(0.85) == "SUSTAINABLE"


def test_scaled_week_sums_to_capacity_in_five_minute_steps():
    week = capacity.scale_week([60, 60, 60, 60, 60, 0, 0], 165)
    assert sum(week) == 165 and all(m % 5 == 0 for m in week) and week[5:] == [0, 0]
    assert capacity.scale_week([60, 60, 60, 60, 60, 0, 0], 165) == week  # deterministic


# ---------------------------------------------------------------- F-027 durations and pace


def test_shrunk_duration_handoff_example():
    out = shrunk_duration(20, [(30, 0), (25, 0)])
    assert out["estimate"] == pytest.approx(22.5)
    assert out["n_eff"] == pytest.approx(2) and out["confidence"] == "LOW_CONFIDENCE"
    assert shrunk_duration(20, [(30, 0)] * 3)["confidence"] == "OK"
    # older observations weigh less: w = exp(-age / 30)
    assert shrunk_duration(20, [(30, 30)])["n_eff"] == pytest.approx(0.3679, abs=1e-3)


def test_active_minutes_are_capped():
    assert clamp_minutes(None) is None and clamp_minutes(0) is None
    assert clamp_minutes(0.2) == 1 and clamp_minutes(42.4) == 42 and clamp_minutes(500) == 180


def test_pace_stays_at_one_without_measured_time():
    assert build_state(kb(), profile(), _finished(_modules(2, 6), None)).pace == 1000


def test_pace_moves_once_spent_minutes_are_recorded():
    mods = _modules(2, 6)
    st = build_state(kb(), profile(), _finished(mods, 1.3))
    assert st.pace == 1300
    assert st.type_pace[2] > 1000  # level 2's own estimate, shrunk toward 1.0
    plan = build_plan(kb(), profile(), _finished(mods, 1.3), TODAY)
    base = build_plan(kb(), profile(), _finished(mods, None), TODAY)
    assert plan["summary"]["pace"] == 1.3
    level2 = [mid for mid in plan["modules"] if kb().modules[mid].level == 2 and plan["modules"][mid]["form"] == "full"]
    assert level2 and all(plan["modules"][m]["minutes"] >= base["modules"][m]["minutes"] for m in level2)
    assert any(plan["modules"][m]["minutes"] > base["modules"][m]["minutes"] for m in level2)
    assert verify(kb(), profile(), _finished(mods, 1.3), plan) == []


def test_four_timed_modules_are_not_enough_for_pace():
    assert build_state(kb(), profile(), _finished(_modules(2, 4), 1.3)).pace == 1000


def test_a_very_short_measured_time_is_not_speed():
    # time measured on Kibo only: a third of the plan or less means the work happened elsewhere
    st = build_state(kb(), profile(), _finished(_modules(2, 6), 0.2))
    assert st.ratios == [] and st.pace == 1000 and st.type_pace == {}


def test_timed_plans_are_deterministic():
    evs = _finished(_modules(2, 6), 1.3)
    a = build_plan(kb(), profile(), evs, TODAY)
    b = build_plan(kb(), profile(), list(reversed(evs)), TODAY)
    assert a["fingerprint"] == b["fingerprint"]
    assert build_state(kb(), profile(), evs).type_pace == build_state(kb(), profile(), list(reversed(evs))).type_pace


# ---------------------------------------------------------------- B11 rapid guesses


def test_rapid_threshold_uses_the_item_median_once_known():
    assert answers.rapid_threshold(None) == 2000
    assert answers.rapid_threshold(5000) == 2000  # 0.2 x 5 s is under the floor
    assert answers.rapid_threshold(30000) == 6000


def test_rushed_with_and_without_enough_timings():
    base = dict(kind="mcq", answer="a", status="graded", seen=False, shown_as_example=False)
    # without enough timings: the 2 s floor
    assert answers.judge(**base, response_ms=3000) is None
    assert answers.judge(**base, response_ms=1500) == "rushed"
    # with a 30 s median: under 6 s is a guess
    t = answers.rapid_threshold(30000)
    assert answers.judge(**base, response_ms=3000, min_ms=t) == "rushed"
    assert answers.judge(**base, response_ms=7000, min_ms=t) is None
    # MCQ only, "not sure" always counts, and an untimed answer keeps the old behaviour
    assert answers.judge(**{**base, "kind": "practical"}, response_ms=100, min_ms=t) is None
    assert answers.judge(**{**base, "answer": answers.NOT_SURE}, response_ms=100, min_ms=t) is None
    assert answers.judge(**base, response_ms=None, min_ms=t) is None


# ---------------------------------------------------------------- with the database

_students = itertools.count(5)


def _db() -> Any:
    from api.db import connect

    return connect()


@pytest.fixture
def student(api_client: Any) -> Iterator[dict[str, Any]]:
    from fastapi.testclient import TestClient

    from api.config import get_settings
    from api.main import app

    profiles = plain_students()
    p = profiles[next(_students) % len(profiles)]
    with _db() as db:
        uid = db.execute("SELECT id FROM users WHERE email = %s", (p["email"],)).fetchone()["id"]
        for table in ("plans", "learner_events", "proposals", "dashboard_state"):
            db.execute(f"DELETE FROM {table} WHERE user_id = %s", (uid,))
        hard = engine.today_for(db, uid) + timedelta(days=300)
        engine.update_settings(db, uid, goal_variant_id="sde_entry_level", hard_date=hard, mode="full", weekday_minutes=[60, 60, 60, 60, 60, 0, 0], include_semester=False)
        engine.save_plan(db, uid, engine.build(db, uid), "First roadmap (test)")
        db.execute("UPDATE users SET onboarded_at = now() WHERE id = %s", (uid,))
    c = TestClient(app)
    assert c.post("/api/auth/login", json={"email": p["email"], "password": get_settings().seed_student_password}).status_code == 200
    yield {"id": uid, "client": c}


def _spent(uid: int, monday: date, minutes: list[int]) -> None:
    with _db() as db:
        for i, m in enumerate(minutes):
            db.execute(
                "INSERT INTO learner_events (user_id, type, payload, at, source) VALUES (%s, 'finished', %s, %s, 'student')",
                (uid, Jsonb({"task_id": f"cap-{monday}-{i}", "spent_minutes": m}), datetime.combine(monday + timedelta(days=i), datetime.min.time()) + timedelta(hours=10)),
            )


def test_a_student_finding_less_time_is_asked_first_then_offered_a_smaller_week(student: dict[str, Any]) -> None:
    uid, c = student["id"], student["client"]
    with _db() as db:
        monday = engine.today_for(db, uid) - timedelta(days=engine.today_for(db, uid).weekday())
    # three complete weeks: 3 h, 4 h, 2 h of a declared 5 h; this week's time does not count yet
    _spent(uid, monday - timedelta(weeks=3), [90, 90])
    _spent(uid, monday - timedelta(weeks=2), [120, 120])
    _spent(uid, monday - timedelta(weeks=1), [60, 60])
    _spent(uid, monday, [170])
    cap = c.get("/api/me/profile/capacity").json()
    assert cap["band"] == "UNDER_CAPACITY" and cap["ask_first"] and cap["weeks"] == 3
    assert cap["capacity_minutes"] == pytest.approx(165) and cap["ratio"] == pytest.approx(0.55)
    assert c.get("/api/me/plan").json()["capacity"]["band"] == "UNDER_CAPACITY"
    # no answer to the constraints question, no proposal
    assert c.post("/api/me/profile/capacity/preview", json={}).status_code == 422
    r = c.post("/api/me/profile/capacity/preview", json={"constraint": "Lab reports take my evenings"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert sum(body["weekday_minutes"]) == 165 and body["proposal_id"]
    with _db() as db:  # the declared week is unchanged until the student accepts
        assert sum(engine.settings_row(db, uid)["weekday_minutes"]) == 300
        extra = db.execute("SELECT preview FROM proposals WHERE id = %s", (body["proposal_id"],)).fetchone()["preview"]["extra"]
    assert extra["constraint"] == "Lab reports take my evenings" and extra["capacity"]["band"] == "UNDER_CAPACITY"


def test_capacity_preview_is_refused_when_the_week_is_sustainable(student: dict[str, Any]) -> None:
    assert student["client"].get("/api/me/profile/capacity").json()["band"] == "LOW_CONFIDENCE"
    assert student["client"].post("/api/me/profile/capacity/preview", json={"constraint": "x"}).status_code == 409


def test_marking_done_records_clamped_active_minutes(student: dict[str, Any]) -> None:
    uid, c = student["id"], student["client"]
    with _db() as db:
        plan = engine.current_plan(db, uid)["plan"]
    from api.routes.plan import needs_check

    mid = next((m for m in kb().modules if not needs_check(m)), None)
    if mid is None:
        pytest.skip("every module has a check")
    assert c.post("/api/me/plan/done", json={"module_id": mid, "spent_minutes": 400}).status_code == 200
    with _db() as db:
        ev = db.execute("SELECT payload FROM learner_events WHERE user_id = %s AND type = 'finished' ORDER BY id DESC LIMIT 1", (uid,)).fetchone()["payload"]
    assert ev["module_id"] == mid and ev["spent_minutes"] == 180  # capped to 180 active minutes
    assert plan


def test_item_median_sets_the_rushed_threshold(student: dict[str, Any]) -> None:
    from api import bank

    q = next(q for q in sorted(bank.bank().questions.values(), key=lambda q: q.id) if q.kind == "mcq")
    with _db() as db:
        db.execute("DELETE FROM users WHERE email LIKE 'b11-timing-%%'")
        db.execute("DELETE FROM attempts WHERE user_id = %s AND question_id = %s", (student["id"], q.id))
        ids = [db.execute("INSERT INTO users (email, password_hash, role, name) VALUES (%s, 'x', 'student', 'T') RETURNING id", (f"b11-timing-{i}@test",)).fetchone()["id"] for i in range(30)]
        try:
            for i, u in enumerate(ids[:29]):
                db.execute("INSERT INTO attempts (user_id, question_id, kind, topic_id, context, answer, correct, score, response_ms, at) VALUES (%s, %s, 'mcq', %s, 'practice', 'a', true, 1, %s, now())", (u, q.id, q.topic_id, 30000))
            answers.forget_medians()
            assert q.id not in answers.item_medians(db)  # 29 timings: not enough, 2 s still holds
            assert answers.verdict(db, student["id"], q, "a", 3000, "2100-01-01T00:00:00") is None
            db.execute("INSERT INTO attempts (user_id, question_id, kind, topic_id, context, answer, correct, score, response_ms, at) VALUES (%s, %s, 'mcq', %s, 'practice', 'a', true, 1, %s, now())", (ids[29], q.id, q.topic_id, 30000))
            answers.forget_medians()
            assert answers.item_medians(db)[q.id] == pytest.approx(30000)
            assert answers.verdict(db, student["id"], q, "a", 3000, "2100-01-01T00:00:00") == "rushed"  # under 6 s
            assert answers.verdict(db, student["id"], q, "a", None, "2100-01-01T00:00:00") is None  # untimed: as before
        finally:
            db.execute("DELETE FROM users WHERE email LIKE 'b11-timing-%%'")
            answers.forget_medians()
