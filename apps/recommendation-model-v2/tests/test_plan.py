import random
from datetime import date, timedelta

from recmodel.build import build_plan as v1_build

from recmodel2.plan import build_plan, v1_view
from recmodel2.sim import always, study
from recmodel2.verify import verify

from .conftest import TODAY, answers


def test_without_quizzes_and_solver_it_is_v1_day_for_day(graph, profile):
    v1 = v1_build(graph.kb, profile, [], TODAY)
    v2 = build_plan(graph, profile, [], TODAY, use_solver=False, quizzes=False)
    assert v2["days"] == v1["days"]
    assert v2["modules"] == v1["modules"]
    assert all(v2["summary"][k] == v for k, v in v1["summary"].items())


def test_first_build_is_proven_and_passes_the_check(banked, profile):
    plan = build_plan(banked, profile, [], TODAY)
    assert plan["status"] == "fits"
    assert plan["solver"]["used"] and plan["solver"]["proven"]
    assert [s["status"] for s in plan["solver"]["stages"]] == ["OPTIMAL"]
    assert verify(banked, profile, [], plan) == []
    # on a first build the solver keeps the study order, so the days are what packing from today gives
    packed = build_plan(banked, profile, [], TODAY, use_solver=False)
    assert plan["days"] == packed["days"]


def test_same_inputs_same_fingerprint(banked, profile):
    a = build_plan(banked, profile, [], TODAY)
    b = build_plan(banked, profile, [], TODAY)
    assert a["fingerprint"] == b["fingerprint"]
    assert build_plan(banked, profile, [], TODAY + timedelta(days=1))["fingerprint"] != a["fingerprint"]


def test_shuffled_events_give_the_same_roadmap(banked, profile):
    first = build_plan(banked, profile, [], TODAY)
    events = study(banked, profile, first, TODAY + timedelta(days=12), answerer=always(True))
    a = build_plan(banked, profile, events, TODAY + timedelta(days=12), prev=first, version=2)
    shuffled = events[:]
    random.Random(3).shuffle(shuffled)
    b = build_plan(banked, profile, shuffled, TODAY + timedelta(days=12), prev=first, version=2)
    assert a["fingerprint"] == b["fingerprint"]


def test_every_quiz_comes_after_the_modules_it_tests(banked, profile):
    plan = build_plan(banked, profile, [], TODAY)
    where = {}
    for day in plan["days"]:
        for n, e in enumerate(day["entries"]):
            for key in [e["quiz_id"]] if "quiz_id" in e else e.get("modules") or ([e["module_id"]] if "module_id" in e else []):
                where[key] = (day["date"], n)
    assert plan["quizzes"]
    for quiz_id, q in plan["quizzes"].items():
        assert q["day"] is not None
        for mid in q["tests"]:
            assert where[mid] < where[quiz_id], (mid, quiz_id)
    kinds = {q["kind"] for q in plan["quizzes"].values()}
    assert kinds == {"topic", "mixed"}


def test_a_quiz_is_only_placed_where_the_bank_has_questions(graph, profile):
    # the test bank has 8 level-2 questions on dsa.hashing and nothing else
    plan = build_plan(graph, profile, [], TODAY)
    assert list(plan["quizzes"]) == ["topic:dsa.hashing:L2"]
    assert verify(graph, profile, [], plan) == []


def test_a_mastered_level_is_not_studied_again(banked, profile):
    before = build_plan(banked, profile, [], TODAY)
    assert "dsa.hashing.hash_maps_sets" in before["modules"]
    events = [{"type": "claim", "module_id": "dsa.hashing.hash_maps_sets", "at": "2025-08-04T09:00:00"}]
    claimed = build_plan(banked, profile, events, TODAY)
    assert "check:dsa.hashing.hash_maps_sets" in claimed["quizzes"]
    assert "dsa.hashing.hash_maps_sets" not in claimed["modules"]
    assert verify(banked, profile, events, claimed) == []

    events += answers("check:dsa.hashing.hash_maps_sets", "dsa.hashing", 2, "111", "2025-08-04")
    after = build_plan(banked, profile, events, TODAY + timedelta(days=1))
    assert "dsa.hashing.hash_maps_sets" not in after["modules"]
    assert "topic:dsa.hashing:L2" not in after["quizzes"]  # the level is shown, so no quiz on it
    assert "dsa.hashing.counting_lookup_patterns" in after["modules"]  # level 3 is still to do
    assert verify(banked, profile, events, after) == []


