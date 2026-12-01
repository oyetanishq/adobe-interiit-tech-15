"""Several goals at once (strategy B15, handoff F-035 and F-064).

Pure tests run the engine on the seed files with a made-up student; the last ones need the throwaway database
(see conftest.py) and are skipped without it.
"""

from __future__ import annotations

import math
from datetime import date, timedelta
from typing import Any

import pytest

from api import engine, interest, tools
from api.engine import kb
from api.roadmap.build import build_plan
from api.roadmap.goals import BLOCK_MINUTES, Lane, allot, check_goals
from api.roadmap.kb import KBError
from api.roadmap.verify import verify
from tests.test_evidence import TODAY, profile
from tests.test_plan_consent import _db, student  # noqa: F401 - the fixture is used by name


def two_goals(share: float = 0.4, other_date: str = "2026-03-31", primary_date: str = "2026-06-30") -> dict:
    p = profile()
    p["goal"]["hard_date"] = primary_date
    p["goals"] = [{"variant_id": "sde_backend", "hard_date": other_date, "rank": 1, "share": share}]
    return p


# ---------------------------------------------------------------- capacity split


def test_goal_minutes_split_by_share_over_a_week() -> None:
    lanes = [Lane("a", date(2026, 1, 31), 0, 0.7, True), Lane("b", date(2026, 1, 31), 1, 0.3, False)]
    days = [(date(2026, 1, 5) + timedelta(days=i), m) for i, m in enumerate([120, 120, 120, 120, 120, 240, 240] * 2)]
    caps = allot(days, lanes, 30)
    assert all(sum(c) == m for c, (_, m) in zip(caps, days, strict=True)), "every goal minute goes to some goal"
    total = sum(m for _, m in days)
    other = sum(c[1] for c in caps)
    assert abs(other - 0.3 * total) <= BLOCK_MINUTES, (other, total)
    assert all(m == 0 or m >= 30 for c in caps for m in c), "no sliver too short to study in"


def test_after_an_other_goals_date_its_share_returns_to_the_primary() -> None:
    lanes = [Lane("b", date(2026, 1, 6), 1, 0.5, False), Lane("a", date(2026, 1, 31), 0, 0.5, True)]
    caps = allot([(date(2026, 1, 5) + timedelta(days=i), 120) for i in range(6)], lanes, 30)
    assert [c[0] for c in caps[2:]] == [0, 0, 0, 0]
    assert [c[1] for c in caps[2:]] == [120, 120, 120, 120]


def test_shares_must_leave_the_primary_at_least_a_fifth() -> None:
    p = profile()
    p["goals"] = [
        {"variant_id": "sde_backend", "hard_date": "2026-03-31", "rank": 1, "share": 0.5},
        {"variant_id": "chemical_core_graduate_trainee", "hard_date": "2026-03-31", "rank": 2, "share": 0.35},
    ]
    with pytest.raises(KBError, match="at most 0.8"):
        check_goals(kb(), p)
    p["goals"][1]["share"] = 0.3
    check_goals(kb(), p)
    p["goals"][1]["variant_id"] = "sde_entry_level"
    with pytest.raises(KBError, match="already the primary"):
        check_goals(kb(), p)


# ---------------------------------------------------------------- the plan


def test_no_other_goals_gives_the_same_plan() -> None:
    before = build_plan(kb(), profile(), [], TODAY)
    p = profile()
    p["goals"] = []
    after = build_plan(kb(), p, [], TODAY)
    assert after == before and after["fingerprint"] == before["fingerprint"]
    assert "goals" not in after and all("goal" not in e for d in after["days"] for e in d["entries"])


def test_a_module_two_goals_need_is_planned_once() -> None:
    single = build_plan(kb(), profile(), [], TODAY)
    backend = build_plan(kb(), profile("sde_backend"), [], TODAY)
    plan = build_plan(kb(), two_goals(), [], TODAY)
    shared = [mid for mid, m in plan["modules"].items() if set(m["goals"]) == {"sde_backend", "sde_entry_level"}]
    assert shared, "the two SDE goals share skills"
    assert len(plan["modules"]) < len(single["modules"]) + len(backend["modules"])
    placed: dict[str, int] = {}
    for d in plan["days"]:
        for e in d["entries"]:
            if e.get("module_id"):
                placed[e["module_id"]] = placed.get(e["module_id"], 0) + e["minutes"]
    for mid in shared:
        assert placed[mid] == plan["modules"][mid]["minutes"], "placed once, in full"


