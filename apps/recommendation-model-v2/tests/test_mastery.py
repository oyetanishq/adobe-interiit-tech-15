import random

import pytest

from recmodel2.mastery import bkt_update, predict_correct, repair_view, state_of, translate
from recmodel2.settings import V2_DEFAULTS

from .conftest import answers

BKT = V2_DEFAULTS["bkt"]


def test_bkt_update_matches_the_equations():
    # P(known | right) = p(1-s) / (p(1-s) + (1-p)g), then learning: + (1 - that) * t
    p = 0.3
    seen = p * 0.9 / (p * 0.9 + 0.7 * 0.25)
    assert bkt_update(p, True, BKT) == pytest.approx(seen + (1 - seen) * 0.15)
    seen = p * 0.1 / (p * 0.1 + 0.7 * 0.75)
    assert bkt_update(p, False, BKT) == pytest.approx(seen + (1 - seen) * 0.15)
    assert predict_correct(1.0, BKT) == pytest.approx(0.9)
    assert predict_correct(0.0, BKT) == pytest.approx(0.25)


def test_no_answers_means_v1_reads_the_same_log(graph, profile):
    plain = [{"type": "started", "module_id": "dsa.complexity.big_o", "at": "2025-08-04T18:00:00"}]
    m = translate(graph, profile, plain)
    assert m.events_v1 == plain
    assert m.estimate == {} and m.outcomes == []


def test_five_right_answers_show_the_level(banked, profile):
    ev = answers("topic:dsa.hashing:L2", "dsa.hashing", 2, "11111", "2025-08-10")
    m = translate(banked, profile, ev)
    assert m.outcomes[0]["outcome"] == "mastered"
    assert m.estimate[("dsa.hashing", 2)] >= 0.95
    assert state_of(banked, profile, m).level("dsa.hashing") == 2


def test_an_unfinished_quiz_decides_nothing(banked, profile):
    ev = answers("topic:dsa.hashing:L2", "dsa.hashing", 2, "11111", "2025-08-10")[:-1]  # no quiz_finished
    m = translate(banked, profile, ev)
    assert m.estimate[("dsa.hashing", 2)] >= 0.95
    assert m.outcomes == []
    assert state_of(banked, profile, m).level("dsa.hashing") == 0


def test_a_weak_result_opens_practice_not_a_repeat(banked, profile):
    ev = answers("topic:dsa.hashing:L2", "dsa.hashing", 2, "00100", "2025-08-10")
    m = translate(banked, profile, ev)
    assert m.outcomes[0]["outcome"] == "weak"
    assert m.repairs["dsa.hashing"]["kind"] == "practice"
    state = state_of(banked, profile, m)
    assert "dsa.hashing" in state.weak
    kb_view, state_view = repair_view(banked.kb, state, m)
    assert "dsa.hashing" not in state_view.weak  # v1 adds no review and no repeat


def test_a_low_prerequisite_is_reviewed(banked, profile):
    # the prerequisite of dsa.hashing was tested and came out low, then hashing came out weak
    ev = answers("practice:programming.collections_strings:L2:1", "programming.collections_strings", 2, "01000", "2025-08-08")
    ev += answers("topic:dsa.hashing:L2", "dsa.hashing", 2, "00000", "2025-08-10")
    m = translate(banked, profile, ev)
    repair = m.repairs["dsa.hashing"]
    assert repair["kind"] == "review" and repair["review"] == ["programming.collections_strings"]
    kb_view, state_view = repair_view(banked.kb, state_of(banked, profile, m), m)
    assert "dsa.hashing" in state_view.weak
    assert [e.src for e in kb_view.edges if e.dst == "dsa.hashing"] == ["programming.collections_strings"]


def test_missed_questions_that_use_a_prerequisite_point_to_it(graph, profile):
    # q01 and q02 are tagged with the prerequisite topic (see conftest)
    ev = []
    for n, right in enumerate([False, False, False, False, False], 1):
        ev.append({"type": "answer", "quiz_id": "topic:dsa.hashing:L2", "item_id": f"dsa.hashing.L2.q{n:02d}", "correct": right, "at": f"2025-08-10T18:0{n}:00"})
    ev.append({"type": "quiz_finished", "quiz_id": "topic:dsa.hashing:L2", "at": "2025-08-10T18:30:00"})
    m = translate(graph, profile, ev)
    assert m.repairs["dsa.hashing"]["kind"] == "review"
    assert m.seen["dsa.hashing.L2.q01"] == 1


def test_third_weak_result_is_flagged_not_repaired(banked, profile):
    ev = answers("topic:dsa.hashing:L2", "dsa.hashing", 2, "00000", "2025-08-10")
    ev += answers("practice:dsa.hashing:L2:1", "dsa.hashing", 2, "00000", "2025-08-12")
    m = translate(banked, profile, ev)
    assert m.weak_count["dsa.hashing"] == 2 and m.repairs["dsa.hashing"]["number"] == 2
    ev += answers("practice:dsa.hashing:L2:2", "dsa.hashing", 2, "00000", "2025-08-14")
    m = translate(banked, profile, ev)
    assert m.outcomes[-1]["outcome"] == "flagged"
    assert "dsa.hashing" in m.flagged and "dsa.hashing" not in m.repairs


def test_a_second_weak_result_before_the_repair_is_done_adds_nothing(banked, profile):
    ev = answers("topic:dsa.hashing:L2", "dsa.hashing", 2, "00000", "2025-08-10")
    ev += answers("mixed:dsa", "dsa.hashing", 2, "00", "2025-08-11")
    m = translate(banked, profile, ev)
    assert m.weak_count["dsa.hashing"] == 1
    assert m.outcomes[-1]["repair"] == "already open"


def test_a_claim_stands_until_its_check_then_the_answers_decide(banked, profile):
    claim = [{"type": "claim", "module_id": "dsa.hashing.hash_maps_sets", "at": "2025-08-05T10:00:00"}]
    m = translate(banked, profile, claim)
    assert "dsa.hashing.hash_maps_sets" in state_of(banked, profile, m).claimed

    passed = claim + answers("check:dsa.hashing.hash_maps_sets", "dsa.hashing", 2, "111", "2025-08-06")
    m = translate(banked, profile, passed)
    state = state_of(banked, profile, m)
    assert not state.claimed and state.level("dsa.hashing") == 2  # shown by the check, no longer just claimed

    failed = claim + answers("check:dsa.hashing.hash_maps_sets", "dsa.hashing", 2, "100", "2025-08-06")
    m = translate(banked, profile, failed)
    state = state_of(banked, profile, m)
    assert not state.claimed and state.level("dsa.hashing") == 0  # the module is needed again


def test_event_order_does_not_matter(banked, profile):
    ev = answers("topic:dsa.hashing:L2", "dsa.hashing", 2, "10110", "2025-08-10")
    ev += answers("topic:dsa.complexity:L2", "dsa.complexity", 2, "00100", "2025-08-11")
    a = translate(banked, profile, ev)
    shuffled = ev[:]
    random.Random(7).shuffle(shuffled)
    b = translate(banked, profile, shuffled)
    assert a.summary() == b.summary()
    assert sorted(map(str, a.events_v1)) == sorted(map(str, b.events_v1))


def test_unknown_event_type_is_rejected(graph, profile):
    with pytest.raises(ValueError):
        translate(graph, profile, [{"type": "nonsense", "at": "2025-08-04T10:00:00"}])
