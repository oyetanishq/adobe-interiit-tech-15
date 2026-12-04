"""Strategies B9, B12 and B13 against the throwaway database (skipped without one; see conftest.py)."""

from __future__ import annotations

import itertools
from collections.abc import Iterator
from datetime import datetime, timedelta
from typing import Any

import pytest
from psycopg.types.json import Jsonb

from api import answers, bank, engine, proactive, stuck
from api.config import get_settings
from tests.seeded import plain_students

_n = itertools.count(3)  # a different seeded student from test_plan_consent's first ones


def _db() -> Any:
    from api.db import connect

    return connect()


def _login(email: str) -> Any:
    from fastapi.testclient import TestClient

    from api.main import app

    c = TestClient(app)
    r = c.post("/api/auth/login", json={"email": email, "password": get_settings().seed_student_password})
    assert r.status_code == 200, r.text
    return c


@pytest.fixture
def student(api_client: Any) -> Iterator[dict[str, Any]]:
    profiles = plain_students()
    p = profiles[next(_n) % len(profiles)]
    with _db() as db:
        uid = db.execute("SELECT id FROM users WHERE email = %s", (p["email"],)).fetchone()["id"]
        for table in ("plans", "learner_events", "proposals", "dashboard_state", "buddy_notifications", "calendar_items", "check_ins", "attempts"):
            db.execute(f"DELETE FROM {table} WHERE user_id = %s", (uid,))  # noqa: S608 - fixed table names
        hard = engine.today_for(db, uid) + timedelta(days=300)
        engine.update_settings(db, uid, goal_variant_id="sde_entry_level", hard_date=hard, mode="full", weekday_minutes=[180, 180, 180, 180, 180, 300, 300], include_semester=False, routine={})
        engine.save_plan(db, uid, engine.build(db, uid), "First roadmap (test)")
        db.execute("UPDATE users SET onboarded_at = now() WHERE id = %s", (uid,))
    yield {"id": uid, "client": _login(p["email"])}


def _notify(uid: int, c: proactive.Candidate) -> int:
    with _db() as db:
        return db.execute(
            "INSERT INTO buddy_notifications (user_id, family, kind, trigger_key, body, chips, href) VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id",
            (uid, c.family, c.kind, c.key, c.fallback, Jsonb(c.chips), c.href),
        ).fetchone()["id"]


def test_dashboard_scores_the_next_step_and_logs_the_candidates(student: dict[str, Any]) -> None:
    view = student["client"].get("/api/me/dashboard").json()
    rec = view["recommendation"]
    assert rec is not None
    assert rec["band"] in ("HIGH", "MEDIUM", "LOW") and 0 <= rec["utility"] <= 1
    assert len(rec["factors"]) == 2 and rec["why"]
    assert "_log" not in rec
    if rec["band"] == "LOW":
        assert rec["diagnostic"]["route"]
    student["client"].get("/api/me/dashboard")  # the same set again is not logged twice
    with _db() as db:
        log = db.execute("SELECT data->'next_action_log' AS l FROM dashboard_state WHERE user_id = %s", (student["id"],)).fetchone()["l"]
    assert len(log) == 1
    assert log[0]["candidates"] and {"m", "g", "d", "c", "u"} <= set(log[0]["candidates"][0])


