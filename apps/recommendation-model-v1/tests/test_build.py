import random
from datetime import date

from conftest import entries, write_kb
from recmodel.build import build_plan
from recmodel.kb import load_kb
from recmodel.replan import fit_options
from recmodel.sim import study
from recmodel.verify import verify


def placed_ids(plan):
    return [mid for _, e in entries(plan) if e["kind"] != "semester" for mid in e.get("modules", [e.get("module_id")])]


def test_first_roadmap_fits_and_passes_the_checker(kb, profile, today):
    plan = build_plan(kb, profile, [], today)
    assert plan["status"] == "fits"
    assert verify(kb, profile, [], plan) == []
    assert plan["summary"]["finish_date"] <= profile["goal"]["hard_date"]


def test_a_day_is_filled_up_to_its_goal_minutes_and_never_over(kb, profile, today):
    plan = build_plan(kb, profile, [], today)
    for day in plan["days"]:
        goal = sum(e["minutes"] for e in day["entries"] if e["kind"] != "semester")
        assert goal <= day["minutes"]["goal"]
    first = plan["days"][0]
    assert sum(e["minutes"] for e in first["entries"] if e["kind"] != "semester") == first["minutes"]["goal"]


def test_modules_shown_by_a_grade_are_skipped(kb, profile, today):
    profile["grades"] = {"P1": "A"}
    plan = build_plan(kb, profile, [], today)
    assert "prog.basics.a" not in plan["modules"] and "prog.basics.b" not in plan["modules"]
    assert "prog.functions.a" in plan["modules"]
    assert verify(kb, profile, [], plan) == []


def test_modules_above_the_required_level_are_left_out(kb, profile, today):
    plan = build_plan(kb, profile, [], today)
    assert "algo.graphs.b" in plan["modules"]  # algo is required at level 3
    assert "web.http.b" in plan["modules"]  # web is required at level 2


def test_a_prerequisite_outside_the_goal_is_pulled_in_at_its_dependents_weight(kb, profile, today):
    plan = build_plan(kb, profile, [], today)
    logic = plan["modules"]["maths.logic.a"]  # maths is not a goal skill
    assert logic["kind"] == "prerequisite" and logic["class"] == "MUST" and logic["weight"] == 0.9
    # a COULD module that a SHOULD module needs is raised to SHOULD
    assert plan["modules"]["net.layers.a"]["class"] == "SHOULD"
    assert plan["modules"]["net.sockets.a"]["class"] == "COULD"


def test_prerequisites_come_first_and_must_comes_before_could(kb, profile, today):
    order = list(dict.fromkeys(placed_ids(build_plan(kb, profile, [], today))))
    assert order.index("prog.functions.b") < order.index("algo.arrays.a")
    assert order.index("maths.logic.a") < order.index("algo.graphs.a")
    assert order.index("algo.graphs.b") < order.index("web.http.a") < order.index("net.sockets.a")


def test_a_topic_this_terms_course_covers_is_not_scheduled_again(kb, profile, today):
    assert "web.deploy.a" in build_plan(kb, profile, [], today)["modules"]
    profile["extra_courses"] = ["S3"]  # S3 covers web.deploy at level 2
    plan = build_plan(kb, profile, [], today)
    assert "web.deploy.a" not in plan["modules"]
    assert verify(kb, profile, [], plan) == []


def test_same_inputs_same_roadmap(kb, profile, today):
    first = build_plan(kb, profile, [], today)
    events = study(kb, first, until=date(2025, 8, 20))
    prints = set()
    for seed in range(6):
        shuffled = events[:]
        random.Random(seed).shuffle(shuffled)
        prints.add(build_plan(kb, profile, shuffled, date(2025, 8, 20), mode="compress")["fingerprint"])
    assert len(prints) == 1


def test_a_slower_student_gets_more_time_per_module(kb, profile, today):
    first = build_plan(kb, profile, [], today)
    events = study(kb, first, until=date(2025, 8, 13), ratio=1.3)
    slow = build_plan(kb, profile, events, date(2025, 8, 13))
    on_time = build_plan(kb, profile, study(kb, first, until=date(2025, 8, 13)), date(2025, 8, 13))
    assert slow["summary"]["pace"] == 1.3 and on_time["summary"]["pace"] == 1.0
    mid = next(m for m in slow["modules"] if m in on_time["modules"])
    assert slow["modules"][mid]["minutes"] > on_time["modules"][mid]["minutes"]
    assert verify(kb, profile, events, slow) == []


