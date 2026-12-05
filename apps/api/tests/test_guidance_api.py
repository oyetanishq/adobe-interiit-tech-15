"""Guidance-only goals through the app (docs/guidance-goals/README.md): onboarding with a guided goal alone (no
roadmap), the Goal page's data, the pages that used to need a roadmap goal (calendar, acads), refusing to remove the
only goal, the buddy's tools, and exam pauses offered only beside a roadmap. Needs the throwaway database (see
conftest.py); skipped without it. The app runs on tests/fixtures/old-catalogue, whose guidance/ is a copy of the real
one."""

from __future__ import annotations

import itertools
from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest

from api import engine, tools
from api.config import get_settings
from tests.seeded import plain_students
from tests.test_plan_consent import _db, _login

_students = itertools.count(3)
UPSC = "guide:upsc_cse"


def _fresh(onboarded: bool = False) -> tuple[int, str]:
    """A seeded student with no goal, no roadmap and no guided goal."""
    profiles = plain_students()
    p = profiles[next(_students) % len(profiles)]
    with _db() as db:
        uid = db.execute("SELECT id FROM users WHERE email = %s", (p["email"],)).fetchone()["id"]
        for table in ("plans", "learner_events", "proposals", "dashboard_state"):
            db.execute(f"DELETE FROM {table} WHERE user_id = %s", (uid,))
        engine.update_settings(db, uid, goal_variant_id=None, guidance_goal=None, goals=[], breaks=[])
        db.execute(f"UPDATE users SET onboarded_at = {'now()' if onboarded else 'NULL'} WHERE id = %s", (uid,))
    return uid, p["email"]


@pytest.fixture
def newcomer(api_client: Any) -> Iterator[dict[str, Any]]:
    uid, email = _fresh()
    yield {"id": uid, "client": _login(email, get_settings().seed_student_password)}


@pytest.fixture
def guided_only(api_client: Any) -> Iterator[dict[str, Any]]:
    """An onboarded student whose only goal is UPSC."""
    uid, email = _fresh(onboarded=True)
    with _db() as db:
        engine.update_settings(db, uid, guidance_goal=UPSC)
    yield {"id": uid, "client": _login(email, get_settings().seed_student_password)}


def test_onboarding_with_a_guided_goal_alone_builds_no_roadmap(newcomer: dict[str, Any]) -> None:
    c = newcomer["client"]
    state = c.get("/api/me/onboarding").json()
    assert [g["goal_id"] for g in state["guidance_goals"]] == ["guide:upsc_cse", "guide:startup", "guide:higher_studies", "guide:mba_cat"]
    assert all(g["cannot_verify"] for g in state["guidance_goals"])

    # a guided id is not a roadmap goal, and an unknown guided id is refused
    assert c.put("/api/me/onboarding/settings", json={"goal_variant_id": UPSC}).status_code == 422
    assert c.put("/api/me/onboarding/settings", json={"guidance_goal": "guide:astronaut"}).status_code == 422

    r = c.put("/api/me/onboarding/settings", json={"guidance_goal": UPSC, "goal_variant_id": "", "screen": "guidance-detail"})
    assert r.status_code == 200, r.text
    done = c.post("/api/me/onboarding/finish").json()
    assert done == {"summary": None, "guidance_only": True, "guidance_goal": UPSC}
    with _db() as db:
        assert engine.current_plan(db, newcomer["id"]) is None
        assert db.execute("SELECT onboarded_at IS NOT NULL AS ok FROM users WHERE id = %s", (newcomer["id"],)).fetchone()["ok"]


