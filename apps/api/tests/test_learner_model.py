"""What Kibo knows (strategy B8): the open learner model, and the corrections the student can make on it.

Needs the throwaway database (see conftest.py); skipped without it.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from api import engine
from api.memory.base import create_store
from api.memory.store import Note
from tests.test_plan_consent import _db, student  # noqa: F401 - the fixture


def _seed_memory(uid: int) -> None:
    with _db() as db:
        store = create_store(db, uid)
        store.save_note(Note(id="study-time", type="preference", aliases=["study-time"], facts=["Prefers studying late at night; stated on 2026-01-02.", "Likes short videos"]), op="create", actor="consolidation", session_id="session-1")


def _facts(client: Any) -> dict[str, Any]:
    r = client.get("/api/me/knows")
    assert r.status_code == 200, r.text
    return r.json()


def test_lists_every_group_with_states(student: dict[str, Any]) -> None:
    _seed_memory(student["id"])
    data = _facts(student["client"])
    goal = {f["key"]: f for f in data["goal"]}
    assert goal["goal"]["state"] == "CURRENT" and goal["goal"]["value"]
    assert goal["hard_date"]["value"] and goal["weekday_minutes"]["value"]
    assert data["evidence"], "goal skills are listed"
    assert all(t["state"] in ("CURRENT", "UNKNOWN", "STALE") for s in data["evidence"] for t in s["topics"])
    prefs = {f["key"]: f for f in data["preferences"]}
    assert set(prefs) >= {"overall_level", "learning_formats", "practice_types", "practice_style", "preference_notes", "skill_confidence"}
    note = next(n for n in data["memory"]["notes"] if n["note_id"] == "study-time")
    old = next(f for f in note["facts"] if f["text"] == "Prefers studying late at night")
    assert old["date"] == "2026-01-02" and old["source"] == "buddy"
    # stated on 2026-01-02: more than 180 days before today, so it may be out of date
    assert old["state"] == ("STALE" if date(2026, 1, 2) < date.today() - timedelta(days=180) else "CURRENT")
    assert [s["key"] for s in data["memory"]["profile"]] == ["life_context", "communication_style", "autonomy"]
    assert data["record"] is not None and data["record"]["facts"][0]["key"] == "cgpa"


def test_self_rating_against_evidence_is_a_conflict(student: dict[str, Any]) -> None:
    c = student["client"]
    skill = _facts(c)["evidence"][0]
    topic = skill["topics"][0]["topic_id"]
    # Wrong answers on a topic of the skill: the evidence says still learning
    from api import bank

    with _db() as db:
        qs = bank.topic_questions(topic, "mcq")[:3]
        for q in qs:
            wrong = next(o["id"] for o in bank.public(q)["options"] if o["id"] != q.answer)
            db.execute(
                "INSERT INTO attempts (user_id, question_id, kind, topic_id, context, answer, correct, score, response_ms, at) VALUES (%s, %s, 'mcq', %s, 'practice', %s, false, 0, 9000, %s)",
                (student["id"], q.id, topic, wrong, engine.engine_now(db, student["id"])),
            )
    r = c.put("/api/me/knows/preferences", json={"skill_confidence": {skill["skill_id"]: 4}})
    assert r.status_code == 200, r.text
    again = next(s for s in _facts(c)["evidence"] if s["skill_id"] == skill["skill_id"])
    assert again["self_rating"]["value"] == 4
    assert again["state"] == "CONFLICT" and again["conflict"]
    answered = next(t for t in again["topics"] if t["topic_id"] == topic)
    assert answered["counted"] >= 1 and answered["answers"][0]["source_label"] == "Practice"


def test_edit_a_preference_reuses_onboarding_validation(student: dict[str, Any]) -> None:
    c = student["client"]
    r = c.put("/api/me/knows/preferences", json={"learning_formats": ["docs", "video"], "overall_level": "intermediate"})
    assert r.status_code == 200, r.text
    prefs = {f["key"]: f for f in _facts(c)["preferences"]}
    assert prefs["learning_formats"]["value"] == ["docs", "video"]
    assert prefs["overall_level"]["value"] == "intermediate"
    assert prefs["learning_formats"]["date"] == date.today().isoformat()
    # onboarding's rules apply here too
    assert c.put("/api/me/knows/preferences", json={"overall_level": "wizard"}).status_code == 422
    assert c.put("/api/me/knows/preferences", json={"practice_style": {"nope": "x"}}).status_code == 422
    assert c.put("/api/me/knows/preferences", json={"skill_confidence": {"not_a_skill": 2}}).status_code == 422
    # and what changes the roadmap is refused: it needs a preview
    assert c.put("/api/me/knows/preferences", json={"weekday_minutes": [60] * 7}).status_code == 422
    assert c.put("/api/me/knows/preferences", json={"goal_variant_id": "sde_entry_level"}).status_code == 422


def test_edit_and_delete_a_memory_fact(student: dict[str, Any]) -> None:
    _seed_memory(student["id"])
    c = student["client"]
    note = next(n for n in _facts(c)["memory"]["notes"] if n["note_id"] == "study-time")
    first, second = note["facts"]
    r = c.put(f"/api/me/knows/memory/facts/{first['id']}", json={"text": "Prefers studying in the morning"})
    assert r.status_code == 200, r.text
    note = next(n for n in _facts(c)["memory"]["notes"] if n["note_id"] == "study-time")
    edited = next(f for f in note["facts"] if f["text"] == "Prefers studying in the morning")
    assert edited["source"] == "student" and edited["date"] == date.today().isoformat() and edited["state"] == "CURRENT"
    assert all(f["text"] != "Prefers studying late at night" for f in note["facts"])
    with _db() as db:
        rev = db.execute(
            "SELECT r.actor, r.op FROM memory.note_revisions r JOIN memory.notes n ON n.pk = r.note_pk WHERE n.user_id = %s AND n.note_id = 'study-time' ORDER BY r.version DESC LIMIT 1",
            (student["id"],),
        ).fetchone()
        assert rev["actor"] == "student" and rev["op"] == "update"
        old = db.execute("SELECT deleted_at FROM memory.note_facts WHERE id = %s", (first["id"],)).fetchone()
        assert old["deleted_at"] is not None  # a soft delete: the old wording stays in the history

    assert c.delete(f"/api/me/knows/memory/facts/{second['id']}").json() == {"status": "deleted", "note_removed": False}
    assert c.delete(f"/api/me/knows/memory/facts/{edited['id']}").json() == {"status": "deleted", "note_removed": True}
    assert all(n["note_id"] != "study-time" for n in _facts(c)["memory"]["notes"])
    assert c.delete(f"/api/me/knows/memory/facts/{edited['id']}").status_code == 404

    r = c.put("/api/me/knows/memory/profile/communication_style", json={"text": "Short answers, with an example."})
    assert r.status_code == 200
    sec = next(s for s in _facts(c)["memory"]["profile"] if s["key"] == "communication_style")
    assert sec["text"] == "Short answers, with an example." and sec["source"] == "student" and sec["state"] == "CURRENT"
    c.put("/api/me/knows/memory/profile/communication_style", json={"text": None})
    sec = next(s for s in _facts(c)["memory"]["profile"] if s["key"] == "communication_style")
    assert sec["is_default"] and sec["state"] == "UNKNOWN"


def test_goal_change_is_only_a_preview_until_accepted(student: dict[str, Any]) -> None:
    c, uid = student["client"], student["id"]
    with _db() as db:
        before = engine.settings_row(db, uid)["hard_date"]
    new = (before + timedelta(days=30)).isoformat()
    r = c.post("/api/me/knows/propose", json={"tool": "change_deadline", "args": {"date": new}})
    assert r.status_code == 200, r.text
    p = r.json()
    assert p["status"] == "pending" and p["tool"] == "change_deadline"
    with _db() as db:
        assert engine.settings_row(db, uid)["hard_date"] == before  # nothing changed yet
    assert c.post(f"/api/me/proposals/{p['id']}", json={"accept": True}).status_code == 200
    goal = {f["key"]: f for f in _facts(c)["goal"]}
    assert goal["hard_date"]["value"] == new and goal["hard_date"]["source"] == "you_accepted"
    # a tool that is not a goal change is refused
    assert c.post("/api/me/knows/propose", json={"tool": "remove_track", "args": {}}).status_code == 422


def test_another_students_ids_are_404(student: dict[str, Any]) -> None:
    _seed_memory(student["id"])
    note = next(n for n in _facts(student["client"])["memory"]["notes"] if n["note_id"] == "study-time")
    fact_id = note["facts"][0]["id"]
    from tests.test_plan_consent import _login
    from api import seedfiles
    from api.config import get_settings

    other = next(p for p in seedfiles.student_profiles() if p["email"] != student["email"])
    oc = _login(other["email"], get_settings().seed_student_password)
    assert oc.put(f"/api/me/knows/memory/facts/{fact_id}", json={"text": "hacked"}).status_code == 404
    assert oc.delete(f"/api/me/knows/memory/facts/{fact_id}").status_code == 404
    still = next(n for n in _facts(student["client"])["memory"]["notes"] if n["note_id"] == "study-time")
    assert any(f["id"] == fact_id for f in still["facts"])
    # a proposal made here is the student's own: another student can't decide it
    r = student["client"].post("/api/me/knows/propose", json={"tool": "claim_known", "args": {"topic_id": _facts(student["client"])["evidence"][0]["topics"][0]["topic_id"]}})
    if r.status_code == 200:
        assert oc.post(f"/api/me/proposals/{r.json()['id']}", json={"accept": True}).status_code == 404