def test_lighter_day_chip_makes_a_preview_and_applies_only_when_accepted(student: dict[str, Any]) -> None:
    uid, c = student["id"], student["client"]
    with _db() as db:
        today = engine.today_for(db, uid)
        db.execute("INSERT INTO check_ins (user_id, day, mood, note, reasons, done, total, at) VALUES (%s, %s, 0, '', '{}', 0, 0, now())", (uid, today))
        (mood,) = proactive.mood_trigger(db, uid, today)
        # early roadmaps are all must-have work: add an optional practice test right after today's first module
        first = next(e for d in engine.current_plan(db, uid)["plan"]["days"] if d["date"] == today.isoformat() for e in d["entries"] if e.get("module_id"))
        topic = next(t for t in sorted(bank.bank().by_topic) if len(bank.topic_questions(t, "mcq")) >= 3)
        task = {"id": f"test-{topic}-1", "topic_id": topic, "title": "Test: optional", "minutes": 15, "count": 5, "after_module": first["module_id"]}
        engine.update_settings(db, uid, extra_tasks=[task])
        engine.save_plan(db, uid, engine.build(db, uid), "With an optional test (test)")
        before = engine.current_plan(db, uid)
    nid = _notify(uid, mood)
    r = c.post(f"/api/me/notifications/{nid}/answer", json={"chip": "lighter"})
    if r.status_code == 409:
        pytest.skip(f"nothing optional today for this student: {r.json()['detail']}")
    assert r.status_code == 200, r.text
    proposal = r.json()["proposal"]
    assert proposal["tool"] == "lighter_day" and proposal["label"].startswith("A lighter day")
    with _db() as db:
        assert engine.current_plan(db, uid)["version"] == before["version"], "nothing changes before acceptance"
    if proposal["status"] != "pending":
        pytest.skip(f"the verifier refused it for this student: {proposal['note']}")
    r = c.post(f"/api/me/proposals/{proposal['id']}", json={"accept": True})
    assert r.status_code == 200, r.text
    with _db() as db:
        plan = engine.current_plan(db, uid)["plan"]
    day = next((d for d in plan["days"] if d["date"] == today.isoformat()), {"entries": []})
    assert all(e["kind"] == "semester" or e.get("class") == "MUST" for e in day["entries"])


def test_timezone_is_kept_with_the_routine(student: dict[str, Any]) -> None:
    uid, c = student["id"], student["client"]
    assert c.get("/api/me/notifications", params={"tz": "Asia/Kolkata"}).status_code == 200
    c.get("/api/me/notifications", params={"tz": "Mars/Olympus"})  # not a real zone: ignored
    r = c.put("/api/me/calendar/routine", json={"bedtime": 22 * 60, "wake": 6 * 60})
    assert r.status_code == 200
    with _db() as db:
        routine = engine.settings_row(db, uid)["routine"]
    assert routine == {"bedtime": 22 * 60, "wake": 6 * 60, "tz": "Asia/Kolkata"}


def test_calendar_chip_adds_the_day_once(student: dict[str, Any]) -> None:
    uid, c = student["id"], student["client"]
    with _db() as db:
        day = engine.today_for(db, uid) + timedelta(days=14)
    cand = proactive.Candidate("window", "nudge", "window:term:test:14", "", "Registration opens soon.", [proactive._calendar_chip("Elective registration opens", day)], "/semester")
    nid = _notify(uid, cand)
    assert c.post(f"/api/me/notifications/{nid}/answer", json={"chip": "calendar"}).status_code == 200
    with _db() as db:
        rows = db.execute("SELECT title, all_day FROM calendar_items WHERE user_id = %s AND day = %s", (uid, day)).fetchall()
    assert [(r["title"], r["all_day"]) for r in rows] == [("Elective registration opens", True)]


def test_friction_pattern_reaches_the_bell_unless_home_asked_today(student: dict[str, Any]) -> None:
    uid, c = student["id"], student["client"]
    with _db() as db:
        today = engine.today_for(db, uid)
        for n in (2, 5):
            db.execute(
                "INSERT INTO check_ins (user_id, day, mood, note, reasons, done, total, at) VALUES (%s, %s, 2, '', %s, 0, 1, %s)",
                (uid, today - timedelta(days=n), Jsonb({f"entry-{n}": "difficulty"}), datetime.combine(today - timedelta(days=n), datetime.min.time())),
            )
        (cand,) = proactive.pattern_trigger(db, uid, today)
    assert cand.family == "pattern" and cand.chips[0]["action"]["fit"]["cause"] == "difficulty"
    assert c.get("/api/me/dashboard").json()["pattern"]["kind"] == "difficulty"
    with _db() as db:
        assert proactive.pattern_trigger(db, uid, today) == [], "Home asked today: no second ask in the bell"


