"""Mastery maths against the FORK P0 handoff's numerical QA vectors, and the rules for a skill."""

from datetime import datetime, timedelta

import pytest

from api.engine import kb
from api.mastery import band, bkt, gap_band, skill_rules, smoothed
from api.roadmap.evidence import TopicState, add_answer
from api.roadmap.state import State

T0 = datetime(2025, 8, 4, 10, 0)


def topic(pattern: str, start: datetime = T0, kind: str = "mcq") -> TopicState:
    ts = TopicState("t")
    for i, c in enumerate(pattern):
        add_answer(ts, start + timedelta(minutes=i), c == "C", kind)
    return ts


def test_bkt_matches_handoff_f005():
    # p=.20, one correct answer -> .5765 (P0 Numerical QA, F-005), at the handoff's guess rate of .20.
    # Multiple-choice answers use .25 here: docs/personalisation/README.md, "The mastery bar, tested".
    assert bkt(0.20, True, 0.20) == pytest.approx(0.576470588, abs=1e-9)


def test_bkt_wrong_answer_lowers_the_estimate():
    assert bkt(0.6, False) < 0.6


def test_bands_follow_the_topic_state():
    assert band(None) == "UNKNOWN"
    assert band(topic("CCCC")) == "READY"
    assert band(topic("CCC")) == "DEVELOPING"  # 0.948: one more correct answer to go
    assert band(topic("WWW")) == "LOW"
    assert band(topic("W")) == "DEVELOPING"  # one answer is too few to call a topic low
    provisional = TopicState("t", status="provisional", basis="grade")
    assert band(provisional) == "PROVISIONAL"


def test_gap_bands_follow_f065():
    assert gap_band(0.28) == "MODERATE"
    assert gap_band(0.5) == "LARGE"
    assert gap_band(0.1) == "SMALL"
    assert gap_band(None) == "UNKNOWN"


def test_smoothed_rate_needs_more_than_one_answer():
    assert smoothed(1, 1) == pytest.approx(2 / 3)
    assert smoothed(3, 3) == 0.8
    assert smoothed(4, 5) == pytest.approx(5 / 7)
    assert smoothed(3, 4) == pytest.approx(4 / 6)


# ---------------------------------------------------------------- the four rules of a skill


def rows(skill: str, states: dict[str, str]) -> list[dict]:
    return [{"topic_id": t, "state": s} for t, s in states.items() if kb().topics[t].skill_id == skill]


def rules(skill: str, state: State, states: dict[str, str], tasks: dict | None = None, quiz: dict | None = None) -> dict[str, bool | None]:
    return {r["id"]: r["pass"] for r in skill_rules(skill, rows(skill, states), state, tasks or {}, quiz)}


def test_a_skill_with_no_evidence_fails_coverage_and_is_missing_the_rest():
    topics = [t.topic_id for t in kb().topics.values() if t.skill_id == "dsa"]
    out = rules("dsa", State(), dict.fromkeys(topics, "unknown"))
    assert out["coverage"] is False
    assert out["retention"] is None and out["transfer"] is None  # missing evidence is not a fail


def test_a_skill_is_mastered_when_all_four_rules_pass():
    topics = [t.topic_id for t in kb().topics.values() if t.skill_id == "dsa"]
    state = State()
    for i, t in enumerate(topics):
        ts = topic("CCCC")
        if i < 3:  # three re-checks answered a week later, all correct
            add_answer(ts, ts.mastered_at + timedelta(days=8), True)
        state.topics[t] = ts
    for src in {e.src for e in kb().edges if e.dst in topics} - set(topics):
        state.topics[src] = TopicState(src, status="provisional", basis="inferred")
    tasks = {topics[0]: [True, True], topics[1]: [True, False]}  # 3 of 4 hands-on tasks at the first full submit
    out = rules("dsa", state, dict.fromkeys(topics, "mastered"), tasks)
    assert out == {"coverage": True, "prerequisites": True, "retention": True, "transfer": True}
    # 2 of 3 is not enough, and two re-checks are too few to judge
    assert rules("dsa", state, dict.fromkeys(topics, "mastered"), {topics[0]: [True, True, False]})["transfer"] is False
    state.topics[topics[2]] = topic("CCCC")
    assert rules("dsa", state, dict.fromkeys(topics, "mastered"), tasks)["retention"] is None


def test_a_skill_without_hands_on_tasks_uses_a_timed_quiz():
    skill = "discrete_maths"
    topics = [t.topic_id for t in kb().topics.values() if t.skill_id == skill]
    state = State()
    assert rules(skill, state, dict.fromkeys(topics, "mastered"))["transfer"] is None
    assert rules(skill, state, dict.fromkeys(topics, "mastered"), quiz={"passed": True, "score": 0.8})["transfer"] is True
    assert rules(skill, state, dict.fromkeys(topics, "mastered"), quiz={"passed": False, "score": 0.5})["transfer"] is False
