"""Domain tracks through the app (docs/roadmap/domain-roadmaps.md): add and remove a track with a preview card, the
refusal when a topic is still needed, resources on Today, and the reset of a student on an old goal (0030).
Needs the throwaway database (see conftest.py); skipped without it."""

from __future__ import annotations

import itertools
from collections.abc import Iterator
from datetime import date, timedelta
from typing import Any

import pytest

from api import engine
from api.config import get_settings
from api.engine import kb
from tests.test_plan_consent import _db, _login
from tests.seeded import plain_students

_students = itertools.count(3)


@pytest.fixture
def sde_student(api_client: Any) -> Iterator[dict[str, Any]]:
    """A seeded student on Software engineering's Foundations, with a first roadmap."""
    profiles = plain_students()
    p = profiles[next(_students) % len(profiles)]
    with _db() as db:
        uid = db.execute("SELECT id FROM users WHERE email = %s", (p["email"],)).fetchone()["id"]
        for table in ("plans", "learner_events", "proposals", "dashboard_state"):
            db.execute(f"DELETE FROM {table} WHERE user_id = %s", (uid,))
        hard = engine.today_for(db, uid) + timedelta(days=300)
        engine.update_settings(db, uid, goal_variant_id="sde:foundations", goals=[], hard_date=hard, mode="full",
                               weekday_minutes=[180, 180, 180, 180, 180, 300, 300], include_semester=False, learning_formats=["sde_doc"])
        engine.save_plan(db, uid, engine.build(db, uid), "First roadmap (test)")
        db.execute("UPDATE users SET onboarded_at = now() WHERE id = %s", (uid,))
    yield {"id": uid, "client": _login(p["email"], get_settings().seed_student_password)}


def _planned_topics(uid: int) -> set[str]:
    with _db() as db:
        plan = engine.current_plan(db, uid)["plan"]
    return {kb().modules[m].topic_id for m in plan["modules"]}


def test_add_backend_then_take_it_out_again(sde_student: dict[str, Any]) -> None:
    c, uid = sde_student["client"], sde_student["id"]
    tracks = c.get("/api/me/tracks").json()
    assert tracks["domain"] == "sde" and [t["track_id"] for t in tracks["tracks"] if t["on"]] == ["foundations"]
    backend = next(t for t in tracks["tracks"] if t["track_id"] == "backend")
    assert backend["hours"] > 0 and not backend["on"]

    before = _planned_topics(uid)
    r = c.post("/api/me/tracks/preview", json={"op": "add_track", "ref": "backend"})
    assert r.status_code == 200, r.text
    card = r.json()
    assert card["status"] == "pending", card
    # nothing changes until the student accepts
    assert _planned_topics(uid) == before
    assert c.post(f"/api/me/proposals/{card['id']}", json={"accept": True}).status_code == 200
    after = _planned_topics(uid)
    assert before < after and any(t.endswith(".backend_apis_nodejs") for t in after)
    assert c.get("/api/me/tracks").json()["goal_id"] == "sde:foundations+backend"

    r = c.post("/api/me/tracks/preview", json={"op": "remove_track", "ref": "backend"})
    assert r.status_code == 200 and r.json()["status"] == "pending"
    c.post(f"/api/me/proposals/{r.json()['id']}", json={"accept": True})
    assert _planned_topics(uid) == before


def test_a_topic_another_one_needs_cant_be_taken_out(sde_student: dict[str, Any]) -> None:
    c = sde_student["client"]
    # SDE's own Python topic id, saved before it merged into the shared Python basics (docs/roadmap/shared-skills.md): the
    # old id still works, and the shared topic can't leave while SDE topics need it
    python = "sde_programming.python_core_programming"
    r = c.post("/api/me/tracks/preview", json={"op": "remove_topic", "ref": python})
    assert r.status_code == 409 and "it first" in r.json()["detail"]
    r = c.post("/api/me/tracks/preview", json={"op": "add_track", "ref": "nope"})
    assert r.status_code == 409 and "has no track" in r.json()["detail"]


