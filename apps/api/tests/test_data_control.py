"""Data control (docs/data-control/README.md): every admin edit is recorded and re-processed, whatever path it came
through, and the buddy sees it at once. Needs the throwaway database (see conftest.py); skipped without it.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from typing import Any
from urllib.parse import quote

import psycopg
import pytest
from psycopg.rows import dict_row

from api import answers, bank, chat, engine, reprocess
from api.config import get_settings
from tests.test_plan_consent import _db, _first_module, _login, student  # noqa: F401 - `student` is a fixture

COURSE = "CH2-03"  # a programming course of the test catalogue, with topics


@pytest.fixture
def admin(api_client: Any) -> Any:
    return _login(get_settings().seed_admin_email, get_settings().seed_admin_password)


def _adminer() -> psycopg.Connection[Any]:
    """A connection like Adminer's: the database's own login, no kibo.* settings."""
    return psycopg.connect(os.environ["TEST_DATABASE_URL"], autocommit=True, row_factory=dict_row)


def _changes(**where: Any) -> list[dict[str, Any]]:
    cond = " AND ".join(f"{k} = %s" for k in where) or "TRUE"
    with _db() as db:
        return db.execute(f"SELECT * FROM data_changes WHERE {cond} ORDER BY id", tuple(where.values())).fetchall()  # noqa: S608 - test


def _sync() -> None:
    """Serve the catalogue generation the database holds (what the listener does in the app)."""
    with _db() as db:
        engine.want_generation(reprocess.current_generation(db))


def _data_version(uid: int) -> int:
    with _db() as db:
        return db.execute("SELECT data_version FROM users WHERE id = %s", (uid,)).fetchone()["data_version"]


def _graded_row(admin: Any, uid: int) -> dict[str, Any]:
    prof = admin.get(f"/api/admin/students/{uid}").json()
    for sem in prof["record"]["semesters"]:
        for line in sem["courses"]:
            if line["row_id"] and line["grade"] and line["grade"] not in ("F", "S", "X"):
                return line
    pytest.skip("this student has no graded course")


def _other_grade(grade: str) -> str:
    return "A" if grade != "A" else "B"


@pytest.fixture
def plan_moves(student: dict[str, Any]) -> dict[str, Any]:  # noqa: F811
    """Work finished since the roadmap was made, so any rebuild differs from it and a preview is offered."""
    with _db() as db:
        engine.add_event(db, student["id"], "finished", {"module_id": _first_module(student["id"])}, "student")
    return student


# ---------------------------------------------------------------- the trigger and the outbox


def test_admin_grade_edit_is_recorded_with_actor_and_reason(admin: Any, plan_moves: dict[str, Any]) -> None:
    uid = plan_moves["id"]
    line = _graded_row(admin, uid)
    before = _data_version(uid)
    new = _other_grade(line["grade"])
    r = admin.patch(f"/api/admin/students/{uid}/courses/{line['row_id']}", json={"grade": new}, headers={"X-Change-Reason": quote("Marks re-totalled, é")})
    assert r.status_code == 200, r.text
    assert r.json()["reprocessed"]["changes"] >= 1
    row = _changes(entity="student_courses", entity_id=str(line["row_id"]))[-1]
    assert row["source"] == "admin_api" and row["status"] == "done" and row["reason"] == "Marks re-totalled, é"
    assert row["before"]["grade"] == line["grade"] and row["after"]["grade"] == new
    assert row["actor_id"] is not None and row["student_id"] == uid
    assert f"grade {line['grade']} → {new}" in reprocess.describe(row)
    assert _data_version(uid) > before
    # the buddy is told, and works from the record as it is now
    with _db() as db:
        parts = chat.state_parts(db, uid)
    assert any(f"→ {new}" in x for x in parts["recent_admin_changes"])


def test_app_writes_are_not_recorded(student: dict[str, Any]) -> None:  # noqa: F811
    uid = student["id"]
    n = len(_changes(student_id=uid))
    with _db() as db:
        engine.add_event(db, uid, "finished", {"module_id": _first_module(uid)}, "student")
        engine.update_settings(db, uid, include_semester=True)
    assert len(_changes(student_id=uid)) == n


def test_an_adminer_edit_is_reprocessed_by_the_listener(admin: Any, plan_moves: dict[str, Any]) -> None:
    uid = plan_moves["id"]
    line = _graded_row(admin, uid)
    before = _data_version(uid)
    with _adminer() as db:
        db.execute("UPDATE student_courses SET grade = %s WHERE id = %s", (_other_grade(line["grade"]), line["row_id"]))
    row = _changes(entity="student_courses", entity_id=str(line["row_id"]))[-1]
    assert row["source"] == "adminer" and row["status"] == "pending" and row["actor_id"] is None
    reprocess.drain()
    row = _changes(id=row["id"])[0]
    assert row["status"] == "done", row["error"]
    assert row["result"]["kind"] == "record"
    assert _data_version(uid) > before
    with _db() as db:
        offered = db.execute(
            "SELECT p.status, n.family FROM proposals p JOIN buddy_notifications n ON n.proposal_id = p.id WHERE p.user_id = %s AND p.change->>'tool' = 'record_changed' "
            "ORDER BY p.id DESC LIMIT 1",
            (uid,),
        ).fetchone()
    assert offered is not None and offered["family"] == "record"
    inbox = plan_moves["client"].get("/api/me/notifications").json()
    assert inbox["data_version"] == _data_version(uid) and inbox["last_change"]


def test_many_edits_to_one_student_make_one_preview(admin: Any, plan_moves: dict[str, Any]) -> None:
    uid = plan_moves["id"]
    with _db() as db:
        rows = db.execute("SELECT id, grade FROM student_courses WHERE student_id = %s AND grade IS NOT NULL ORDER BY id LIMIT 3", (uid,)).fetchall()
    if len(rows) < 2:
        pytest.skip("too few graded courses")
    with _adminer() as db, db.transaction():
        for r in rows:
            db.execute("UPDATE student_courses SET grade = %s WHERE id = %s", (_other_grade(r["grade"]), r["id"]))
    with _db() as db:
        before = db.execute("SELECT count(*) AS n FROM proposals WHERE user_id = %s AND change->>'tool' = 'record_changed'", (uid,)).fetchone()["n"]
    reprocess.drain()
    with _db() as db:
        after = db.execute("SELECT count(*) AS n FROM proposals WHERE user_id = %s AND change->>'tool' = 'record_changed'", (uid,)).fetchone()["n"]
    assert after - before <= 1


def test_deleting_a_student_is_one_change(admin: Any) -> None:
    prog = admin.get("/api/admin/catalogue").json()["programmes"][0]["id"]
    body = {"name": "Temp Student", "email": "temp.dc@mycollege.edu", "password": "password123", "roll_no": "TMPDC1", "programme_id": prog, "admission_year": 2024, "current_semester": 3, "honours": False}
    r = admin.post("/api/admin/students", json=body)
    assert r.status_code == 201, r.text
    uid = r.json()["id"]
    assert _changes(entity="students", entity_id=str(uid))[0]["status"] == "done"
    assert admin.delete(f"/api/admin/students/{uid}").status_code == 204
    gone = _changes(student_id=uid, op="delete")
    assert [c["entity"] for c in gone] == ["users"] and "password_hash" not in (gone[0]["before"] or {})


# ---------------------------------------------------------------- scores


def _mcq_topic() -> str:
    counts = bank.counts_by_topic()
    return next(t for t, c in sorted(counts.items()) if c.get("mcq", 0) >= 4 and t in engine.kb().topics)


def test_simulated_result_void_and_restore(admin: Any, student: dict[str, Any]) -> None:  # noqa: F811
    uid = student["id"]
    topic = _mcq_topic()
    with _db() as db:
        counted = len([e for e in answers.events(db, uid) if e["type"] == "answer"])
    r = admin.post(f"/api/admin/students/{uid}/scores", json={"topic_id": topic, "score": 0.75, "questions": 4, "label": "Mid-sem quiz"})
    assert r.status_code == 201, r.text
    out = r.json()
    assert out["asked"] == 4 and out["right"] == 3
    assert out["results"][0]["label"] == "Mid-sem quiz" and out["results"][0]["simulated"]
    sim = [a for a in out["attempts"] if a["simulated"]][:4]
    assert len(sim) == 4 and sum(a["correct"] for a in sim) == 3
    with _db() as db:
        now = len([e for e in answers.events(db, uid) if e["type"] == "answer"])
    assert now == counted + out["counting"]

    one = next(a for a in sim if a["correct"])
    r = admin.post(f"/api/admin/students/{uid}/attempts/{one['id']}/void", json={"reason": "copied"})
    assert r.status_code == 200, r.text
    row = next(a for a in r.json()["attempts"] if a["id"] == one["id"])
    assert row["voided_at"] and not row["counted"] and row["void_reason"] == "copied"
    with _db() as db:
        assert one["id"] not in {e["seq"] for e in answers.events(db, uid) if e["type"] == "answer"}
    assert admin.post(f"/api/admin/students/{uid}/attempts/{one['id']}/void", json={}).status_code == 409
    assert "voided" in reprocess.describe(_changes(entity="attempts", entity_id=str(one["id"]))[-1])

    r = admin.post(f"/api/admin/students/{uid}/attempts/{one['id']}/restore")
    assert r.status_code == 200
    row = next(a for a in r.json()["attempts"] if a["id"] == one["id"])
    assert row["voided_at"] is None

    r = admin.patch(f"/api/admin/students/{uid}/attempts/{one['id']}", json={"correct": False})
    assert r.status_code == 200
    assert next(a for a in r.json()["attempts"] if a["id"] == one["id"])["correct"] is False
    assert admin.patch(f"/api/admin/students/{uid}/attempts/{one['id']}", json={"score": 0.5}).status_code == 422  # an MCQ is right or wrong


def test_settings_change_is_offered_not_applied(admin: Any, student: dict[str, Any]) -> None:  # noqa: F811
    uid = student["id"]
    got = admin.get(f"/api/admin/students/{uid}/settings").json()
    assert got["settings"]["goal_variant_id"] == "sde_entry_level" and got["plan"]["version"] >= 1
    version = got["plan"]["version"]
    r = admin.post(f"/api/admin/students/{uid}/settings/propose", json={"tool": "set_hours", "args": {"sat": 6}})
    assert r.status_code == 200, r.text
    assert admin.get(f"/api/admin/students/{uid}/settings").json()["plan"]["version"] == version
    with _db() as db:
        assert engine.settings_row(db, uid)["weekday_minutes"][5] == 300
        note = db.execute("SELECT family FROM buddy_notifications WHERE proposal_id = %s", (r.json()["proposal_id"],)).fetchone()
    assert r.json()["status"] != "pending" or note["family"] == "data"
    assert admin.post(f"/api/admin/students/{uid}/settings/propose", json={"tool": "set_hours", "args": {}}).status_code == 422


# ---------------------------------------------------------------- the course catalogue


@pytest.fixture
def course(admin: Any) -> Iterator[dict[str, Any]]:
    """COURSE as it is, restored afterwards."""
    before = admin.get(f"/api/admin/courses/{COURSE}").json()
    yield before
    with _db() as db, db.transaction():
        db.execute("DELETE FROM course_topics WHERE course_id = %s", (COURSE,))
        for t in before["topics"]:
            db.execute("INSERT INTO course_topics (course_id, topic_id, level, status, note) VALUES (%s, %s, %s, %s, %s)", (COURSE, t["topic_id"], t["level"], t["status"], t["note"]))
        db.execute("DELETE FROM course_links WHERE course_id = %s", (COURSE,))
        for p in before["prerequisites"]:
            db.execute("INSERT INTO course_links VALUES (%s, %s)", (COURSE, p["id"]))
        db.execute("UPDATE courses SET name = %s, mapping_status = %s, mapping_note = NULL WHERE id = %s", (before["name"], before["mapping_status"], COURSE))
        reprocess.bump_generation(db)
    _sync()
    reprocess.drain()


def test_course_topics_edit_reloads_the_catalogue_and_reaches_its_students(admin: Any, course: dict[str, Any]) -> None:
    gen = engine.kb().generation
    assert gen is not None, "the api serves the catalogue from the database"
    keep = [{"topic_id": t["topic_id"], "level": t["level"]} for t in course["topics"][1:]]
    dropped = course["topics"][0]["topic_id"]
    r = admin.put(f"/api/admin/courses/{COURSE}/topics", json={"topics": keep})
    assert r.status_code == 200, r.text
    done = r.json()["reprocessed"]
    assert done["generation"] == gen + 1
    assert engine.kb().generation == gen + 1 and dropped not in engine.kb().course_topics.get(COURSE, {})
    fanned = _changes(op="fanout", status="pending")
    assert len(fanned) == done["students_queued"]
    with _db() as db:
        takers = {r["student_id"] for r in db.execute("SELECT DISTINCT student_id FROM student_courses WHERE course_id = %s", (COURSE,)).fetchall()}
    assert takers <= {c["student_id"] for c in fanned}
    reprocess.drain()
    assert all(c["status"] in ("done", "skipped") for c in _changes(op="fanout") if c["id"] in {f["id"] for f in fanned})
    assert any(c["entity"] == "course_topics" and c["op"] == "delete" and c["source"] == "admin_api" for c in _changes(entity_id=COURSE))


def test_a_broken_catalogue_is_refused(admin: Any, course: dict[str, Any]) -> None:
    gen = engine.kb().generation
    needs = course["unlocks"][0]["id"] if course["unlocks"] else None
    if needs:  # a cycle: COURSE needs a course that needs it
        r = admin.put(f"/api/admin/courses/{COURSE}/prerequisites", json={"needs": [needs]})
        assert r.status_code == 422 and "COURSE_CYCLE" in r.json()["detail"]
    r = admin.put(f"/api/admin/courses/{COURSE}/topics", json={"topics": [{"topic_id": "no.such_topic", "level": 1}]})
    assert r.status_code == 422
    fields = {k: course[k] for k in ("name", "programme_id", "semester", "credits", "ltp", "streams", "department", "description", "objectives", "mode")}
    r = admin.put(f"/api/admin/courses/{COURSE}", json={**fields, "kind": "option", "slots": []})
    assert r.status_code == 422 and "slot" in r.json()["detail"]  # an elective fills a slot (the KB's BAD_ELECTIVE, caught first)
    assert engine.kb().generation == gen
    assert admin.get(f"/api/admin/courses/{COURSE}").json()["kind"] == course["kind"]


def test_an_adminer_edit_that_breaks_the_catalogue_keeps_the_last_good_one(admin: Any, course: dict[str, Any]) -> None:
    gen = engine.kb().generation
    with _adminer() as db:
        db.execute("INSERT INTO course_topics (course_id, topic_id, level) VALUES (%s, 'no.such_topic', 1)", (COURSE,))
    reprocess.drain()
    bad = _changes(entity="course_topics", entity_id=COURSE, source="adminer")[-1]
    assert bad["status"] == "failed" and "UNKNOWN_TOPIC" in bad["error"]
    assert engine.kb().generation == gen  # still served
    listed = admin.get("/api/admin/changes", params={"status": "failed"}).json()
    assert any(c["id"] == bad["id"] for c in listed["changes"])
    with _adminer() as db:
        db.execute("DELETE FROM course_topics WHERE course_id = %s AND topic_id = 'no.such_topic'", (COURSE,))
    reprocess.drain()
    assert engine.kb().generation == gen + 1


def test_a_new_course_is_mapped_or_marked_unmapped(admin: Any) -> None:
    prog = admin.get(f"/api/admin/courses/{COURSE}").json()["programme_id"]
    topic = next(iter(engine.kb().topics.values()))
    hint = admin.post("/api/admin/courses/suggest-topics", json={"name": topic.name, "description": f"Covers {topic.name.lower()} in depth.", "use_model": False}).json()
    assert hint["fits"] and topic.topic_id in {s["topic_id"] for s in hint["suggestions"]}
    none = admin.post("/api/admin/courses/suggest-topics", json={"name": "Zxqv Wklm", "description": "Qqqq rrrr ssss.", "use_model": False}).json()
    assert not none["fits"] and none["note"]
    # a stray shared word ("classical", "history") is not a fit
    music = {"name": "Indian Classical Music Appreciation", "description": "Ragas, talas, the history of Hindustani and Carnatic music.", "use_model": False}
    assert not admin.post("/api/admin/courses/suggest-topics", json=music).json()["fits"]

    base = {"programme_id": prog, "semester": 8, "credits": 6, "kind": "core", "description": "Something new."}
    try:
        r = admin.post("/api/admin/courses", json={**base, "id": "DC-NEW-1", "name": "Nothing we teach"})
        assert r.status_code == 201, r.text
        assert r.json()["mapping_status"] == "unmapped" and r.json()["mapping_note"]
        assert "DC-NEW-1" in engine.kb().courses and not engine.kb().course_topics.get("DC-NEW-1")
        r = admin.post("/api/admin/courses", json={**base, "id": "DC-NEW-2", "name": topic.name, "topics": [{"topic_id": topic.topic_id, "level": 2}]})
        assert r.status_code == 201, r.text
        assert r.json()["mapping_status"] == "mapped" and engine.kb().course_topics["DC-NEW-2"] == {topic.topic_id: 2}
        assert admin.post("/api/admin/courses", json={**base, "id": "DC-NEW-2", "name": "Again"}).status_code == 409
        listed = admin.get("/api/admin/courses").json()
        assert listed["unmapped"] >= 1
    finally:
        with _db() as db, db.transaction():
            db.execute("DELETE FROM courses WHERE id IN ('DC-NEW-1', 'DC-NEW-2')")
            reprocess.bump_generation(db)
        _sync()
        reprocess.drain()


def test_a_new_elective_is_offered_in_its_slots(admin: Any) -> None:
    """An open or department elective is offered by naming its slots: then it is a choice on the student's Acads
    page and in the buddy's elective advice. Its semester is its first slot's."""
    from api import tools

    listed = admin.get("/api/admin/courses").json()
    prog = admin.get(f"/api/admin/courses/{COURSE}").json()["programme_id"]
    oe = [s for s in listed["slots"] if s["programme_id"] == prog and s["type"] == "Open elective"]
    assert oe, "the programme has open elective slots"
    topic = next(iter(engine.kb().topics.values()))
    body = {"id": "DC-OE-1", "name": "Elective for the test", "programme_id": prog, "semester": 1, "credits": 9, "kind": "option",
            "slots": [s["id"] for s in oe], "topics": [{"topic_id": topic.topic_id, "level": 2}]}
    try:
        assert admin.post("/api/admin/courses", json={**body, "slots": []}).status_code == 422  # an elective fills a slot
        assert admin.post("/api/admin/courses", json={**body, "slots": [COURSE]}).status_code == 422  # a core course is no slot
        r = admin.post("/api/admin/courses", json=body)
        assert r.status_code == 201, r.text
        out = r.json()
        assert out["type"] == "Open elective" and out["semester"] == min(s["semester"] for s in oe)
        c = engine.kb().courses["DC-OE-1"]
        assert c.kind == "option" and set(c.slots) == {s["id"] for s in oe}
        assert next(r for r in admin.get("/api/admin/courses").json()["courses"] if r["id"] == "DC-OE-1")["type"] == "Open elective"
        with _db() as db:
            uids = [r["user_id"] for r in db.execute("SELECT user_id FROM students WHERE programme_id = %s AND current_semester <= %s", (prog, out["semester"])).fetchall()]
            offered = [o["course_id"] for uid in uids[:20] for slot in tools.list_electives(db, uid) for o in slot["options"]]
        assert uids and "DC-OE-1" in offered
    finally:
        with _db() as db, db.transaction():
            db.execute("DELETE FROM courses WHERE id = 'DC-OE-1'")
            reprocess.bump_generation(db)
        _sync()
        reprocess.drain()