def test_a_failed_check_brings_the_module_back(banked, profile):
    events = [{"type": "claim", "module_id": "dsa.hashing.hash_maps_sets", "at": "2025-08-04T09:00:00"}]
    events += answers("check:dsa.hashing.hash_maps_sets", "dsa.hashing", 2, "010", "2025-08-04")
    plan = build_plan(banked, profile, events, TODAY + timedelta(days=1))
    assert "dsa.hashing.hash_maps_sets" in plan["modules"]
    assert verify(banked, profile, events, plan) == []


def test_weak_result_adds_practice_and_review(graph, profile):
    first = build_plan(graph, profile, [], TODAY)
    day = TODAY + timedelta(days=20)
    # every answer wrong, and two of the missed questions lean on the prerequisite (see conftest)
    events = [
        {"type": "answer", "quiz_id": "topic:dsa.hashing:L2", "item_id": f"dsa.hashing.L2.q{n:02d}", "correct": False, "at": f"2025-08-23T18:0{n}:00"}
        for n in range(1, 6)
    ]
    events.append({"type": "quiz_finished", "quiz_id": "topic:dsa.hashing:L2", "at": "2025-08-23T18:30:00"})
    plan = build_plan(graph, profile, events, day, prev=first, version=2)
    assert verify(graph, profile, events, plan) == []
    reviews = {m: info for m, info in plan["modules"].items() if info["kind"] == "review"}
    assert list(reviews) == ["programming.collections_strings.string_handling"]
    assert "weak score on dsa.hashing" in reviews["programming.collections_strings.string_handling"]["reason"]
    practice = [q for q in plan["quizzes"].values() if q["kind"] == "practice" and q["topic_id"] == "dsa.hashing"]
    assert len(practice) == 1 and set(reviews) <= set(practice[0]["tests"])  # practice comes after the review
    assert practice[0]["day"] >= reviews["programming.collections_strings.string_handling"]["last_day"]


def test_compress_fits_a_close_date_and_keeps_must(banked, profile):
    hard = date(2025, 10, 20)
    full = build_plan(banked, profile, [], TODAY, hard_date=hard)
    assert full["status"] == "does_not_fit" and not full["solver"]["used"]
    squeezed = build_plan(banked, profile, [], TODAY, mode="compress", hard_date=hard)
    assert squeezed["status"] == "fits"
    assert all(c["class"] != "MUST" for c in squeezed["cuts"])
    assert verify(banked, profile, [], squeezed) == []


def test_no_answer_inside_the_budget_falls_back_to_v1_placer(banked, profile):
    settings = banked.kb.policy["v2"]["solver"]
    budget = settings["deterministic_time"]
    settings["deterministic_time"] = 0.0
    try:
        plan = build_plan(banked, profile, [], TODAY)
    finally:
        settings["deterministic_time"] = budget
    assert not plan["solver"]["used"] and "inside the budget" in plan["solver"]["why_not"]
    assert plan["status"] == "fits"
    assert verify(banked, profile, [], plan) == []
    assert plan["days"] == build_plan(banked, profile, [], TODAY, use_solver=False)["days"]


def test_v1_view_has_no_quiz_entries(banked, profile):
    plan = build_plan(banked, profile, [], TODAY)
    kinds = {e["kind"] for day in v1_view(plan)["days"] for e in day["entries"]}
    assert kinds <= {"semester", "goal", "one_shot"}
