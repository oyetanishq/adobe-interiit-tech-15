"""Consent scopes, retention and the data export (strategy B17, handoff F-082), and the buddy's academic tools
qualifying what they can't assert (B16, F-083).

The first tests are pure; the rest need the throwaway database (see conftest.py) and are skipped without it.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import pytest

from api import consent, engine, tools
from tests.test_plan_consent import _db, student  # noqa: F401 - the fixture
from tests.seeded import plain_students

TODAY = date(2026, 12, 1)


# ---------------------------------------------------------------- pure


def test_defaults_are_documented_and_on() -> None:
    assert consent.DEFAULTS == {"memory": True, "proactive": True, "mood": True}
    assert consent.MOOD_DEFAULT_DAYS == 30
    assert set(consent.EXPLAIN) == set(consent.SCOPES)


def test_mood_retention_window() -> None:
    assert consent.mood_retention_days(None) == 30  # default: 30 days only
    assert consent.mood_retention_days(True) is None  # granted explicitly: kept
    assert consent.mood_retention_days(False) == 0  # turned off: none kept
    cut = consent.mood_cutoff(TODAY, None)
    assert cut == TODAY - timedelta(days=29)  # today and the 29 days before it are kept
    assert consent.mood_cutoff(TODAY, True) is None
    assert consent.mood_cutoff(TODAY, False) > TODAY  # every day, today included


# ---------------------------------------------------------------- database


def _reset(uid: int) -> None:
    with _db() as db:
        db.execute("DELETE FROM user_consents WHERE user_id = %s", (uid,))
        db.execute("DELETE FROM check_ins WHERE user_id = %s", (uid,))


def _other_student(uid: int) -> int:
    with _db() as db:
        emails = [p["email"] for p in plain_students()]
        return db.execute("SELECT id FROM users WHERE email = ANY(%s) AND id <> %s ORDER BY id LIMIT 1", (emails, uid)).fetchone()["id"]


def test_privacy_group_and_explicit_toggle(student: dict[str, Any]) -> None:
    _reset(student["id"])
    c = student["client"]
    privacy = {p["scope"]: p for p in c.get("/api/me/knows").json()["privacy"]}
    assert all(p["granted"] and not p["explicit"] for p in privacy.values())
    assert privacy["mood"]["retention_days"] == 30
    r = c.put("/api/me/knows/consents/proactive", json={"granted": False})
    assert r.status_code == 200, r.text
    with _db() as db:
        assert consent.allowed(db, student["id"], "proactive") is False
        assert consent.allowed(db, student["id"], "memory") is True
    assert c.put("/api/me/knows/consents/location", json={"granted": True}).status_code == 422
    _reset(student["id"])


def test_memory_off_stops_consolidation(student: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    from api.chat import store_for
    from api.memory import consolidate as cons

    uid = student["id"]
    _reset(uid)
    assert student["client"].put("/api/me/knows/consents/memory", json={"granted": False}).status_code == 200

    def no_llm(*_: Any, **__: Any) -> str:
        raise AssertionError("the model must not be asked when memory is off")

    monkeypatch.setattr(cons, "chat_once", no_llm)
    with _db() as db:
        before = db.execute("SELECT (SELECT count(*) FROM memory.transcripts WHERE user_id = %s) + (SELECT count(*) FROM memory.events WHERE user_id = %s) AS n", (uid, uid)).fetchone()["n"]
        out = cons.consolidate("User: remember I have lab on Wednesdays\nAssistant: Noted.", "chat-test", store=store_for(db, uid))
        after = db.execute("SELECT (SELECT count(*) FROM memory.transcripts WHERE user_id = %s) + (SELECT count(*) FROM memory.events WHERE user_id = %s) AS n", (uid, uid)).fetchone()["n"]
    assert "off" in out and after == before
    _reset(uid)


def _checkin(db: Any, uid: int, day: date, mood: int, note: str) -> None:
    db.execute(
        "INSERT INTO check_ins (user_id, day, mood, note, reasons, done, total, at) VALUES (%s, %s, %s, %s, '{}', 0, 0, now()) ON CONFLICT DO NOTHING",
        (uid, day, mood, note),
    )


def test_mood_retention_blanks_old_moods_unless_granted(student: dict[str, Any]) -> None:
    uid = student["id"]
    _reset(uid)
    with _db() as db:
        today = engine.today_for(db, uid)
        _checkin(db, uid, today - timedelta(days=40), 1, "old note")
        _checkin(db, uid, today - timedelta(days=5), 3, "recent note")
        assert consent.apply_mood_retention(db, uid, today) == 1
        rows = {r["day"]: r for r in db.execute("SELECT * FROM check_ins WHERE user_id = %s", (uid,)).fetchall()}
        assert rows[today - timedelta(days=40)]["mood"] is None and rows[today - timedelta(days=40)]["note"] == ""
        assert rows[today - timedelta(days=5)]["mood"] == 3
        # granted explicitly: kept past the window
        consent.set_scope(db, uid, "mood", True)
        _checkin(db, uid, today - timedelta(days=50), 2, "kept")
        assert consent.apply_mood_retention(db, uid, today) == 0
    # turned off: everything kept is blanked at once, and a new check-in keeps no mood
    c = student["client"]
    assert c.put("/api/me/knows/consents/mood", json={"granted": False}).json()["blanked"] == 2
    r = c.post("/api/me/dashboard/checkin", json={"mood": 4, "note": "great day"})
    assert r.status_code == 200, r.text
    with _db() as db:
        row = db.execute("SELECT mood, note FROM check_ins WHERE user_id = %s AND day = %s", (uid, today)).fetchone()
        assert row["mood"] is None and row["note"] == ""
    _reset(uid)


def test_export_is_the_students_own_data_only(student: dict[str, Any]) -> None:
    uid = student["id"]
    other = _other_student(uid)
    _reset(uid)
    _reset(other)
    with _db() as db:
        today = engine.today_for(db, uid)
        _checkin(db, uid, today - timedelta(days=1), 2, "mine-xyz")
        _checkin(db, other, today - timedelta(days=1), 2, "theirs-xyz")
        db.execute("INSERT INTO calendar_items (user_id, kind, title, day, all_day) VALUES (%s, 'task', 'their secret task', %s, true)", (other, today))
    r = student["client"].get("/api/me/knows/export")
    assert r.status_code == 200, r.text
    assert "attachment" in r.headers["content-disposition"]
    data = r.json()
    assert data["account"]["id"] == uid and data["account"]["email"] == student["email"]
    assert "password_hash" not in r.text
    for key in ("settings", "record", "events", "attempts_summary", "proposals", "memory", "check_ins", "notifications", "consents"):
        assert key in data, key
    assert "mine-xyz" in r.text and "theirs-xyz" not in r.text and "their secret task" not in r.text
    for key in ("check_ins", "notifications", "proposals", "calendar_items"):
        assert all(row["user_id"] == uid for row in data[key]), key
    assert data["settings"]["user_id"] == uid
    _reset(uid)
    _reset(other)


def test_export_needs_a_login(api_client: Any) -> None:
    from fastapi.testclient import TestClient

    from api.main import app

    assert TestClient(app).get("/api/me/knows/export").status_code == 401


def test_academic_tools_cannot_assert_assumed_rules(student: dict[str, Any]) -> None:
    uid = student["id"]
    with _db() as db:
        terms = tools.get_term_courses(db, uid)
        assert terms["can_assert"] is False and terms["official_status"] in ("ASSUMED", "PLACEHOLDER", "STALE")
        assert terms["sources"]["credit_limit"]["official_status"] == "ASSUMED" and terms["sources"]["credit_limit"]["can_assert"] is False
        course = tools.get_course(db, uid, "CH5-OE1")
        assert course["can_assert"] is False
        rec = tools.get_record(db, uid)
        assert rec["official_status"] == "VERIFIED"  # the institute record
        assert rec["can_assert"] == (rec["sources"]["record"]["validity"] == "VALID")  # dated by its last update
        assert rec["sources"]["grade_scale"]["can_assert"] is False and "not verified" in rec["gpa_note"]
        cal = tools.get_calendar(db, uid)
        assert cal["sources"]["calendar"]["official_status"] in ("VERIFIED", "STALE")
        assert cal["can_assert"] == (cal["sources"]["calendar"]["validity"] == "VALID")


def test_what_kibo_knows_lists_official_rules(student: dict[str, Any]) -> None:
    data = student["client"].get("/api/me/knows").json()
    rules = {r["key"]: r for r in data["rules"]}
    assert rules["timetable"]["official_status"] == "PLACEHOLDER" and rules["grades"]["official_status"] == "ASSUMED"
    assert all(not r["can_assert"] for k, r in rules.items() if k != "calendar")
    assert data["record"]["facts"][0]["official_status"] == "VERIFIED"


def test_one_students_toggle_leaves_others_alone(student: dict[str, Any]) -> None:
    """One student's toggle never changes another's."""
    uid = student["id"]
    other = _other_student(uid)
    _reset(uid)
    _reset(other)
    student["client"].put("/api/me/knows/consents/memory", json={"granted": False})
    with _db() as db:
        assert consent.allowed(db, other, "memory") is True
    _reset(uid)