def test_the_goal_page_says_what_it_cannot_check_and_shows_official_dates(guided_only: dict[str, Any]) -> None:
    v = guided_only["client"].get("/api/me/guidance").json()
    assert v["goal_id"] == UPSC and v["is_mine"] and not v["has_roadmap"] and v["tracked_goal"] is None
    assert v["cannot_verify"] and v["coverage"]["areas"] >= 10 and 0 < v["coverage"]["measured"] < v["coverage"]["areas"]
    statuses = {m["id"]: (m["official_status"], m["can_assert"]) for m in v["milestones"]}
    assert statuses["upsc_cse_2027_prelims"] == ("VERIFIED", True)
    assert statuses["upsc_cse_2027_interview"] == ("HEURISTIC", False)
    assert v["exam_breaks"] == []  # no roadmap to pause
    assert {c["status"] for c in v["courses"]} <= {"done", "chosen", "open", "planned", "closed", "backlog", "past", "minor", "unverified", "unknown"}
    assert any(r["url"].startswith("https://www.upsc.gov.in/") for r in v["resources"])
    assert any(s["resources"] for s in v["skills"])


def test_pages_that_needed_a_roadmap_goal_work_without_one(guided_only: dict[str, Any]) -> None:
    c = guided_only["client"]
    for path in ("/api/me/calendar", "/api/me/acads", "/api/me/acads/planning"):
        r = c.get(path)
        assert r.status_code == 200, (path, r.text)


def test_the_only_goal_cannot_be_removed_but_can_be_swapped(guided_only: dict[str, Any]) -> None:
    c = guided_only["client"]
    assert c.put("/api/me/guidance", json={"goal_id": None}).status_code == 409
    assert c.put("/api/me/guidance", json={"goal_id": "guide:nope"}).status_code == 422
    r = c.put("/api/me/guidance", json={"goal_id": "guide:mba_cat"})
    assert r.status_code == 200 and r.json()["goal_id"] == "guide:mba_cat"
    assert c.get("/api/me/guidance").json()["goal_id"] == "guide:mba_cat"
    # any guided goal can be previewed; an unknown one is a 404
    assert c.get(f"/api/me/guidance/goals/{UPSC}").json()["is_mine"] is False
    assert c.get("/api/me/guidance/goals/guide:nope").status_code == 404


def test_the_buddy_reads_the_goal_and_says_when_it_has_none(guided_only: dict[str, Any]) -> None:
    uid = guided_only["id"]
    with _db() as db:
        mine = tools.get_guidance(db, uid)
        assert mine["is_their_goal"] and mine["cannot_verify"] and not mine["has_roadmap"]
        assert mine["exam_breaks_to_offer"] == [] and "never say the student is ready" in mine["instruction"]
        other = tools.get_guidance(db, uid, "MBA")
        assert other["goal"] != mine["goal"] and not other["is_their_goal"]
        unknown = tools.get_guidance(db, uid, "astronaut")
        assert unknown["found"] is False and "ONE question" in unknown["instruction"]
        assert any(g.get("kind") == "guidance" for g in tools.list_goals(db, uid))
        with pytest.raises(tools.ToolError, match="guided goal"):
            tools.propose(db, uid, "add_break", {"from": "2025-09-01", "to": "2025-09-03", "reason": "x"})


def test_beside_a_roadmap_the_exams_are_offered_as_pauses(api_client: Any) -> None:
    uid, email = _fresh(onboarded=True)
    with _db() as db:
        hard = engine.today_for(db, uid) + timedelta(days=400)
        engine.update_settings(db, uid, goal_variant_id="aiml:@data_scientist", guidance_goal=UPSC, hard_date=hard, mode="full",
                               weekday_minutes=[180, 180, 180, 180, 180, 300, 300], include_semester=False)
        engine.save_plan(db, uid, engine.build(db, uid), "First roadmap (test)")
    c = _login(email, get_settings().seed_student_password)
    v = c.get("/api/me/guidance").json()
    assert v["has_roadmap"] and v["tracked_goal"] == "Data scientist"
    assert [(b["from"], b["to"]) for b in v["exam_breaks"]] == [("2027-05-23", "2027-05-23"), ("2027-08-20", "2027-08-29")]
    # with a roadmap goal beside it, the guided goal can be removed
    assert c.put("/api/me/guidance", json={"goal_id": None}).json() == {"goal_id": None, "name": None}
