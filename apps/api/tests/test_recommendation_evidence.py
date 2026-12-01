"""The Dashboard's "Why this?" evidence (strategy B4): at most two facts, fresh evidence first, each with a
source and a place to see or correct it. No database."""

from api.engine import kb
from api.roadmap.state import build_state
from api.routes.dashboard import _evidence

from tests.test_evidence import answers, profile

TREES = "dsa.trees_bst"


def activity(cls: str = "MUST") -> dict:
    return {"topic_id": TREES, "class": cls, "kind": "goal"}


def test_fresh_evidence_comes_first_and_only_two_are_shown() -> None:
    state = build_state(kb(), profile(), answers(TREES, "WCW"))
    gap = {"name": "Trees", "result": {"correct": 1, "total": 2}}
    out = _evidence(activity(), {"weight": 0.86}, gap, "difficulty", state, "Backend SDE")
    assert [e["source"] for e in out] == ["Weekly learning check", "Your evening check-in"]
    assert all(e["href"] for e in out)


def test_counted_answers_then_the_goal_profile() -> None:
    state = build_state(kb(), profile(), answers(TREES, "WCW"))
    out = _evidence(activity(), {"weight": 0.86}, None, None, state, "Backend SDE")
    assert out[0]["source"] == "Your counted answers" and "1 of 3 counted answers correct" in out[0]["text"]
    assert out[1] == {"text": "MUST for Backend SDE, weight 0.86", "source": "Your goal's skill profile", "href": "/profile/knows#goal-goal"}


def test_a_topic_without_evidence_says_so() -> None:
    state = build_state(kb(), profile(), [])
    out = _evidence(activity("COULD"), {}, None, None, state, "Backend SDE")
    assert out == [{"text": "Not tested yet: the plan starts from the beginning of this topic", "source": "Skill check", "href": "/skill-check"}]
