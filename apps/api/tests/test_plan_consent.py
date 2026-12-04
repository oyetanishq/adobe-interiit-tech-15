"""Consent on every path that changes the roadmap (handoff F-078, release gate CONSENT-06).

Each route previews first (a stored, verified, hash-bound proposal per option) and applies only that proposal.
For every route: the previewed option applies; a preview made before the roadmap changed is refused; another
student's proposal id is refused; the verifier runs on what gets saved. Needs the throwaway database
(see conftest.py); skipped without it.
"""

from __future__ import annotations

import itertools
from collections.abc import Callable, Iterator
from datetime import timedelta
from typing import Any

import pytest

from api import engine
from api.config import get_settings
from tests.seeded import plain_students

_students = itertools.count()


def _login(email: str, password: str) -> Any:
    from fastapi.testclient import TestClient

    from api.main import app

    c = TestClient(app)
    r = c.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return c


def _db() -> Any:
    from api.db import connect

    return connect()


@pytest.fixture
def student(api_client: Any) -> Iterator[dict[str, Any]]:
    """A seeded student with a goal, a target date and a first roadmap (as onboarding's finish makes it)."""
    profiles = plain_students()
    p = profiles[next(_students) % len(profiles)]
    with _db() as db:
        uid = db.execute("SELECT id FROM users WHERE email = %s", (p["email"],)).fetchone()["id"]
        db.execute("DELETE FROM plans WHERE user_id = %s", (uid,))
        db.execute("DELETE FROM learner_events WHERE user_id = %s", (uid,))
        db.execute("DELETE FROM proposals WHERE user_id = %s", (uid,))
        db.execute("DELETE FROM dashboard_state WHERE user_id = %s", (uid,))
        db.execute("DELETE FROM attempts WHERE user_id = %s", (uid,))  # quiz evidence another test left
        hard = engine.today_for(db, uid) + timedelta(days=300)
        # the seeded students are shared by many tests: reset what a test may leave behind (the exam pause, a focus)
        engine.update_settings(db, uid, goal_variant_id="sde_entry_level", hard_date=hard, mode="full", weekday_minutes=[180, 180, 180, 180, 180, 300, 300], include_semester=False,
                               exam_pause={"on": True, "before": 7, "rest": 2, "ramp": 5}, focus=None, goals=[])
        engine.save_plan(db, uid, engine.build(db, uid), "First roadmap (test)")
        db.execute("UPDATE users SET onboarded_at = now() WHERE id = %s", (uid,))
    yield {"id": uid, "email": p["email"], "client": _login(p["email"], get_settings().seed_student_password)}


def _version(uid: int) -> int:
    with _db() as db:
        return engine.current_plan(db, uid)["version"]


def _move_plan_on(uid: int) -> None:
    """Something else changes the roadmap after the preview (another tab, the chat)."""
    with _db() as db:
        engine.save_plan(db, uid, engine.current_plan(db, uid)["plan"], "Changed elsewhere (test)")


def _first_module(uid: int) -> str:
    with _db() as db:
        plan = engine.current_plan(db, uid)["plan"]
    return next(e["module_id"] for d in plan["days"] for e in d["entries"] if e.get("module_id") and e["kind"] != "semester")


# each route: make a preview and return a pending proposal id; the path that applies it, and its body
def _replan(s: dict[str, Any]) -> int:
    r = s["client"].post("/api/me/plan/replan/preview")
    assert r.status_code == 200, r.text
    shift = r.json()["shift"]
    assert shift["status"] == "pending", shift
    return shift["proposal_id"]


def _update(s: dict[str, Any]) -> int:
    with _db() as db:  # new evidence, so the update has something to change
        engine.add_event(db, s["id"], "finished", {"module_id": _first_module(s["id"])}, "student")
    r = s["client"].post("/api/me/plan/update/preview")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["changed"] and body["status"] == "pending", body
    return body["proposal_id"]