def test_when_it_does_not_fit_it_says_so_with_the_shortfall_and_options(kb, profile, today):
    profile["goal"]["hard_date"] = "2025-08-20"
    plan = build_plan(kb, profile, [], today)
    assert plan["status"] == "does_not_fit"
    assert plan["summary"]["shortfall_minutes"] > 0 and plan["unplaced"]
    assert all(d["date"] <= "2025-08-20" for d in plan["days"])  # never runs past the date
    options = fit_options(kb, profile, [], today)
    assert options["more_minutes_per_day"] > 0 and options["later_date"] > "2025-08-20"
    profile["hours"]["teaching_day_minutes"] += options["more_minutes_per_day"]
    profile["hours"]["free_day_minutes"] += options["more_minutes_per_day"]
    assert build_plan(kb, profile, [], today)["status"] == "fits"


def test_claimed_modules_are_removed(kb, profile, today):
    events = [{"type": "claim", "module_id": "web.http.a", "at": "2025-08-04T08:00:00"}]
    plan = build_plan(kb, profile, events, today)
    assert "web.http.a" not in plan["modules"] and "web.http.b" in plan["modules"]
    assert verify(kb, profile, events, plan) == []


# ---- semester work ----


def test_semester_units_end_before_their_exam_and_courses_interleave(kb, profile, today):
    plan = build_plan(kb, profile, [], today)
    units = [(d, e) for d, e in entries(plan, "semester") if "unit_id" in e]
    last = {}
    for d, e in units:
        last[e["unit_id"]] = d
    assert last["S1.u2"] < "2025-09-15" and last["S2.u2"] < "2025-09-15"  # before the midsem
    assert "2025-09-19" < last["S1.u4"] < "2025-11-10"  # after the midsem, before the endsem
    assert plan["semester_shortfall"] == []
    # the two courses alternate: S2's first unit starts before S1's second unit ends
    first = {}
    for d, e in units:
        first.setdefault(e["unit_id"], d)
    assert first["S2.u1"] <= last["S1.u2"]


def test_semester_minutes_are_never_scaled_by_pace(kb, profile, today):
    first = build_plan(kb, profile, [], today)
    events = [e for e in study(kb, first, until=date(2025, 8, 25), ratio=1.4) if "module_id" in e]
    slow = build_plan(kb, profile, events, date(2025, 8, 25))
    assert slow["summary"]["pace"] == 1.4
    total = {}
    for _, e in entries(slow, "semester"):
        if "unit_id" in e:
            total[e["unit_id"]] = total.get(e["unit_id"], 0) + e["minutes"]
    assert total["S1.u3"] == 180 and total["S2.u3"] == 120


def test_semester_work_that_cannot_fit_its_share_takes_goal_minutes(tmp_path, profile, today):
    from conftest import SYLLABUS

    heavy = SYLLABUS.replace("S1.u1,First law,180", "S1.u1,First law,6000")
    kb = load_kb(write_kb(tmp_path / "kb", files={"syllabus.csv": heavy}))
    plan = build_plan(kb, profile, [], today)
    spilled = [d for d in plan["days"] if d["date"] < "2025-09-15" and d["kind"] == "teaching" and d["minutes"]["semester"] > 90]
    assert spilled, "semester work should have taken goal minutes before the midsem"
    assert verify(kb, profile, [], plan) == []


def test_without_a_syllabus_semester_time_is_split_by_credits(tmp_path, profile, today):
    kb = load_kb(write_kb(tmp_path / "kb", files={"syllabus.csv": "course_id,unit_id,title,minutes,order,before_midsem\n"}))
    plan = build_plan(kb, profile, [], today)
    minutes = {}
    for _, e in entries(plan, "semester"):
        minutes[e["course_id"]] = minutes.get(e["course_id"], 0) + e["minutes"]
    share = minutes["S1"] / (minutes["S1"] + minutes["S2"])
    assert abs(share - 11 / 19) < 0.02  # credits 11 and 8