def test_several_goals_plan_passes_the_verifier_and_is_deterministic() -> None:
    p = two_goals()
    plan = build_plan(kb(), p, [], TODAY)
    assert plan["status"] == "fits", plan["goals"]
    assert verify(kb(), p, [], plan) == []
    assert build_plan(kb(), p, [], TODAY) == plan
    assert [g["variant_id"] for g in plan["goals"]] == ["sde_entry_level", "sde_backend"]
    assert {g["status"] for g in plan["goals"]} == {"fits"}
    by = {g["variant_id"]: g for g in plan["goals"]}
    assert by["sde_backend"]["finish_date"] <= "2026-03-31"


def test_the_earlier_goal_gets_shared_work_first() -> None:
    """Deadlines reorder work within a share: the shared modules sit in the lane of the goal due first."""
    plan = build_plan(kb(), two_goals(), [], TODAY)
    lanes = {m["lane"] for m in plan["modules"].values() if len(m["goals"]) > 1}
    assert lanes == {"sde_backend"}, "the other goal is due before the primary, so it carries the shared work"
    same_date = build_plan(kb(), two_goals(other_date="2026-06-30"), [], TODAY)
    assert {m["lane"] for m in same_date["modules"].values() if len(m["goals"]) > 1} == {"sde_entry_level"}, "a tie goes to the primary"


def test_verify_catches_a_goal_whose_must_work_misses_its_own_date() -> None:
    plan = build_plan(kb(), two_goals(), [], TODAY)
    earlier = two_goals(other_date="2025-10-15")
    problems = verify(kb(), earlier, [], plan)
    assert any("after the goal's date 2025-10-15" in p for p in problems), problems[:5]


def test_compress_with_several_goals_is_checked_too() -> None:
    p = two_goals(share=0.2)
    plan = build_plan(kb(), p, [], TODAY, mode="compress")
    assert verify(kb(), p, [], plan) == []
    assert build_plan(kb(), p, [], TODAY, mode="compress") == plan


# ---------------------------------------------------------------- interest strength (F-064)


def ev(vid: str, kind: str, at: date) -> dict[str, Any]:
    return {"variant_id": vid, "kind": kind, "at": at.isoformat()}


def test_interest_strength_arithmetic_and_bands() -> None:
    today = date(2026, 12, 1)
    out = interest.strengths(["a", "b"], "a", [ev("a", "ranked_top", today), ev("b", "ranked_other", today)], today)
    pi = {g["variant_id"]: g for g in out["goals"]}
    assert pi["a"]["pi"] == pytest.approx(4 / 6, abs=1e-3) and pi["a"]["band"] == "PRIMARY"
    assert pi["b"]["pi"] == pytest.approx(2 / 6, abs=1e-3) and pi["b"]["band"] == "EXPLORING"
    assert out["leader"] is None

    # 60 days old: weight times 1/e
    old = interest.strengths(["a"], "a", [ev("a", "ranked_top", today - timedelta(days=60))], today)
    assert old["goals"][0]["a"] == pytest.approx(3 / math.e, abs=1e-3)

    # exploration counts once a day per goal, and a goal never ranked still joins K
    seen = interest.strengths(["a"], "a", [ev("c", "explore", today), ev("c", "explore", today), ev("c", "explore", today - timedelta(days=1))], today)
    c = next(g for g in seen["goals"] if g["variant_id"] == "c")
    assert seen["K"] == 2 and c["a"] == pytest.approx(0.2 + 0.2 * math.exp(-1 / 60), abs=1e-3) and not c["active"]


def test_primary_only_when_confirmed_and_never_switched() -> None:
    today = date(2026, 12, 1)
    # no events, three goals: a third each, so not even the primary is PRIMARY
    flat = interest.strengths(["a", "b", "c"], "a", [], today)
    assert {g["band"] for g in flat["goals"]} == {"EXPLORING"}
    # another goal leads: it is named, but stays EXPLORING until a change of goal is accepted
    leads = interest.strengths(["a", "b"], "a", [ev("b", "ranked_top", today), ev("b", "ranked_top", today)], today)
    by = {g["variant_id"]: g for g in leads["goals"]}
    assert leads["leader"] == "b" and by["b"]["band"] == "EXPLORING" and by["a"]["band"] == "EXPLORING"
    assert interest.strengths(["a", "b"], "a", [ev("b", "ranked_top", today)], today) == interest.strengths(["a", "b"], "a", [ev("b", "ranked_top", today)], today)