def _reschedule(s: dict[str, Any]) -> int:
    r = s["client"].post("/api/me/dashboard/reschedule/preview")
    assert r.status_code == 200, r.text
    opt = next(o for o in r.json()["options"] if o["id"] == "shift")
    assert opt["status"] == "pending" and opt["offered"] and len(opt["load"]) == 7, opt
    return opt["proposal_id"]


def _week(s: dict[str, Any]) -> int:
    r = s["client"].post("/api/me/profile/week/preview", json={"weekday_minutes": [240, 240, 240, 240, 240, 300, 300]})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "pending", r.json()
    return r.json()["proposal_id"]


PAUSE_OFF = {"on": False, "before": 7, "rest": 2, "ramp": 5}


def _exam_pause(s: dict[str, Any]) -> int:
    r = s["client"].post("/api/me/profile/exam-pause/preview", json=PAUSE_OFF)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "pending", r.json()
    return r.json()["proposal_id"]


ROUTES: dict[str, tuple[Callable[[dict[str, Any]], int], str]] = {
    "replan": (_replan, "/api/me/plan/replan"),
    "update": (_update, "/api/me/plan/update"),
    "reschedule": (_reschedule, "/api/me/dashboard/reschedule"),
    "week": (_week, "/api/me/profile/week"),
    "exam_pause": (_exam_pause, "/api/me/profile/exam-pause"),
}


