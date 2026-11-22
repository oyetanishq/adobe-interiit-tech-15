import itertools
import json
from datetime import date, timedelta
from pathlib import Path

import pytest

from conftest import entries
from recmodel.build import build_plan, goal_items
from recmodel.compress import select
from recmodel.kb import load_kb
from recmodel.replan import replan
from recmodel.sim import study
from recmodel.state import build_state
from recmodel.verify import verify

SEED = Path(__file__).resolve().parents[1] / "seed"


def tight(profile, hard_date):
    profile["goal"]["hard_date"] = hard_date
    return profile


# ---- compress ----


def test_compress_cuts_could_before_should_and_never_touches_must(kb, profile, today):
    plan = build_plan(kb, tight(profile, "2025-08-26"), [], today, mode="compress")
    assert plan["status"] == "fits" and plan["cuts"]
    assert verify(kb, profile, [], plan) == []
    assert all(c["class"] != "MUST" for c in plan["cuts"])
    assert {c["class"] for c in plan["cuts"]} == {"SHOULD", "COULD"}
    could_kept_full = [m for m, info in plan["modules"].items() if info["class"] == "COULD" and info["form"] == "full"]
    should_cut = [c for c in plan["cuts"] if c["class"] == "SHOULD"]
    assert not (could_kept_full and should_cut), "SHOULD was cut while a COULD module was still whole"
    # every MUST module is still there in full
    full = build_plan(kb, profile, [], today)
    for mid, info in full["modules"].items():
        if info["class"] == "MUST":
            assert plan["modules"][mid]["form"] == "full"


def test_a_module_is_shortened_before_it_is_dropped(kb, profile, today):
    # find the loosest date that still needs a cut: the cut should then be a shortening, not a drop
    for day in range(31, 11, -1):
        plan = build_plan(kb, tight(profile, f"2025-08-{day:02d}"), [], today, mode="compress")
        if plan["cuts"]:
            break
    assert plan["cuts"], "no date in August needed a cut"
    assert {c["action"] for c in plan["cuts"]} == {"shortened"}
    assert {c["class"] for c in plan["cuts"]} == {"COULD"}  # and the lowest class goes first


