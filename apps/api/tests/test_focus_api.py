"""Focus on one topic now, through the card (tools.focus_topic). Needs the throwaway database."""

from __future__ import annotations

from typing import Any

from api import engine
from api.engine import kb
from api.roadmap.tracks import topics as domain_topics
from tests.test_domain_tracks_api import sde_student  # noqa: F401 - the fixture is used by name
from tests.test_plan_consent import _db, student  # noqa: F401 - the fixture is used by name

FOCUS = "system_design.design_walkthroughs"


def _propose(c: Any, topic: str) -> Any:
    return c.post("/api/me/knows/propose", json={"tool": "focus_topic", "args": {"topic_id": topic}})


def _focus(uid: int) -> Any:
    with _db() as db:
        return engine.settings_row(db, uid)["focus"]


def test_focus_then_stop(student: dict[str, Any]) -> None:
    c, uid = student["client"], student["id"]
    with _db() as db:
        engine.update_settings(db, uid, focus=None)  # the seeded student may keep one from an earlier run
    assert _propose(c, "").status_code == 409  # nothing to stop yet
    card = _propose(c, FOCUS)
    assert card.status_code == 200, card.text
    assert card.json()["status"] == "pending" and card.json()["label"] == f"Focus on {kb().topics[FOCUS].name} now"
    assert any(ch["change"] == "focused" and ch["reason"].startswith("moved earlier: you chose to focus") for ch in card.json()["changes"]), card.json()["changes"][:3]
    assert _focus(uid) is None  # nothing changes until it is accepted
    assert c.post(f"/api/me/proposals/{card.json()['id']}", json={"accept": True}).status_code == 200
    assert _focus(uid)["topic_id"] == FOCUS
    with _db() as db:
        plan = engine.current_plan(db, uid)["plan"]
    assert plan["focus"]["topic_id"] == FOCUS and not plan["focus"]["done"]
    assert c.get("/api/me/plan/map").json()["focus"] == {"topic_id": FOCUS, "name": kb().topics[FOCUS].name}
    again = _propose(c, FOCUS)
    assert again.status_code == 409 and "already the focus" in again.json()["detail"]

    stop = _propose(c, "")
    assert stop.status_code == 200 and stop.json()["label"].startswith("Stop focusing on")
    assert c.post(f"/api/me/proposals/{stop.json()['id']}", json={"accept": True}).status_code == 200
    assert _focus(uid) is None
    assert c.get("/api/me/plan/map").json()["focus"] is None


def test_a_fixed_goal_cant_focus_outside_itself(student: dict[str, Any]) -> None:
    with _db() as db:
        v = kb().variants[engine.settings_row(db, student["id"])["goal_variant_id"]]
    outside = next(t for t in sorted(kb().topics) if v.required(kb().topics[t]) is None)
    r = _propose(student["client"], outside)
    assert r.status_code == 409 and "isn't part of your goal" in r.json()["detail"]


def test_a_domain_goal_adds_the_topic_and_focuses_on_it(sde_student: dict[str, Any]) -> None:
    c, uid = sde_student["client"], sde_student["id"]
    with _db() as db:
        goal = engine.settings_row(db, uid)["goal_variant_id"]
    planned = domain_topics(kb(), goal)
    outside = next(t for t in sorted(kb().topics) if t not in planned and kb().in_domain(t, "sde"))
    card = _propose(c, outside)
    assert card.status_code == 200, card.text
    assert card.json()["label"] == f"Add {kb().topics[outside].name} and study it first"
    assert c.post(f"/api/me/proposals/{card.json()['id']}", json={"accept": True}).status_code == 200
    with _db() as db:
        s = engine.settings_row(db, uid)
    assert s["focus"]["topic_id"] == outside and s["goal_variant_id"] != goal


def test_the_focus_ends_when_the_topic_is_done(student: dict[str, Any]) -> None:
    c, uid = student["client"], student["id"]
    with _db() as db:
        engine.update_settings(db, uid, focus=None)  # the seeded student may keep one from an earlier run
    card = _propose(c, FOCUS)
    assert c.post(f"/api/me/proposals/{card.json()['id']}", json={"accept": True}).status_code == 200
    with _db() as db:
        plan = engine.current_plan(db, uid)["plan"]
        for mid, m in plan["modules"].items():
            if m.get("focus"):
                engine.add_event(db, uid, "finished", {"module_id": mid}, "student")
        engine.rebuild_and_save(db, uid, "test: the focus is done")
    assert _focus(uid) is None