# ---------------------------------------------------------------- consent (database)


@pytest.fixture
def goal_student(student: dict[str, Any]) -> Any:  # noqa: F811 - the fixture from test_plan_consent
    yield student
    with _db() as db:  # the seeded students are shared between tests: leave this one with one goal
        engine.update_settings(db, student["id"], goals=[])
        db.execute("DELETE FROM learner_events WHERE user_id = %s AND type = 'interest'", (student["id"],))


def test_set_goals_is_a_preview_until_accepted(goal_student: dict[str, Any]) -> None:
    uid = goal_student["id"]
    with _db() as db:
        out = tools.propose(db, uid, "set_goals", {"goals": [{"variant_id": "sde_backend", "share": 0.3}]})
        assert out["status"] == "pending", out
        assert engine.settings_row(db, uid)["goals"] == []
        version = engine.current_plan(db, uid)["version"]
    r = goal_student["client"].post(f"/api/me/proposals/{out['proposal_id']}", json={"accept": True})
    assert r.status_code == 200, r.text
    with _db() as db:
        goals = engine.settings_row(db, uid)["goals"]
        assert [(g["variant_id"], g["rank"], g["share"]) for g in goals] == [("sde_backend", 1, 0.3)]
        cur = engine.current_plan(db, uid)
        assert cur["version"] == version + 1 and [g["variant_id"] for g in cur["plan"]["goals"]] == ["sde_entry_level", "sde_backend"]
        strength = interest.for_user(db, uid)
    by = {g["variant_id"]: g for g in strength["goals"]}
    assert by["sde_entry_level"]["band"] == "PRIMARY" and by["sde_entry_level"]["pi"] == pytest.approx(4 / 6, abs=1e-3)
    assert by["sde_backend"]["band"] == "EXPLORING"

    view = goal_student["client"].get("/api/me/mastery/goals").json()
    assert [g["variant_id"] for g in view["goals"]] == ["sde_entry_level", "sde_backend"]
    assert view["goals"][1]["plan"]["status"] == "fits" and view["goals"][1]["interest"]["band"] == "EXPLORING"
    knows = {f["key"]: f for f in goal_student["client"].get("/api/me/knows").json()["goal"]}
    assert knows["goals"]["value"][0]["variant_id"] == "sde_backend" and knows["goals"]["source"] == "you_accepted"


def test_set_goals_from_what_kibo_knows_and_bad_shares(goal_student: dict[str, Any]) -> None:
    c = goal_student["client"]
    r = c.post("/api/me/knows/propose", json={"tool": "set_goals", "args": {"goals": [{"variant_id": "sde_backend", "share": 0.9}]}})
    assert r.status_code == 409
    r = c.post("/api/me/knows/propose", json={"tool": "set_goals", "args": {"goals": [{"variant_id": "chemical_core_graduate_trainee", "share": 0.2}]}})
    assert r.status_code == 200 and r.json()["status"] in ("pending", "impossible")
    with _db() as db:
        assert engine.settings_row(db, goal_student["id"])["goals"] == []


def test_exploration_counts_once_a_day(goal_student: dict[str, Any]) -> None:
    c = goal_student["client"]
    assert c.post("/api/me/goals/sde_backend/explore", json={"what": "comparison"}).json() == {"counted": True}
    assert c.post("/api/me/goals/sde_backend/explore", json={"what": "opportunities"}).json() == {"counted": False}
    assert c.post("/api/me/goals/nope/explore", json={"what": "comparison"}).status_code == 404
    with _db() as db:
        s = interest.for_user(db, goal_student["id"])
        assert engine.settings_row(db, goal_student["id"])["goal_variant_id"] == "sde_entry_level", "a look never changes the goal"
    assert any(g["variant_id"] == "sde_backend" and not g["active"] for g in s["goals"])
