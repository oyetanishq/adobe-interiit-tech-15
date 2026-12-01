"""Interest against evidence (strategy B3): any goal's gap from the same evidence, a reassessment checkpoint three
weeks after a bridge, and a goal check-in when the gap stays large after two new methods. No database."""

from datetime import date, timedelta

from api import proactive
from api.engine import kb
from api.mastery import goal_gap
from api.roadmap.state import build_state

from tests.test_evidence import T0, answers, profile

TREES = "dsa.trees_bst"


def test_every_goal_gap_comes_from_the_same_evidence() -> None:
    state = build_state(kb(), profile("sde_backend"), answers(TREES, "CCCCC"))
    gaps = {v: goal_gap(state, v) for v in kb().variants}
    for g in gaps.values():
        assert g["gap"] is None or 0 <= g["gap"] <= 1
        # only data structures has evidence: every other skill is unknown, never counted as zero
        assert "dsa" not in g["unknown_skills"]
    assert gaps["sde_backend"]["largest_gaps"] == [] or all(x["shown"] < 1 for x in gaps["sde_backend"]["largest_gaps"])


def test_no_evidence_means_no_gap_claimed() -> None:
    g = goal_gap(build_state(kb(), profile(), []), "sde_entry_level")
    assert g["gap"] is None and g["gap_band"] == "UNKNOWN"


def fake_mastery(state: str = "learning", gap: float = 0.6) -> dict:
    topic = {"topic_id": TREES, "name": "Trees", "state": state, "reason": "", "next_check": None}
    return {
        "goal": {"name": "Backend SDE"},
        "gap": gap,
        "gap_band": "LARGE" if gap >= 0.5 else "MODERATE",
        "skills": [{"skill_id": "dsa", "name": "DSA", "importance": "MUST", "status": "learning", "topics": [topic]}],
        "ready": {"ready": False},
    }


def patch(monkeypatch, pattern: str, methods: int = 0, **m) -> None:
    import api.mastery

    state = build_state(kb(), profile("sde_backend"), answers(TREES, pattern))
    state.topics[TREES].methods = methods
    monkeypatch.setattr(api.mastery, "mastery", lambda db, uid: fake_mastery(**m))
    monkeypatch.setattr(api.mastery, "student_state", lambda db, uid: state)
    monkeypatch.setattr(proactive, "_band", lambda db, uid, tool: "UNKNOWN")


def test_reassessment_three_weeks_after_the_bridge(monkeypatch) -> None:
    patch(monkeypatch, "WCW")  # weak on 4 Aug 2025: the prerequisite bridge goes in front
    assert proactive.goal_triggers(None, 1, T0.date() + timedelta(days=20)) == []  # type: ignore[arg-type]
    [c] = proactive.goal_triggers(None, 1, T0.date() + timedelta(days=21))  # type: ignore[arg-type]
    assert c.family == "reassess" and c.chips[0]["action"]["propose"]["args"] == {"topic_id": TREES, "count": 5}


def test_goal_check_in_only_when_the_gap_stays_large_after_two_methods(monkeypatch) -> None:
    day = date(2025, 8, 10)
    patch(monkeypatch, "CW", methods=1)
    assert [c.family for c in proactive.goal_triggers(None, 1, day)] == []  # type: ignore[arg-type]
    patch(monkeypatch, "CW", methods=2)
    [c] = proactive.goal_triggers(None, 1, day)  # type: ignore[arg-type]
    assert c.family == "rethink" and "compare_goals" in c.facts and "Your goal stays yours" in c.fallback
    assert {ch["id"] for ch in c.chips} == {"talk", "keep"}
    patch(monkeypatch, "CW", methods=2, gap=0.3)  # gap no longer large: no check-in
    assert proactive.goal_triggers(None, 1, day) == []  # type: ignore[arg-type]
