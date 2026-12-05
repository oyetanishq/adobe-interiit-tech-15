"""Semester courses and the roadmap (docs/roadmap/semester-and-roadmap.md): a module a course teaches is studied once, in the
course, and the term's courses run side by side to the mid-sem. Pure engine tests on the test catalogue, whose
calendar has two terms: 2025-odd (teaching from 18 Jul, mid-sems 3-9 Sep, end-sems from 10 Nov) and 2025-even
(from 19 Dec, mid-sems 9-13 Feb, end-sems from 22 Apr)."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta

import pytest

from api import checks
from api.engine import kb
from api.roadmap import coverage
from api.roadmap.build import MIDSEM_SHORT, TESTOUT, build_plan
from api.roadmap.state import build_state
from api.roadmap.verify import verify

CHEM = "chemical_core_graduate_trainee"
SDE = "sde_entry_level"
ODD, EVEN = date(2025, 8, 4), date(2025, 12, 19)


def profile(semester: int, goal: str = CHEM, hard: str = "2026-06-30", **extra) -> dict:
    return {
        "student_id": "t", "programme": "btech_chemical", "semester": semester, "honours": False, "electives": {}, "grades": {},
        "hours": {"teaching_day_minutes": 180, "free_day_minutes": 300}, "breaks": [], "include_semester": True, "extra_tasks": [],
        "goal": {"variant_id": goal, "hard_date": hard}, **extra,
    }


def sides(plan: dict) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    """module -> the days it is studied on the goal side, and in a course."""
    goal, course = defaultdict(list), defaultdict(list)
    for d in plan["days"]:
        for e in d["entries"]:
            if e["kind"] == "semester":
                if "module_id" in e:
                    course[e["module_id"]].append(d["date"])
            else:
                for m in e.get("modules") or ([e["module_id"]] if "module_id" in e else []):
                    goal[m].append(d["date"])
    return goal, course


def course_of(plan: dict) -> dict[str, str]:
    return {e["module_id"]: e["course_id"] for d in plan["days"] for e in d["entries"] if e["kind"] == "semester" and "module_id" in e}


def twice(plan: dict) -> set[str]:
    goal, course = sides(plan)
    return set(goal) & set(course)


# ---------------------------------------------------------------- what a course teaches, and when


def test_a_course_splits_its_modules_at_the_midsem_by_teaching_days() -> None:
    k = kb()
    term = k.terms[0]  # 2025-odd: 33 teaching days before the mid-sem, 37 after (the recess and holidays left out)
    assert round(coverage.teaching_share(k, term), 3) == 0.471
    p = profile(3)
    booked = coverage.bookings(k, p, ODD)
    for cid in {bs[0].course_id for bs in booked.values() if bs[0].term_id == term.term_id}:
        mods = coverage.course_modules(k, cid)
        mine = [booked[m.module_id][0] for m in mods if booked[m.module_id][0].course_id == cid]
        before = [b for b in mine if b.half == "before"]
        after = [b for b in mine if b.half == "after"]
        assert all(b.due == term.midsem[0] - timedelta(days=1) for b in before)
        assert all(b.due == term.endsem[0] - timedelta(days=1) for b in after)
        # the first part of the course's study order is before the mid-sem, and the releases spread over each half
        order = [b.half for b in sorted(mine, key=lambda b: b.pos)]
        assert order == sorted(order, key=lambda h: h == "after")
        for group, start in ((before, term.teaching_start), (after, term.midsem[1] + timedelta(days=1))):
            releases = [b.release for b in sorted(group, key=lambda b: b.pos)]
            assert releases == sorted(releases) and (not releases or releases[0] == start)
        minutes = {m.module_id: m.minutes for m in mods}
        if len(mine) > 3:
            share = sum(minutes[b.module_id] for b in before) / sum(minutes[b.module_id] for b in mine)
            assert 0.25 <= share <= 0.7


def test_semesters_past_the_calendar_take_its_dates_a_year_on() -> None:
    k = kb()
    ws = coverage.windows(k, profile(5), ODD)
    assert [(w.term_id, w.semester, w.in_calendar) for w in ws] == [
        ("2025-odd", 5, True), ("2025-even", 6, True), ("2026-odd", 7, False), ("2026-even", 8, False),
    ]
    assert ws[2].starts == date(2026, 7, 18) and ws[2].midsem == (date(2026, 9, 3), date(2026, 9, 9))
    assert ws[3].endsem[0] == date(2027, 4, 22)
    # a semester-7 course still owns its modules for a goal due after it
    booked = coverage.bookings(k, profile(5), ODD)
    assert any(bs[0].semester == 7 and not bs[0].in_calendar for bs in booked.values())


def test_the_earliest_course_that_teaches_a_module_before_the_goals_date_owns_it() -> None:
    k = kb()
    booked = coverage.bookings(k, profile(3), ODD)
    for bs in booked.values():
        assert [b.due for b in bs] == sorted(b.due for b in bs)
    late = max(b.due for bs in booked.values() for b in bs)
    every = coverage.owned(booked, late)
    assert all(every[m] == bs[0] for m, bs in booked.items())
    # a goal due before a course's half: that course doesn't own the module, the goal side teaches it
    cut = date(2025, 12, 31)
    early = coverage.owned(booked, cut)
    assert all(b.due <= cut for b in early.values())
    assert {m for m, bs in booked.items() if bs[0].due > cut} & set(early) == set()


def test_an_elective_not_chosen_yet_teaches_nothing_and_a_chosen_one_does() -> None:
    k = kb()
    dsa = {m.module_id for t in k.course_topics["OE-CS-201"] for m in k.chain.get(t, []) if m.level <= k.course_topics["OE-CS-201"][t]}
    open_ = coverage.bookings(k, profile(5, SDE), ODD)
    chosen = coverage.bookings(k, profile(5, SDE, electives={"CH5-OE1": "OE-CS-201"}), ODD)
    assert not dsa & set(open_)
    assert dsa <= set(chosen) and all(chosen[m][0].course_id == "OE-CS-201" for m in dsa)


# ---------------------------------------------------------------- never the same module twice


def test_next_terms_courses_are_left_to_them() -> None:
    """Section 1's first case: in semester 3 the roadmap used to teach semester 4's topics now, then the course again."""
    k = kb()
    p = profile(3)
    plan = build_plan(k, p, [], ODD)
    goal, course = sides(plan)
    nxt = {m for m, b in plan["booked"].items() if b["term_id"] == "2025-even"}
    assert nxt and not nxt & set(goal)
    # placed in the course in its own term, on or before its due date
    assert all(plan["booked"][m]["placed"] for m in nxt)
    assert all(min(course[m]) >= "2025-12-19" and max(course[m]) <= plan["booked"][m]["due"] for m in nxt if m not in {s.get("module_id") for s in plan["semester_shortfall"]})
    assert twice(plan) == set()
    assert verify(k, p, [], plan) == []


def test_a_goal_due_before_the_course_keeps_the_module_and_the_course_revises_it() -> None:
    k = kb()
    p = profile(3, hard="2025-12-31")
    plan = build_plan(k, p, [], ODD)
    booked = coverage.bookings(k, p, ODD)
    later = {m for m, bs in booked.items() if bs[0].term_id == "2025-even"}
    goal, course = sides(plan)
    assert later & set(plan["modules"])  # the goal needs some of semester 4's modules before semester 4 teaches them
    assert not later & set(plan.get("booked") or {})
    assert twice(plan) == set()  # the course doesn't place them again
    assert verify(k, p, [], plan) == []


def test_choosing_an_elective_takes_its_modules_off_the_goal_side() -> None:
    k = kb()
    base = build_plan(k, profile(5, SDE), [], ODD)
    p = profile(5, SDE, electives={"CH5-OE1": "OE-CS-201"})
    plan = build_plan(k, p, [], ODD)
    taught = set(plan["booked"])
    assert taught and all(plan["booked"][m]["course_id"] == "OE-CS-201" for m in taught)
    assert taught <= set(base["modules"]) and not taught & set(plan["modules"])
    assert plan["summary"]["goal_minutes"] < base["summary"]["goal_minutes"]
    assert twice(plan) == set() and verify(k, p, [], plan) == []


def test_a_module_that_builds_on_a_courses_module_waits_for_it() -> None:
    k = kb()
    p = profile(5, SDE, electives={"CH5-OE1": "OE-CS-201"})
    plan = build_plan(k, p, [], ODD)
    goal, course = sides(plan)
    waits = [(m, q) for m in goal for q in k.prereqs[m] if q in plan["booked"]]
    assert waits
    for m, q in waits:
        ready = max(course[q]) if course.get(q) else (date.fromisoformat(plan["booked"][q]["due"]) + timedelta(days=1)).isoformat()
        assert min(goal[m]) >= ready
    # the goal work that doesn't need the course isn't held up: it starts on the first day
    assert min(min(ds) for ds in goal.values()) == ODD.isoformat()


def test_with_college_courses_off_their_modules_are_still_left_to_them() -> None:
    k = kb()
    p = profile(5, SDE, electives={"CH5-OE1": "OE-CS-201"}, include_semester=False)
    plan = build_plan(k, p, [], ODD)
    goal, course = sides(plan)
    assert course == {} and plan["booked"] and not any(b["placed"] for b in plan["booked"].values())
    assert not set(plan["booked"]) & set(goal)
    # what builds on them waits until the day after they are due
    for m in goal:
        for q in k.prereqs[m]:
            if q in plan["booked"]:
                assert min(goal[m]) > plan["booked"][q]["due"]
    assert verify(k, p, [], plan) == []


# ---------------------------------------------------------------- the term's courses in parallel


def test_the_terms_courses_move_together_to_the_midsem() -> None:
    """Halfway to the mid-sem every course has part of its first half done, none of it all: no course runs first."""
    k = kb()
    p = profile(4)
    plan = build_plan(k, p, [], EVEN)
    term = k.terms[1]
    booked = coverage.bookings(k, p, EVEN)
    halfway = (term.teaching_start + (term.midsem[0] - term.teaching_start) / 2).isoformat()
    done, total = defaultdict(int), defaultdict(int)
    for d in plan["days"]:
        for e in d["entries"]:
            if e["kind"] == "semester" and "module_id" in e and booked[e["module_id"]][0].half == "before":
                total[e["course_id"]] += e["minutes"]
                if d["date"] < halfway:
                    done[e["course_id"]] += e["minutes"]
    big = [c for c in total if total[c] >= 120]
    assert len(big) >= 3
    for c in big:
        assert 0.15 <= done[c] / total[c] <= 0.85, (c, done[c], total[c])
    # no blank self-study block for a course with modules: its other blocks are revision
    titles = {e["title"] for d in plan["days"] for e in d["entries"] if e["kind"] == "semester" and "module_id" not in e}
    linked = {k.courses[c].name for c in total}
    assert not {t for t in titles if t.endswith(": self-study") and t.split(":")[0] in linked}
    assert verify(k, p, [], plan) == []


def test_work_not_done_by_the_midsem_is_reported_and_goes_on_after_it() -> None:
    k = kb()
    late = date(2026, 1, 26)  # two weeks before the mid-sem, with nothing done since the term began
    p = profile(4, hours={"teaching_day_minutes": 60, "free_day_minutes": 90})
    plan = build_plan(k, p, [], late)
    short = [s for s in plan["semester_shortfall"] if s["reason"] == MIDSEM_SHORT]
    assert short
    goal, course = sides(plan)
    due, end = (k.terms[1].midsem[0] - timedelta(days=1)).isoformat(), k.terms[1].endsem[0].isoformat()
    for s in short:  # placed after its first-half due date (the mid-sem days themselves are study days), before the end-sems
        assert due < max(course[s["module_id"]]) < end
    assert verify(k, p, [], plan) == []
    # after the mid-sem has passed, what is left of the first half is due before the end-sems straight away
    after = coverage.bookings(k, p, date(2026, 3, 2))
    first = [bs[0] for bs in after.values() if bs[0].term_id == "2025-even" and bs[0].half == "before"]
    assert first and all(b.catch_up and b.due == k.terms[1].endsem[0] - timedelta(days=1) for b in first)


def test_finishing_a_courses_module_takes_it_off_the_roadmap_for_good() -> None:
    k = kb()
    p = profile(4)
    plan = build_plan(k, p, [], EVEN)
    goal, course = sides(plan)
    mid = sorted(course, key=lambda m: min(course[m]))[0]
    events = [{"type": "finished", "module_id": mid, "at": "2025-12-20T20:00:00"}]
    again = build_plan(k, p, events, date(2025, 12, 21))
    g2, c2 = sides(again)
    assert mid not in g2 and mid not in c2
    assert verify(k, p, events, again) == []


# ---------------------------------------------------------------- after a course: test out instead of studying again


def strong_profile() -> tuple[dict, str]:
    """A semester-5 student with an A in every earlier core course, and a goal topic the bank can check."""
    k = kb()
    grades = {c.course_id: "A" for c in k.courses.values() if c.semester < 5 and c.kind == "core" and c.programme == "btech_chemical"}
    p = profile(5, grades=grades)
    st = build_state(k, p, [])
    topic = next(t for t in sorted(st.testing) if k.variants[CHEM].required(k.topics[t]) is not None)
    return p, topic


def test_a_strongly_passed_course_is_tested_out_not_taught_again() -> None:
    k = kb()
    p, topic = strong_profile()
    st = build_state(k, p, [])
    plan = build_plan(k, p, [], ODD)
    level = st.testing[topic]
    tasks = {e["task_id"]: d["date"] for d in plan["days"] for e in d["entries"] if e["kind"] == "extra"}
    assert tasks[f"{TESTOUT}{topic}"] == ODD.isoformat()  # booked first
    goal, _ = sides(plan)
    assert not [m for m in goal if k.modules[m].topic_id == topic and k.modules[m].level <= level]
    # every past course's topic the bank can check is tested out: none of it is taught again without a check
    past = {t for c in p["grades"] for t in k.course_topics.get(c, {})}
    retaught = [m for m in goal if k.modules[m].topic_id in past & set(st.testing) and k.modules[m].level <= st.testing[k.modules[m].topic_id]]
    assert retaught == []
    assert verify(k, p, [], plan) == []


def test_a_passed_test_out_keeps_the_modules_out_and_a_failed_one_brings_them_back() -> None:
    k = kb()
    p, topic = strong_profile()
    level = build_state(k, p, [])
    level = level.testing[topic]
    task = f"{TESTOUT}{topic}"

    def result(passed: bool) -> list[dict]:
        at = "2025-08-05T18:00:00"
        return [
            {"type": "test_out", "topic_id": topic, "task_id": task, "level": level, "passed": passed, "at": at},
            {"type": "finished", "task_id": task, "at": at},
        ]

    passed = build_state(k, p, result(True))
    assert passed.level(topic) >= level and topic not in passed.testing
    plan = build_plan(k, p, result(True), date(2025, 8, 6))
    goal, _ = sides(plan)
    assert not [m for m in goal if k.modules[m].topic_id == topic and k.modules[m].level <= level]
    assert task not in {e.get("task_id") for d in plan["days"] for e in d["entries"]}
    assert verify(k, p, result(True), plan) == []

    failed = build_state(k, p, result(False))
    assert topic in failed.test_failed and topic not in failed.testing
    plan = build_plan(k, p, result(False), date(2025, 8, 6))
    goal, _ = sides(plan)
    back = {m for m in goal if k.modules[m].topic_id == topic}
    needed = {m.module_id for m in k.chain[topic] if m.level <= min(level, k.variants[CHEM].required(k.topics[topic]))}
    # its modules come back; only the first may stay skipped while the grade still stands (state.skip_first)
    assert needed - back <= {k.chain[topic][0].module_id} and back
    assert verify(k, p, result(False), plan) == []


def test_a_grade_on_a_topic_the_bank_cant_check_is_trusted_at_its_level(monkeypatch: pytest.MonkeyPatch) -> None:
    """No questions to test it out with: the grade is trusted, the course's level at most 2 for B or better and 1 for
    C to D. The modules up to it leave the roadmap with no check booked, it is not a level shown, and the first wrong
    answer on the topic brings them back."""
    k = kb()
    p, _ = strong_profile()
    monkeypatch.setattr(k, "checkable", frozenset())
    st = build_state(k, p, [])
    assert st.testing == {} and st.topic_level == {}
    assert st.trusted == {t: min(lvl, 2) for t, lvl in st.grade_level.items()} and st.trusted
    plan = build_plan(k, p, [], ODD)
    assert not [e for d in plan["days"] for e in d["entries"] if e["kind"] == "extra" and e["task_id"].startswith(TESTOUT)]
    goal, _ = sides(plan)
    assert not [m for m in goal if k.modules[m].level <= st.trusted.get(k.modules[m].topic_id, 0)]
    assert verify(k, p, [], plan) == []

    topic = next(t for t in sorted(st.trusted) if k.variants[CHEM].required(k.topics[t]) is not None and k.chain.get(t))
    wrong = [{"type": "answer", "at": "2025-08-04T18:00:00", "seq": 0, "topic_id": topic, "question_id": "q", "kind": "mcq", "correct": False, "source": "practice"}]
    assert topic not in build_state(k, p, wrong).trusted
    goal, _ = sides(build_plan(k, p, wrong, date(2025, 8, 5)))
    assert {m for m in goal if k.modules[m].topic_id == topic}

    # a weak pass vouches for level 1 at most
    weak = {**p, "grades": {c: "C" for c in p["grades"]}}
    assert build_state(k, weak, []).trusted == {t: 1 for t in st.grade_level}


@pytest.mark.parametrize(
    ("answers", "ended", "passed"),
    [
        ([1, 1, 1, 0, 1], "done", True),  # 4 of 5
        ([1, 1], "done", False),  # too few to tell
        ([1, 0, 1, 0, 1, 0], "done", False),  # half
        ([1, 1, 1, 1], "struggling", False),
    ],
)
def test_a_test_out_check_passes_at_70_percent_of_three_or_more(answers: list[int], ended: str, passed: bool) -> None:
    state = {"asked": [{"rung": 1, "kind": "mcq", "s": float(a)} for a in answers], "ended": ended}
    assert checks.testout_passed(state) is passed


def test_a_test_out_check_asks_multiple_choice_only_up_to_six() -> None:
    s = checks.new_state("t", "testout", 0.45, (1, 2), None, checks.budget("testout", None))
    assert (s["rung"], s["max_mcq"], s["budget_ms"], s["band"]) == (1, 6, 15 * 60_000, [1, 2])
    for i in range(6):
        s["asked"].append({"rung": 1, "kind": "mcq", "s": 1.0, "counted": True})
        s["p"] = 0.9
        checks.advance(s)
    assert s["ended"] == "done" and s["rung"] == 1
