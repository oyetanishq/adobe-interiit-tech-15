"""Profile & settings' account actions: change password, and Delete profile (api/reset.py), which takes a student
back to before onboarding and keeps only the login and the academic record. Needs the throwaway database (see
conftest.py); skipped without it. Each test makes its own students, so the seeded ones are untouched."""

from __future__ import annotations

import itertools
import uuid
from datetime import timedelta
from typing import Any

from api import engine, reset
from api.security import password_hash
from tests.test_plan_consent import _db, _login

PASSWORD = "first-password-1"
_n = itertools.count(1)


def _new_student(with_record: bool = False) -> dict[str, Any]:
    """A fresh student account; with_record copies a seeded student's academic record onto it."""
    n = next(_n)
    email = f"account-test-{uuid.uuid4().hex[:10]}@mycollege.edu"
    with _db() as db:
        uid = db.execute(
            "INSERT INTO users (email, password_hash, role, name, onboarded_at) VALUES (%s, %s, 'student', %s, now()) RETURNING id",
            (email, password_hash.hash(PASSWORD), f"Account Test {n}"),
        ).fetchone()["id"]
        if with_record:
            src = db.execute("SELECT * FROM students ORDER BY user_id LIMIT 1").fetchone()
            db.execute(
                "INSERT INTO students (user_id, roll_no, programme_id, admission_year, current_semester, honours) VALUES (%s, %s, %s, %s, %s, %s)",
                (uid, f"ACCT{uuid.uuid4().hex[:8].upper()}", src["programme_id"], src["admission_year"], src["current_semester"], src["honours"]),
            )
            db.execute(
                "INSERT INTO student_courses (student_id, course_id, semester, attempt, slot_id, grade, source) "
                "SELECT %s, course_id, semester, attempt, slot_id, grade, source FROM student_courses WHERE student_id = %s",
                (uid, src["user_id"]),
            )
    return {"id": uid, "email": email}


# ---------------------------------------------------------------- change password


def test_change_password_needs_the_current_one(api_client: Any) -> None:
    s = _new_student()
    c = _login(s["email"], PASSWORD)
    r = c.post("/api/auth/password", json={"current_password": "wrong-one", "new_password": "second-password-2"})
    assert r.status_code == 400 and "current password" in r.json()["detail"]
    assert c.post("/api/auth/password", json={"current_password": PASSWORD, "new_password": "short"}).status_code == 422
    assert c.post("/api/auth/password", json={"current_password": PASSWORD, "new_password": PASSWORD}).status_code == 400


def test_change_password_keeps_this_session_and_logs_out_the_others(api_client: Any) -> None:
    s = _new_student()
    here, elsewhere = _login(s["email"], PASSWORD), _login(s["email"], PASSWORD)
    r = here.post("/api/auth/password", json={"current_password": PASSWORD, "new_password": "second-password-2"})
    assert r.status_code == 204, r.text
    assert here.get("/api/auth/me").status_code == 200
    assert elsewhere.get("/api/auth/me").status_code == 401
    assert api_client.post("/api/auth/login", json={"email": s["email"], "password": PASSWORD}).status_code == 401
    _login(s["email"], "second-password-2")


# ---------------------------------------------------------------- delete profile


def _fill(uid: int, friend: int) -> int:
    """Give the student a roadmap, settings, a chat, a saved opportunity, a photo-less avatar row and a circle they
    own with a friend in it (plus a post and a link). Returns the circle's id."""
    with _db() as db:
        hard = engine.today_for(db, uid) + timedelta(days=200)
        engine.update_settings(db, uid, goal_variant_id="sde:foundations", goals=[], hard_date=hard, mode="full",
                               weekday_minutes=[120] * 7, include_semester=False)
        engine.save_plan(db, uid, engine.build(db, uid), "First roadmap (test)")
        session = db.execute("INSERT INTO chat_sessions (user_id) VALUES (%s) RETURNING id", (uid,)).fetchone()["id"]
        db.execute("INSERT INTO chat_messages (session_id, role, content) VALUES (%s, 'user', 'hello')", (session,))
        db.execute("INSERT INTO saved_opportunities (user_id, opportunity_id) VALUES (%s, 'SDE-01')", (uid,))
        db.execute("UPDATE users SET buddy = 'fox' WHERE id = %s", (uid,))
        circle = db.execute("INSERT INTO circles (name, goal, size, visibility) VALUES ('Reset test circle', 'both', 4, 'open') RETURNING id").fetchone()["id"]
        db.execute("INSERT INTO circle_members (circle_id, user_id, role) VALUES (%s, %s, 'owner'), (%s, %s, 'member')", (circle, uid, circle, friend))
        post = db.execute("INSERT INTO circle_posts (circle_id, author_id, body) VALUES (%s, %s, 'my question') RETURNING id", (circle, uid)).fetchone()["id"]
        db.execute("INSERT INTO circle_posts (circle_id, author_id, body, parent_id) VALUES (%s, %s, 'a reply', %s)", (circle, friend, post))
        db.execute("INSERT INTO circle_posts (circle_id, author_id, body) VALUES (%s, %s, 'friend asks')", (circle, friend))
    return circle