def test_one_shot_hours_are_module_hours_times_weight_with_a_floor(kb, profile, today):
    shortened = {}
    for day in range(31, 11, -1):
        plan = build_plan(kb, tight(profile, f"2025-08-{day:02d}"), [], today, mode="compress")
        shortened.update({c["module_id"]: c for c in plan["cuts"] if c["action"] == "shortened"})
    assert {c["class"] for c in shortened.values()} == {"SHOULD", "COULD"}
    for c in shortened.values():
        if c["class"] == "SHOULD":  # weight 0.60: 120 min becomes 70 (72 rounded to 5)
            assert c["minutes_after"] == round(c["minutes_before"] * c["weight"] / 5) * 5
        else:  # COULD at 0.35 would fall under the 40% floor
            assert c["minutes_after"] == -(-c["minutes_before"] * 2 // 5 // 5) * 5


def test_shortened_neighbours_of_one_topic_merge_into_one_entry(kb, profile, today):
    for day in range(31, 11, -1):
        plan = build_plan(kb, tight(profile, f"2025-08-{day:02d}"), [], today, mode="compress")
        merged = [e for _, e in entries(plan, "one_shot") if len(e["modules"]) > 1]
        if merged:
            break
    assert merged, "no date produced a merged one-shot"
    e = merged[0]
    assert len({kb.modules[m].topic_id for m in e["modules"]}) == 1
    whole = sum(p["minutes"] for _, p in entries(plan, "one_shot") if p["modules"] == e["modules"])
    assert whole == sum(plan["modules"][m]["minutes"] for m in e["modules"])
    assert e["title"].startswith("One-shot: ")
    assert verify(kb, profile, [], plan) == []


def test_a_prerequisite_of_a_kept_module_is_never_dropped(kb, profile, today):
    seen_drop = False
    for day in range(31, 11, -1):
        plan = build_plan(kb, tight(profile, f"2025-08-{day:02d}"), [], today, mode="compress")
        dropped = {c["module_id"] for c in plan["cuts"] if c["action"] == "dropped"}
        seen_drop = seen_drop or bool(dropped)
        for mid in dropped:
            assert not any(dep in plan["modules"] for dep in kb.dependents[mid])
        assert verify(kb, profile, [], plan) == []
    assert seen_drop


def test_a_prerequisite_is_only_as_important_as_what_still_needs_it(kb, profile, today):
    # net.layers.a is a COULD module raised to SHOULD because web.http needs it
    assert build_plan(kb, profile, [], today)["modules"]["net.layers.a"]["class"] == "SHOULD"
    for day in range(31, 11, -1):
        plan = build_plan(kb, tight(profile, f"2025-08-{day:02d}"), [], today, mode="compress")
        http_kept = any(m.startswith("web.http") for m in plan["modules"])
        layers = plan["modules"].get("net.layers.a")
        if layers is not None and not http_kept:
            assert layers["class"] == "COULD", f"{day}: kept at SHOULD weight with nothing left that needs it"
        # maths.logic.a is in the roadmap only for algo.graphs, which is MUST and always kept
        if plan["status"] == "fits":
            assert plan["modules"]["maths.logic.a"]["form"] == "full"


def test_the_cut_selection_is_exact(kb, profile, today):
    """Compare the solver with trying every combination, under the same rules in the same order."""
    state = build_state(kb, profile, [])
    items, edges = goal_items(kb, kb.variants["dev"], state, {})
    must = sum(it.minutes for it in items if it.cls == "MUST")
    free = [it for it in items if it.cls != "MUST"]
    position = {it.module_id: i for i, it in enumerate(items)}
    choices = [("full", "one_shot", "dropped") if it.one_shot_minutes else ("full", "dropped") for it in free]

    def kept(it, form):
        return {"full": it.minutes, "one_shot": it.one_shot_minutes, "dropped": 0}[form]

    def score(forms):
        out = []
        for cls in ("SHOULD", "COULD"):
            group = [it for it in free if it.cls == cls]
            out.append(sum(it.weight * it.minutes for it in group if forms[it.module_id] == "dropped"))
            out.append(-sum(it.weight * kept(it, forms[it.module_id]) for it in group))
        out.append(-sum(position[it.module_id] for it in free if forms[it.module_id] != "full"))
        return tuple(out)

    def allowed(forms, budget):
        if must + sum(kept(it, forms[it.module_id]) for it in free) > budget:
            return False
        return not any(forms.get(p) == "dropped" and forms.get(d, "dropped") != "dropped" for p, d in edges)

    for budget in range(must, sum(it.minutes for it in items) + 1, 130):
        best = min(
            score(forms)
            for combo in itertools.product(*choices)
            for forms in [dict(zip((it.module_id for it in free), combo))]
            if allowed(forms, budget)
        )
        got = select(items, edges, budget, kb.policy)
        assert score(got) == best, budget
        assert allowed(got, budget)
    assert select(items, edges, must - 5, kb.policy) is None


def test_when_must_alone_does_not_fit_it_stops_and_says_so(kb, profile, today):
    plan = build_plan(kb, tight(profile, "2025-08-12"), [], today, mode="compress")
    assert plan["status"] == "does_not_fit"
    assert "MUST modules alone do not fit" in plan["note"]
    assert all(info["class"] == "MUST" for info in plan["modules"].values())


# ---- replan ----


def test_three_missed_modules_give_two_choices_with_their_cost(kb, profile, today):
    first = build_plan(kb, profile, [], today)
    later = today + timedelta(days=10)
    events = study(kb, first, until=later, stop_from=today + timedelta(days=6))
    options = replan(kb, profile, events, later, first)
    assert options["missed"]
    shift, compress = options["shift"], options["compress"]
    assert shift["offered"] and compress["offered"]
    assert shift["finish_date"] >= first["summary"]["finish_date"]  # shift moves the finish
    assert compress["finish_date"] <= first["summary"]["finish_date"]  # compress keeps it
    assert compress["keeps_previous_finish_date"]
    for choice in (shift, compress):
        plan = choice["plan"]
        assert plan["version"] == first["version"] + 1
        assert verify(kb, profile, events, plan) == []
        assert not set(plan["modules"]) & set(build_state(kb, profile, events).finished_at)  # finished work stays done
        assert all(c["reason"] for c in plan["changes"])
    assert not shift["plan"]["cuts"] and all(c["class"] != "MUST" for c in compress["plan"]["cuts"])


def test_replan_with_nothing_missed_changes_nothing(kb, profile, today):
    first = build_plan(kb, profile, [], today)
    options = replan(kb, profile, [], today, first)
    assert options["missed"] == []
    assert options["shift"]["plan"]["fingerprint"] == first["fingerprint"]
    assert options["shift"]["plan"]["changes"] == []


def test_twin_students_a_strong_and_a_weak_score_give_different_roadmaps(kb, profile, today):
    first = build_plan(kb, profile, [], today)
    later = today + timedelta(days=5)
    events = study(kb, first, until=later)
    at = later.isoformat() + "T09:00:00"
    strong = events + [{"type": "score", "topic_id": "algo.graphs", "level": 3, "score": 0.9, "at": at}]
    weak = events + [{"type": "score", "topic_id": "algo.arrays", "level": 2, "score": 0.3, "at": at}]
    base = replan(kb, profile, events, later, first)["shift"]["plan"]
    after_strong = replan(kb, profile, strong, later, base)["shift"]["plan"]
    after_weak = replan(kb, profile, weak, later, base)["shift"]["plan"]

    skipped = [c for c in after_strong["changes"] if c["change"] == "skipped"]
    # the two graph modules, and the module that was only there as their prerequisite
    assert {c["module_id"] for c in skipped} == {"algo.graphs.a", "algo.graphs.b", "maths.logic.a"}
    assert next(c for c in skipped if c["module_id"] == "maths.logic.a")["reason"] == "nothing left in the roadmap needs it"
    assert after_strong["summary"]["goal_minutes"] < base["summary"]["goal_minutes"]

    added = [c for c in after_weak["changes"] if c["change"] == "added"]
    assert [c["module_id"] for c in added] == ["prog.functions.b"]  # the prerequisite of the weak topic
    assert "weak score" in added[0]["reason"]
    assert after_weak["summary"]["goal_minutes"] > base["summary"]["goal_minutes"]
    for log, plan in ((strong, after_strong), (weak, after_weak)):
        assert verify(kb, profile, log, plan) == []
    assert after_strong["fingerprint"] != after_weak["fingerprint"]


def test_a_weak_score_on_a_topic_without_prerequisites_repeats_its_module(kb, profile, today):
    first = build_plan(kb, profile, [], today)
    later = today + timedelta(days=5)
    events = study(kb, first, until=later)
    assert "prog.basics.b" in build_state(kb, profile, events).finished_at
    events.append({"type": "score", "topic_id": "prog.basics", "level": 1, "score": 0.2, "at": later.isoformat() + "T09:00:00"})
    plan = replan(kb, profile, events, later, first)["shift"]["plan"]
    assert plan["modules"]["prog.basics.b"]["kind"] == "repeat"
    assert verify(kb, profile, events, plan) == []
    # once it is redone, it is not asked for again
    events += [
        {"type": "started", "module_id": m, "at": (later + timedelta(days=1)).isoformat() + "T18:00:00"} for m in ("prog.basics.a", "prog.basics.b")
    ] + [
        {"type": "finished", "module_id": m, "at": (later + timedelta(days=1)).isoformat() + "T19:00:00"} for m in ("prog.basics.a", "prog.basics.b")
    ]
    again = build_plan(kb, profile, events, later + timedelta(days=2))
    assert "prog.basics.b" not in again["modules"]


def test_three_missed_weeks_on_a_tight_date_end_with_a_clear_no_and_options(kb, profile, today):
    first = build_plan(kb, tight(profile, "2025-08-26"), [], today, mode="compress")
    assert first["status"] == "fits"
    options = replan(kb, profile, [], today + timedelta(days=16), first)
    assert not options["shift"]["offered"] and "more minutes" in options["shift"]["why_not"]
    assert not options["compress"]["offered"] and "MUST modules alone do not fit" in options["compress"]["why_not"]
    assert options["other_options"]["later_date"] > "2025-08-26"
    more = options["other_options"]["more_minutes_per_day"]
    assert more is None or more > 0  # None: no extra time within the daily limit is enough


def test_compress_falls_back_to_the_hard_date_when_the_old_finish_cannot_be_kept(kb, profile, today):
    first = build_plan(kb, profile, [], today)
    later = date.fromisoformat(first["summary"]["finish_date"]) - timedelta(days=4)
    options = replan(kb, profile, [], later, first)  # nothing done at all
    compress = options["compress"]
    assert compress["offered"] and not compress["keeps_previous_finish_date"]
    assert compress["finish_date"] > first["summary"]["finish_date"]
    assert verify(kb, profile, [], compress["plan"]) == []


# ---- the real seed ----


@pytest.fixture(scope="module")
def seed_kb():
    return load_kb(SEED)


def test_seed_loads_and_the_sample_student_gets_a_valid_roadmap(seed_kb):
    profile = json.loads((SEED / "students" / "S001.json").read_text())
    plan = build_plan(seed_kb, profile, [], date(2025, 8, 4))
    assert plan["status"] == "fits"
    assert verify(seed_kb, profile, [], plan) == []
    # the passed programming course removes the topics it covers
    assert not any(m.startswith("programming.syntax_control_flow") for m in plan["modules"])
    assert any(m.startswith("dsa.graphs") for m in plan["modules"])


@pytest.mark.parametrize("ratio", [0.8, 1.0, 1.0, 1.0, 1.35])  # one fast, three average, one slow
@pytest.mark.parametrize("hard_date", ["2025-10-20", "2025-12-15", "2026-03-31"])
@pytest.mark.parametrize("hours", [(120, 240), (180, 300)])
def test_seed_students_of_every_kind_get_roadmaps_that_pass_the_checker(seed_kb, ratio, hard_date, hours):
    profile = json.loads((SEED / "students" / "S001.json").read_text())
    profile["goal"]["hard_date"] = hard_date
    profile["hours"] = {"teaching_day_minutes": hours[0], "free_day_minutes": hours[1]}
    start = date(2025, 8, 4)
    plan = build_plan(seed_kb, profile, [], start, mode="compress")
    assert verify(seed_kb, profile, [], plan) == []
    later = start + timedelta(days=21)
    events = study(seed_kb, plan, until=later, ratio=ratio, stop_from=start + timedelta(days=17))
    for choice in ("shift", "compress"):
        option = replan(seed_kb, profile, events, later, plan)[choice]
        assert verify(seed_kb, profile, events, option["plan"]) == [], (choice, ratio, hard_date, hours)
        if option["offered"]:
            assert option["plan"]["summary"]["finish_date"] <= hard_date
