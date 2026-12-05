"""Career goals through the app (docs/roadmap/career-goals.md): the goal and its add-ons on GET /tracks, adding a track at a
depth and going deeper with a preview card, a track the goal already covers, switching goal while keeping the
add-ons, and the goal cards onboarding shows. Needs the throwaway database (see conftest.py); skipped without it."""

from __future__ import annotations

import itertools
from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest

from api import engine, tools
from api.config import get_settings
from api.engine import kb
from api.roadmap import tracks as T
from tests.seeded import plain_students
from tests.test_plan_consent import _db, _login

_students = itertools.count(7)
DS = "aiml:@data_scientist"


@pytest.fixture
def ds_student(api_client: Any) -> Iterator[dict[str, Any]]:
    """A seeded student on the Data scientist goal, with a first roadmap."""
    profiles = plain_students()
    p = profiles[next(_students) % len(profiles)]
    with _db() as db:
        uid = db.execute("SELECT id FROM users WHERE email = %s", (p["email"],)).fetchone()["id"]
        for table in ("plans", "learner_events", "proposals", "dashboard_state"):
            db.execute(f"DELETE FROM {table} WHERE user_id = %s", (uid,))
        hard = engine.today_for(db, uid) + timedelta(days=400)
        engine.update_settings(db, uid, goal_variant_id=DS, goals=[], hard_date=hard, mode="full",
                               weekday_minutes=[180, 180, 180, 180, 180, 300, 300], include_semester=False)
        engine.save_plan(db, uid, engine.build(db, uid), "First roadmap (test)")
        db.execute("UPDATE users SET onboarded_at = now() WHERE id = %s", (uid,))
    yield {"id": uid, "client": _login(p["email"], get_settings().seed_student_password)}


def _goal(uid: int) -> str:
    with _db() as db:
        return engine.settings_row(db, uid)["goal_variant_id"]


def _accept(c: Any, body: dict[str, Any]) -> dict[str, Any]:
    r = c.post("/api/me/tracks/preview", json=body)
    assert r.status_code == 200, r.text
    card = r.json()
    assert card["status"] == "pending", card
    assert c.post(f"/api/me/proposals/{card['id']}", json={"accept": True}).status_code == 200
    return card


def test_the_tracks_view_shows_the_goal_its_evidence_and_the_addons(ds_student: dict[str, Any]) -> None:
    v = ds_student["client"].get("/api/me/tracks").json()
    assert v["kind"] == "goal" and v["goal"]["name"] == "Data scientist" and v["name"] == "Data scientist"
    assert all(t["importance"] in ("MUST", "SHOULD", "COULD") for t in v["goal"]["topics"])
    assert any(t["why"] and t["source"].startswith("http") for t in v["goal"]["topics"])
    assert [g["current"] for g in v["goals"] if g["variant_id"] == DS] == [True]
    assert v["goals"][-1]["kind"] == "basics"
    by = {t["track_id"]: t for t in v["tracks"]}
    assert by["data_science"]["covered"] == "full"
    suggested = [t["track_id"] for t in v["tracks"] if t["suggested"]]
    assert suggested == v["goal"]["suggested_tracks"] and [t["track_id"] for t in v["tracks"]][: len(suggested)] == suggested
    nlp = by["nlp"]
    assert not nlp["on"] and [o["depth"] for o in nlp["options"]] == [1, 3]
    assert nlp["options"][0]["hours"] < nlp["options"][-1]["hours"]


def test_add_a_track_at_basics_then_go_deeper_then_take_it_out(ds_student: dict[str, Any]) -> None:
    c, uid = ds_student["client"], ds_student["id"]
    card = _accept(c, {"op": "add_track", "ref": "nlp", "depth": "basics"})
    assert "(basics)" in card["label"]
    assert _goal(uid) == "aiml:@data_scientist+nlp@1"
    nlp = next(t for t in c.get("/api/me/tracks").json()["tracks"] if t["track_id"] == "nlp")
    assert nlp["on"] and nlp["depth_label"] == "Basics"

    r = c.post("/api/me/tracks/preview", json={"op": "add_track", "ref": "nlp", "depth": "basics"})
    assert r.status_code == 409 and "already in the roadmap at Basics" in r.json()["detail"]
    card = _accept(c, {"op": "add_track", "ref": "nlp", "depth": "full"})
    assert card["label"].startswith("Go deeper in")
    assert _goal(uid) == "aiml:@data_scientist+nlp"

    _accept(c, {"op": "remove_track", "ref": "nlp"})
    assert _goal(uid) == DS