def _rows_left(uid: int) -> dict[str, int]:
    """Rows still pointing at the student, per table.column, over every foreign key to users."""
    out = {}
    with _db() as db:
        for r in reset._user_columns(db):
            n = db.execute(f'SELECT count(*) AS n FROM "{r["schema"]}"."{r["tbl"]}" WHERE "{r["col"]}" = %s', (uid,)).fetchone()["n"]  # noqa: S608
            if n:
                out[f"{r['tbl']}.{r['col']}"] = n
    return out


def test_delete_profile_needs_the_phrase_and_the_password(api_client: Any) -> None:
    s = _new_student()
    c = _login(s["email"], PASSWORD)
    assert c.post("/api/me/reset", json={"phrase": "delete", "password": PASSWORD}).status_code == 400
    assert c.post("/api/me/reset", json={"phrase": "delete my profile", "password": "wrong-one"}).status_code == 400
    with _db() as db:
        assert db.execute("SELECT onboarded_at FROM users WHERE id = %s", (s["id"],)).fetchone()["onboarded_at"] is not None


def test_delete_profile_goes_back_to_before_onboarding(api_client: Any) -> None:
    s, friend = _new_student(with_record=True), _new_student()
    circle = _fill(s["id"], friend["id"])
    with _db() as db:
        record = db.execute("SELECT count(*) AS n FROM student_courses WHERE student_id = %s", (s["id"],)).fetchone()["n"]
    assert record > 0 and "plans.user_id" in _rows_left(s["id"])

    here, elsewhere = _login(s["email"], PASSWORD), _login(s["email"], PASSWORD)
    r = here.post("/api/me/reset", json={"phrase": "  Delete my profile ", "password": PASSWORD})
    assert r.status_code == 204, r.text

    # only the academic record still points at the student
    assert _rows_left(s["id"]) == {"students.user_id": 1}
    with _db() as db:
        user = db.execute("SELECT email, name, onboarded_at, buddy FROM users WHERE id = %s", (s["id"],)).fetchone()
        assert user["email"] == s["email"] and user["onboarded_at"] is None and user["buddy"] == "penguin"
        assert db.execute("SELECT count(*) AS n FROM student_courses WHERE student_id = %s", (s["id"],)).fetchone()["n"] == record
        # the circle passed to the friend; the friend's own question stays, the student's question (and its replies) went
        assert db.execute("SELECT user_id, role FROM circle_members WHERE circle_id = %s", (circle,)).fetchall() == [{"user_id": friend["id"], "role": "owner"}]
        assert [p["body"] for p in db.execute("SELECT body FROM circle_posts WHERE circle_id = %s", (circle,)).fetchall()] == ["friend asks"]

    # this browser stays logged in and is sent to onboarding; the other session is logged out
    me = here.get("/api/auth/me")
    assert me.status_code == 200 and me.json()["onboarded"] is False
    assert elsewhere.get("/api/auth/me").status_code == 401
    # a fresh start works: settings come back on first read
    assert here.get("/api/me/onboarding").status_code == 200


def test_the_last_member_out_deletes_the_circle(api_client: Any) -> None:
    s = _new_student()
    with _db() as db:
        circle = db.execute("INSERT INTO circles (name, goal, size, visibility) VALUES ('Solo circle', 'both', 4, 'open') RETURNING id").fetchone()["id"]
        db.execute("INSERT INTO circle_members (circle_id, user_id, role) VALUES (%s, %s, 'owner')", (circle, s["id"]))
    r = _login(s["email"], PASSWORD).post("/api/me/reset", json={"phrase": "delete my profile", "password": PASSWORD})
    assert r.status_code == 204
    with _db() as db:
        assert db.execute("SELECT 1 FROM circles WHERE id = %s", (circle,)).fetchone() is None


def test_logged_out_is_401(api_client: Any) -> None:
    from fastapi.testclient import TestClient

    from api.main import app

    anon = TestClient(app)
    assert anon.post("/api/me/reset", json={"phrase": "delete my profile", "password": "x"}).status_code == 401
    assert anon.post("/api/auth/password", json={"current_password": "x", "new_password": "long-enough-1"}).status_code == 401