def test_two_methods_without_gain_escalate_to_a_different_resource(student: dict[str, Any]) -> None:
    uid = student["id"]
    topic = next(t for t in sorted(bank.bank().by_topic) if len(bank.topic_questions(t, "mcq")) >= 12)
    qs = bank.topic_questions(topic, "mcq")[:12]
    with _db() as db:
        today = engine.today_for(db, uid)
        start = datetime.combine(today - timedelta(days=10), datetime.min.time()).replace(hour=9)
        for i, q in enumerate(qs):  # 4 wrong, a worked example, 4 wrong, another, 4 wrong
            at = start + timedelta(days=(i // 4) * 3, minutes=i)
            db.execute(
                "INSERT INTO attempts (user_id, question_id, kind, topic_id, context, answer, correct, status, response_ms, at) VALUES (%s, %s, 'mcq', %s, 'practice', 'x', false, 'graded', 9000, %s)",
                (uid, q.id, topic, at),
            )
        answers.note_method(db, uid, topic, (start + timedelta(days=1)).isoformat())
        answers.note_method(db, uid, topic, (start + timedelta(days=4)).isoformat())
        esc = stuck.escalations(db, uid, today)
        assert topic in esc and esc[topic]["kind"] == "resource" and esc[topic]["step"] == 0
        assert "0 of 4 right before, 0 of 4 after" in esc[topic]["evidence"]
        cands = proactive.candidates(db, uid, today, 12 * 60)
    keys = [c.key for c in cands]
    assert f"escalate:{topic}:0" in keys
    assert not any(k.startswith(f"stuck:{topic}:") for k in keys), "no more of the same once it escalated"
    assert all(not (ch.get("action") or {}).get("chat") for c in cands if c.family == "escalate" for ch in c.chips)
    view = student["client"].get("/api/me/dashboard").json()
    assert any(e["topic_id"] == topic for e in view["escalations"])


def test_the_daily_cap_counts_the_students_day_not_the_servers(student: dict[str, Any]) -> None:
    """B20: the cap counted from midnight on the database's clock (UTC), so in India it reset at 5:30 in the morning."""
    uid = student["id"]
    s = {"buddy_voice": "quiet", "routine": {"tz": "Asia/Kolkata"}}  # quiet: one message a day
    cand = proactive.Candidate("goal", "nudge", "goal:b20", "", "A test line.")
    with _db() as db:
        midnight = "(date_trunc('day', now() AT TIME ZONE 'Asia/Kolkata') AT TIME ZONE 'Asia/Kolkata')"
        db.execute(  # 23:59 yesterday in India: yesterday's message
            f"INSERT INTO buddy_notifications (user_id, family, kind, trigger_key, body, created_at) VALUES (%s, 'goal', 'nudge', 'goal:b20-y', 'x', {midnight} - interval '1 minute')",  # noqa: S608
            (uid,),
        )
        assert proactive.allowed(db, uid, s, cand, ignore_gap=True)
        db.execute(  # 00:01 today in India (18:31 yesterday in UTC): today's message
            f"INSERT INTO buddy_notifications (user_id, family, kind, trigger_key, body, created_at) VALUES (%s, 'goal', 'nudge', 'goal:b20-t', 'x', {midnight} + interval '1 minute')",  # noqa: S608
            (uid,),
        )
        assert not proactive.allowed(db, uid, s, cand, ignore_gap=True)


def test_a_calendar_reminder_comes_in_sleep_hours(student: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    """B20: the student's own 06:00 item was never reminded about, because 05:30 is in the default sleep hours."""
    uid = student["id"]
    monkeypatch.setattr(proactive, "local_minutes", lambda routine, now=None: 5 * 60 + 40)
    with _db() as db:
        today = engine.today_for(db, uid)
        db.execute(
            "INSERT INTO calendar_items (user_id, kind, title, day, all_day, start_min, minutes, notes) VALUES (%s, 'task', 'Early run', %s, false, %s, 30, '')",
            (uid, today, 6 * 60),
        )
        made = proactive.run_for(db, uid, ignore_gap=True)
        rows = db.execute("SELECT family FROM buddy_notifications WHERE id = ANY(%s)", (made,)).fetchall()
    assert [r["family"] for r in rows] == ["calendar"]  # the reminder, and nothing else while asleep