def test_today_lists_every_resource_with_the_students_formats_first(sde_student: dict[str, Any]) -> None:
    c = sde_student["client"]
    today = c.get("/api/me/dashboard").json()
    learning = [a for a in today["activities"] + today["tomorrow_tasks"] if a["id"] in kb().modules]
    assert learning, "a Foundations roadmap has learning work today or tomorrow"
    for a in learning:
        res = a["resources"]
        assert len(res) == len(kb().resources.get(a["id"], [])), "nothing is hidden"
        flags = [r["preferred"] for r in res]
        assert flags == sorted(flags, reverse=True), "preferred formats come first"
    assert today["resource_prefs"]["formats"] == ["reading"]


def test_the_buddy_finds_where_to_learn_and_the_card_keeps_the_full_list(sde_student: dict[str, Any]) -> None:
    import json

    from api import chat, tools

    uid = sde_student["id"]
    with _db() as db:
        now = tools.find_resources(db, uid)  # empty ref: the module the student is on
        assert now["card"]["resources"] and now["count"] == len(now["card"]["resources"])
        assert len(now["top"]) <= 4
        by_name = tools.find_resources(db, uid, "python classes inheritance")
        assert "classes" in (by_name["card"]["subtitle"] + by_name["title"]).lower()
        topic = next(t for t in kb().topics if t.startswith("sde_") or kb().topic_domain.get(t) == "sde")
        whole = tools.find_resources(db, uid, topic)
        keys = [(r["name"], r["section"]) for r in whole["card"]["resources"]]
        assert len(keys) == len(set(keys)), "a topic lists each resource once"
        with pytest.raises(tools.ToolError):
            tools.find_resources(db, uid, "zzqqxx")
        # the model reads the short version; the page gets the whole card
        cards: list[dict[str, Any]] = []
        out = json.loads(chat.run_tool(db, uid, "find_resources", "{}", None, [], cards))
        assert "card" not in out and len(cards) == 1 and cards[0]["resources"]
        # source notes never reach the student
        assert not any(r["section"].startswith("(") for c in cards for r in c["resources"])


def test_a_student_on_an_old_goal_goes_back_to_choosing_a_domain(api_client: Any) -> None:
    """What migration 0030 does, run again on one student put on an old goal."""
    p = plain_students()[0]
    with _db() as db:
        uid = db.execute("SELECT id FROM users WHERE email = %s", (p["email"],)).fetchone()["id"]
        engine.update_settings(db, uid, goal_variant_id="sde_entry_level")
        db.execute("UPDATE users SET onboarded_at = now() WHERE id = %s", (uid,))
        engine.add_event(db, uid, "finished", {"module_id": "programming.old.module"}, "student")
        engine.add_event(db, uid, "course_block", {"block_id": "keep-me"}, "student")
        _run_0030(db)
        s = engine.settings_row(db, uid)
        assert s["goal_variant_id"] is None and s["onboarding_draft"]["screen"] == "goals"
        assert db.execute("SELECT onboarded_at FROM users WHERE id = %s", (uid,)).fetchone()["onboarded_at"] is None
        kinds = {r["type"] for r in db.execute("SELECT type FROM learner_events WHERE user_id = %s", (uid,)).fetchall()}
        assert "finished" not in kinds and "course_block" in kinds, "course self-study blocks are kept"