@pytest.mark.parametrize("route", ROUTES)
def test_previewed_option_applies(route: str, student: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    preview, path = ROUTES[route]
    pid = preview(student)
    before = _version(student["id"])
    checked = []
    real = engine.check
    monkeypatch.setattr(engine, "check", lambda *a, **k: checked.append(1) or real(*a, **k))
    r = student["client"].post(path, json={"proposal_id": pid})
    assert r.status_code == 200, r.text
    assert checked, "the verifier ran on the roadmap being saved"
    assert _version(student["id"]) == before + 1
    with _db() as db:
        assert db.execute("SELECT status FROM proposals WHERE id = %s", (pid,)).fetchone()["status"] == "accepted"
        saved = engine.current_plan(db, student["id"])["plan"]
        preview_plan = db.execute("SELECT preview FROM proposals WHERE id = %s", (pid,)).fetchone()["preview"]["plan"]
    assert saved["fingerprint"] == preview_plan["fingerprint"], "exactly the previewed roadmap is saved"
    # the same proposal cannot be applied twice
    assert student["client"].post(path, json={"proposal_id": pid}).status_code == 409


@pytest.mark.parametrize("route", ROUTES)
def test_stale_preview_is_refused(route: str, student: dict[str, Any]) -> None:
    preview, path = ROUTES[route]
    pid = preview(student)
    _move_plan_on(student["id"])
    before = _version(student["id"])
    r = student["client"].post(path, json={"proposal_id": pid})
    assert r.status_code == 412, r.text
    assert _version(student["id"]) == before


@pytest.mark.parametrize("route", ROUTES)
def test_foreign_or_other_kind_proposal_is_refused(route: str, student: dict[str, Any]) -> None:
    preview, path = ROUTES[route]
    pid = preview(student)
    other = next(iter(_other_students(student)))
    assert other.post(path, json={"proposal_id": pid}).status_code == 404
    wrong = "/api/me/plan/update" if route != "update" else "/api/me/dashboard/reschedule"
    assert student["client"].post(wrong, json={"proposal_id": pid}).status_code == 404
    assert student["client"].post(path, json={"proposal_id": 987654321}).status_code == 404


def _other_students(s: dict[str, Any]) -> Iterator[Any]:
    for p in plain_students():
        if p["email"] != s["email"]:
            yield _login(p["email"], get_settings().seed_student_password)


@pytest.mark.parametrize("route", ROUTES)
def test_verifier_failure_blocks_save(route: str, student: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    preview, path = ROUTES[route]
    pid = preview(student)
    before = _version(student["id"])
    monkeypatch.setattr(engine, "check", lambda *a, **k: ["a broken rule (test)"])
    r = student["client"].post(path, json={"proposal_id": pid})
    assert r.status_code == 412, r.text
    assert _version(student["id"]) == before


def test_preview_rejected_by_verifier_is_impossible(student: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(engine, "check", lambda *a, **k: ["a broken rule (test)"])
    r = student["client"].post("/api/me/dashboard/reschedule/preview")
    opts = r.json()["options"]
    assert all(o["status"] == "impossible" and not o["offered"] for o in opts)
    assert r.json()["recommended"] is None
    assert "checker rejected" in opts[0]["why_not"]
    assert student["client"].post("/api/me/dashboard/reschedule", json={"proposal_id": opts[0]["proposal_id"]}).status_code == 409


def test_week_that_does_not_fit_is_impossible(student: dict[str, Any]) -> None:
    before = _version(student["id"])
    r = student["client"].post("/api/me/profile/week/preview", json={"weekday_minutes": [5, 0, 0, 0, 0, 0, 0]})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "impossible" and "no longer fits" in body["message"]
    assert body["alternatives"]["fit_options"] is not None
    assert student["client"].post("/api/me/profile/week", json={"proposal_id": body["proposal_id"]}).status_code == 409
    assert _version(student["id"]) == before


def test_new_preview_supersedes_the_old(student: dict[str, Any]) -> None:
    first = _reschedule(student)
    second = _reschedule(student)
    assert student["client"].post("/api/me/dashboard/reschedule", json={"proposal_id": first}).status_code == 412
    assert student["client"].post("/api/me/dashboard/reschedule", json={"proposal_id": second}).status_code == 200


def test_undo_restores_only_while_nothing_changed(student: dict[str, Any]) -> None:
    c = student["client"]
    with _db() as db:
        old_minutes = list(engine.settings_row(db, student["id"])["weekday_minutes"])
    start = _version(student["id"])
    rec = c.post("/api/me/profile/week", json={"proposal_id": _week(student)}).json()
    with _db() as db:
        assert list(engine.settings_row(db, student["id"])["weekday_minutes"]) == [240, 240, 240, 240, 240, 300, 300]
    assert c.post(f"/api/me/dashboard/adjustments/{rec['id']}/undo").status_code == 200
    with _db() as db:
        assert list(engine.settings_row(db, student["id"])["weekday_minutes"]) == old_minutes
        restored = engine.current_plan(db, student["id"])["plan"]
        first = db.execute("SELECT plan FROM plans WHERE user_id = %s AND version = %s", (student["id"], start)).fetchone()["plan"]
    assert restored["fingerprint"] == first["fingerprint"]

    rec = c.post("/api/me/dashboard/reschedule", json={"proposal_id": _reschedule(student)}).json()
    _move_plan_on(student["id"])
    assert c.post(f"/api/me/dashboard/adjustments/{rec['id']}/undo").status_code == 409


# ---------------------------------------------------------------- an admin's edit to the academic record


def _admin_edit(uid: int) -> None:
    """An admin edits the student's profile (here: their name, the rest unchanged)."""
    admin = _login(get_settings().seed_admin_email, get_settings().seed_admin_password)
    prof = admin.get(f"/api/admin/students/{uid}").json()
    body = {k: prof["profile"][k] for k in ("roll_no", "admission_year", "current_semester", "honours")}
    body["programme_id"] = prof["profile"]["programme"]["id"]
    body["name"] = prof["name"]
    r = admin.put(f"/api/admin/students/{uid}", json=body)
    assert r.status_code == 200, r.text


def _record_proposal(uid: int) -> dict[str, Any] | None:
    with _db() as db:
        return db.execute(
            "SELECT p.id, p.status, n.id AS notification FROM proposals p LEFT JOIN buddy_notifications n ON n.proposal_id = p.id "
            "WHERE p.user_id = %s AND p.change->>'tool' = 'record_changed' ORDER BY p.id DESC LIMIT 1",
            (uid,),
        ).fetchone()


@pytest.fixture
def record_student(student: dict[str, Any]) -> dict[str, Any]:
    # work finished since the roadmap was made, so a rebuild after the edit differs from it
    with _db() as db:
        engine.add_event(db, student["id"], "finished", {"module_id": _first_module(student["id"])}, "student")
    before = _version(student["id"])
    _admin_edit(student["id"])
    assert _version(student["id"]) == before, "the admin's edit does not replace the roadmap"
    row = _record_proposal(student["id"])
    assert row is not None, "a proposal waits for the student"
    return {**student, "proposal": row}


def test_record_edit_reaches_the_bell_and_applies(record_student: dict[str, Any]) -> None:
    s = record_student
    c = s["client"]
    inbox = c.get("/api/me/notifications").json()
    item = next(n for n in inbox["items"] if n["id"] == s["proposal"]["notification"])
    assert item["proposal"]["id"] == s["proposal"]["id"] and item["proposal"]["label"] == "Your academic record was updated"
    if item["proposal"]["status"] != "pending":
        pytest.skip("the rebuilt roadmap did not pass for this student; shown as not possible")
    before = _version(s["id"])
    r = c.post(f"/api/me/proposals/{s['proposal']['id']}", json={"accept": True})
    assert r.status_code == 200, r.text
    assert _version(s["id"]) == before + 1


def test_record_proposal_stale_and_foreign(record_student: dict[str, Any]) -> None:
    s = record_student
    other = next(iter(_other_students(s)))
    assert other.post(f"/api/me/proposals/{s['proposal']['id']}", json={"accept": True}).status_code == 404
    _move_plan_on(s["id"])
    r = s["client"].post(f"/api/me/proposals/{s['proposal']['id']}", json={"accept": True})
    assert r.status_code == 409 and "changed since" in r.json()["detail"]


def test_new_record_edit_replaces_the_waiting_one(record_student: dict[str, Any]) -> None:
    s = record_student
    _admin_edit(s["id"])
    with _db() as db:
        old = db.execute("SELECT status FROM proposals WHERE id = %s", (s["proposal"]["id"],)).fetchone()
        note = db.execute("SELECT status FROM buddy_notifications WHERE id = %s", (s["proposal"]["notification"],)).fetchone()
    assert old["status"] == "stale" and note["status"] == "dismissed"



def test_record_edit_that_breaks_the_roadmap_does_not_fail(student: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    """If the rebuilt roadmap does not pass the checker, the edit is still saved; the student's plan stays, and the
    bell says so with a card marked not possible."""
    with _db() as db:
        engine.add_event(db, student["id"], "finished", {"module_id": _first_module(student["id"])}, "student")
    before = _version(student["id"])
    monkeypatch.setattr(engine, "check", lambda *a, **k: ["a broken rule (test)"])
    _admin_edit(student["id"])
    assert _version(student["id"]) == before
    row = _record_proposal(student["id"])
    assert row["status"] == "impossible"
    item = next(n for n in student["client"].get("/api/me/notifications").json()["items"] if n["id"] == row["notification"])
    assert "no longer fits" in item["body"] and item["proposal"]["status"] == "impossible"


def test_exam_pause_settings_apply_and_undo(student: dict[str, Any]) -> None:
    c = student["client"]
    with _db() as db:
        assert engine.settings_row(db, student["id"])["exam_pause"] == {"on": True, "before": 7, "rest": 2, "ramp": 5}  # on by default
    assert c.post("/api/me/profile/exam-pause/preview", json={"on": True, "before": 7, "rest": 2, "ramp": 5}).status_code == 409  # no change
    assert c.post("/api/me/profile/exam-pause/preview", json={"on": True, "before": 60, "rest": 2, "ramp": 5}).status_code == 422
    rec = c.post("/api/me/profile/exam-pause", json={"proposal_id": _exam_pause(student)}).json()
    with _db() as db:
        assert engine.settings_row(db, student["id"])["exam_pause"] == PAUSE_OFF
    assert c.post(f"/api/me/dashboard/adjustments/{rec['id']}/undo").status_code == 200
    with _db() as db:
        assert engine.settings_row(db, student["id"])["exam_pause"]["on"] is True
    assert "pause" in c.get("/api/me/dashboard").json()