def test_a_track_the_goal_covers_in_full_is_refused(ds_student: dict[str, Any]) -> None:
    r = ds_student["client"].post("/api/me/tracks/preview", json={"op": "add_track", "ref": "data_science"})
    assert r.status_code == 409 and "already covers all of" in r.json()["detail"]


def _uncovered(goals: list[str]) -> str:
    """A track that, at Basics, none of these goals covers in full (so it stays an add-on on each)."""
    k = kb()
    return next(t for t in k.domains["aiml"].tracks if all(T.make_id(k, "aiml", [f"{t}@1"], goal=g) != T.make_id(k, "aiml", [], goal=g) for g in goals))


def test_switching_goal_keeps_the_addons(ds_student: dict[str, Any]) -> None:
    c, uid = ds_student["client"], ds_student["id"]
    track = _uncovered(["data_scientist", "research_ms"])
    _accept(c, {"op": "add_track", "ref": track, "depth": "basics"})
    target = T.make_id(kb(), "aiml", [], goal="research_ms")
    card = _accept(c, {"op": "set_goal", "ref": target})
    assert _goal(uid) == T.make_id(kb(), "aiml", [f"{track}@1"], goal="research_ms")
    assert card["label"].startswith("Switch goal to AI/ML research preparation, keeping")
    # and back to Just the basics: the add-ons stay, on top of Foundations
    _accept(c, {"op": "set_goal", "ref": "aiml:foundations"})
    assert _goal(uid) == T.make_id(kb(), "aiml", [f"{track}@1"])
    r = c.post("/api/me/tracks/preview", json={"op": "set_goal", "ref": "aiml:foundations"})
    assert r.status_code == 409


def test_an_addon_the_new_goal_covers_drops_out_on_a_switch(ds_student: dict[str, Any]) -> None:
    c, uid = ds_student["client"], ds_student["id"]
    _accept(c, {"op": "add_track", "ref": "rl", "depth": "basics"})
    _accept(c, {"op": "set_goal", "ref": T.make_id(kb(), "aiml", [], goal="research_ms")})
    assert _goal(uid) == "aiml:@research_ms", "Research preparation covers all of RL"


def test_the_buddy_adds_a_track_at_a_depth_and_lists_the_goals(ds_student: dict[str, Any]) -> None:
    uid = ds_student["id"]
    with _db() as db:
        out = tools.propose(db, uid, "add_track", {"track_id": "vision", "depth": "basics"})
        assert out["status"] == "pending" and "(basics)" in out["label"], out
        with pytest.raises(tools.ToolError, match="basics, working or full"):
            tools.propose(db, uid, "add_track", {"track_id": "vision", "depth": "deep"})
        goals = tools.list_goals(db, uid)
    mine = [g for g in goals if g.get("domain") == "AI & machine learning"]
    assert {g["kind"] for g in mine} == {"goal", "basics"} and any(g["variant_id"] == DS for g in mine)


def test_onboarding_offers_career_goals_and_the_basics(ds_student: dict[str, Any]) -> None:
    goals = ds_student["client"].get("/api/me/onboarding").json()["goals"]
    aiml = [g for g in goals if g.get("domain") == "aiml"]
    assert {g["kind"] for g in aiml} == {"goal", "basics"}
    ds = next(g for g in aiml if g["variant_id"] == DS)
    assert ds["goal_name"] == "Data scientist" and ds["description"] and ds["hours"] > 0 and ds["suggested_tracks"]
    r = ds_student["client"].put("/api/me/onboarding/settings", json={"goal_variant_id": T.make_id(kb(), "aiml", [f"{_uncovered(['research_ms'])}@1"], goal="research_ms")})
    assert r.status_code == 200