def _run_0030(db: Any) -> None:
    import importlib.util
    from pathlib import Path

    from api import migrate

    path = Path(migrate.__file__).parent / "migrations" / "versions" / "0030_domain_goals_reset.py"
    spec = importlib.util.spec_from_file_location("m0030", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    for stmt in _statements(mod):
        db.execute(stmt)


def _statements(mod: Any) -> list[str]:
    """The SQL the migration's upgrade runs, captured instead of sent through alembic."""
    out: list[str] = []

    class Op:
        @staticmethod
        def execute(sql: str) -> None:
            out.append(sql.replace("ON COMMIT DROP", ""))

    mod.op = Op
    mod.upgrade()
    out.append("DROP TABLE old_goal_users")
    return out


@pytest.mark.parametrize("kind", ["more_minutes", "later_date", "compress"])
def test_a_track_that_doesnt_fit_comes_with_ways_to_make_room(sde_student: dict[str, Any], kind: str) -> None:
    c, uid = sde_student["client"], sde_student["id"]
    # Backend is all must-haves, so only more time makes room for it; DSA's competitive programming is optional
    # (tracks.json), so compress makes room by trimming it
    track = "dsa" if kind == "compress" else "backend"
    with _db() as db:  # 2 h a day, and a date 18 days after Foundations ends: the track doesn't fit as it is
        engine.update_settings(db, uid, weekday_minutes=[120] * 7, mode="full")
        finish = date.fromisoformat(engine.build(db, uid)["summary"]["finish_date"])
        engine.update_settings(db, uid, hard_date=finish + timedelta(days=18))
        engine.save_plan(db, uid, engine.build(db, uid), "Tight date (test)")
    card = c.post("/api/me/tracks/preview", json={"op": "add_track", "ref": track}).json()
    assert card["status"] == "impossible", card
    alt = card["alternatives"]
    fits = alt["fit_options"]
    fit = {"more_minutes": {"kind": "more_minutes", "minutes": fits["more_minutes_per_day"]},
           "later_date": {"kind": "later_date", "date": fits["later_date"]},
           "compress": {"kind": "compress"}}[kind]
    if kind == "compress":
        assert (alt.get("compress") or {}).get("status") == "fits", alt.get("compress")
    if kind != "compress" and not fits[{"more_minutes": "more_minutes_per_day", "later_date": "later_date"}[kind]]:
        pytest.skip(f"no {kind} makes room here")
    r = c.post("/api/me/tracks/preview", json={"op": "add_track", "ref": track, "fit": fit})
    assert r.status_code == 200, r.text
    both = r.json()
    assert both["status"] == "pending", both  # one card: the track and what makes it fit
    assert c.get("/api/me/tracks").json()["goal_id"] == "sde:foundations"  # nothing changes before Apply
    assert c.post(f"/api/me/proposals/{both['id']}", json={"accept": True}).status_code == 200
    assert c.get("/api/me/tracks").json()["goal_id"] == f"sde:foundations+{track}"
    with _db() as db:
        s = engine.settings_row(db, uid)
    if kind == "more_minutes":
        assert list(s["weekday_minutes"]) == [120 + fits["more_minutes_per_day"]] * 7
    elif kind == "later_date":
        assert s["hard_date"].isoformat() == fits["later_date"]
    else:
        assert s["mode"] == "compress"


def test_switching_back_restores_the_tracks_and_mastery_outside_the_goal_stays_listed(sde_student: dict[str, Any]) -> None:
    """Zoya's case: AI-ML with tracks -> SDE -> back to AI-ML. The picker offers the bare base, but the tracks she
    had come back; and while a topic is outside the goal, its answers still show on the Mastery page."""
    from api import mastery, tools

    uid = sde_student["id"]
    rich = "aiml:foundations+nlp"
    nlp_topic = next(t for t in sorted(kb().variants[rich].only_topics) if t not in kb().variants["aiml:foundations"].only_topics)
    with _db() as db:
        engine.update_settings(db, uid, goal_variant_id=rich)
        engine.save_plan(db, uid, engine.build(db, uid), "AI-ML with NLP (test)")
        engine.update_settings(db, uid, goal_variant_id="sde:foundations")
        engine.save_plan(db, uid, engine.build(db, uid), "Back to SDE (test)")
        db.execute(
            "INSERT INTO attempts (user_id, question_id, kind, topic_id, context, correct) VALUES (%s, 'q-outside', 'mcq', %s, 'practice', true)",
            (uid, nlp_topic),
        )
        ov, label, _ = tools.overrides_for(db, uid, "change_goal", {"variant_id": "aiml:foundations"})
        assert ov["goal_variant_id"] == rich and "back" in label
        # a pick with tracks of its own is taken as it is
        ov, _, _ = tools.overrides_for(db, uid, "change_goal", {"variant_id": "aiml:foundations+data_science"})
        assert ov["goal_variant_id"] == "aiml:foundations+data_science"
        outside = mastery.mastery(db, uid)["outside_goal_topics"]
    assert nlp_topic in [t["topic_id"] for t in outside]
