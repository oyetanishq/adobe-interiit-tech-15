from datetime import timedelta

import pytest

from recmodel2.adapt import accept, adapt
from recmodel2.plan import build_plan
from recmodel2.sim import always, study
from recmodel2.verify import verify

from .conftest import TODAY, answers


def test_both_proposals_pass_the_check_after_right_and_wrong_answers(banked, profile):
    first = build_plan(banked, profile, [], TODAY)
    day = TODAY + timedelta(days=14)
    for answerer in (always(True), always(False)):
        events = study(banked, profile, first, day, answerer=answerer)
        result = adapt(banked, profile, events, day, first)
        for name in ("shift", "compress"):
            assert result[name]["offered"]
            assert verify(banked, profile, events, result[name]["plan"]) == [], name
        assert result["shift"]["plan"]["version"] == 2


def test_strong_and_weak_students_get_different_roadmaps_each_with_reasons(banked, profile):
    first = build_plan(banked, profile, [], TODAY)
    day = TODAY + timedelta(days=14)
    strong = adapt(banked, profile, study(banked, profile, first, day, answerer=always(True)), day, first)
    weak = adapt(banked, profile, study(banked, profile, first, day, answerer=always(False)), day, first)
    assert strong["shift"]["plan"]["fingerprint"] != weak["shift"]["plan"]["fingerprint"]
    assert {o["outcome"] for o in strong["outcomes"]} == {"mastered"}
    assert "weak" in {o["outcome"] for o in weak["outcomes"]}
    assert all(o["effect"] for o in strong["outcomes"] + weak["outcomes"])
    added = [c for c in weak["shift"]["plan"]["changes"] if c["change"] == "added"]
    assert added and all(c["reason"] for c in weak["shift"]["plan"]["changes"])
    assert any(c.get("quiz_id", "").startswith("practice:") for c in added)
    assert not any(c["change"] == "added" for c in strong["shift"]["plan"]["changes"])


def test_solver_roadmap_is_kept_only_when_it_really_moves_less(graph, profile):
    first = build_plan(graph, profile, [], TODAY)
    day = TODAY + timedelta(days=21)
    events = study(graph, profile, first, day, ratio=1.3, answerer=always(True))  # slower than planned: the pace changes
    solved = build_plan(graph, profile, events, day, prev=first, version=2)
    packed = build_plan(graph, profile, events, day, prev=first, version=2, use_solver=False)
    info = solved["solver"]
    assert [s["objective"] for s in info["stages"]] == ["least movement", "priority order"]
    assert info["used"] and info["proven"]
    assert info["movement"]["solver"] < info["movement"]["packed"]
    assert solved["summary"]["finish_date"] <= packed["summary"]["finish_date"]
    assert verify(graph, profile, events, solved) == []

    # on schedule, nothing needs to move: packing is kept and the roadmap says why
    day = TODAY + timedelta(days=14)
    events = study(graph, profile, first, day, answerer=always(True))
    calm = build_plan(graph, profile, events, day, prev=first, version=2)
    assert not calm["solver"]["used"] and "packing from today" in calm["solver"]["why_not"]
    assert calm["solver"]["movement"]["solver"] >= calm["solver"]["movement"]["packed"]
    assert calm["days"] == build_plan(graph, profile, events, day, prev=first, version=2, use_solver=False)["days"]


def test_a_skipped_quiz_is_reported_as_missed_and_placed_again(banked, profile):
    first = build_plan(banked, profile, [], TODAY)
    day = TODAY + timedelta(days=10)
    events = study(banked, profile, first, day, skip_quizzes=True)
    result = adapt(banked, profile, events, day, first)
    missed = [m["id"] for m in result["missed"]]
    assert "topic:programming.testing_debugging:L2" in missed
    assert "topic:programming.testing_debugging:L2" in result["shift"]["plan"]["quizzes"]
    assert verify(banked, profile, events, result["shift"]["plan"]) == []


def test_flagged_topic_gets_no_more_practice(banked, profile):
    first = build_plan(banked, profile, [], TODAY)
    events = answers("topic:dsa.hashing:L2", "dsa.hashing", 2, "00000", "2025-08-10")
    events += answers("practice:dsa.hashing:L2:1", "dsa.hashing", 2, "00000", "2025-08-12")
    events += answers("practice:dsa.hashing:L2:2", "dsa.hashing", 2, "00000", "2025-08-14")
    result = adapt(banked, profile, events, TODAY + timedelta(days=11), first)
    assert result["flagged"] == ["dsa.hashing"]
    plan = result["shift"]["plan"]
    assert not any(q["kind"] == "practice" for q in plan["quizzes"].values())
    assert verify(banked, profile, events, plan) == []


def test_accept_returns_the_chosen_roadmap_and_refuses_what_is_not_offered(banked, profile):
    first = build_plan(banked, profile, [], TODAY)
    day = TODAY + timedelta(days=7)
    result = adapt(banked, profile, study(banked, profile, first, day), day, first)
    assert accept(result, "shift") is result["shift"]["plan"]
    result["compress"]["offered"], result["compress"]["why_not"] = False, "test"
    with pytest.raises(ValueError):
        accept(result, "compress")
    with pytest.raises(ValueError):
        accept(result, "other")
