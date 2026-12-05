"""The mastery model (api.roadmap.evidence) and how the roadmap reads it (state, build, verify).

The gate cases are the mastery spec's (docs/assessment/mastery-criteria.pdf): CCC, CCCW, WCC, CCCCW, a repeated or rushed
answer (left out before the model sees it, see test_counting.py), a student with no events, the same input twice.
The engine runs on the seed files, with a made-up student. No database.
"""

from datetime import date, datetime, timedelta

import pytest

from api.engine import kb
from api.roadmap.build import build_plan
from api.roadmap.evidence import GATEWAY_MASTERY, MASTERY, P0, P0_STRONG_GRADE, TopicState, add_answer, bkt, level, new_method
from api.roadmap.replan import replan
from api.roadmap.state import build_state
from api.roadmap.verify import verify

T0 = datetime(2025, 8, 4, 10, 0)
TODAY = date(2025, 8, 4)
GRAPHS = "dsa.graphs"  # four modules, levels 2 3 3 3; hands-on tasks in the bank
SQL = "databases_sql.sql_queries"  # two modules, levels 2 3
RECURSION = "programming.functions_recursion"  # a gateway topic


def profile(goal: str = "sde_entry_level", grades: dict | None = None) -> dict:
    return {
        "student_id": "test",
        "programme": "btech_chemical",
        "semester": 5,
        "honours": False,
        "electives": {},
        "grades": grades or {},
        "hours": {"weekday_minutes": [180] * 5 + [300, 300]},
        "breaks": [],
        "include_semester": True,
        "extra_tasks": [],
        "goal": {"variant_id": goal, "hard_date": "2026-03-31"},
    }


def answers(topic: str, pattern: str, start: datetime = T0, kind: str = "mcq", source: str = "practice", step: timedelta = timedelta(minutes=1)) -> list[dict]:
    """C is a correct counted answer, W a wrong one."""
    return [
        {"type": "answer", "at": (start + i * step).isoformat(), "seq": i, "topic_id": topic, "question_id": f"{topic}-{source}-{start.isoformat()}-{i}", "kind": kind, "correct": c == "C", "source": source}
        for i, c in enumerate(pattern)
    ]


def run(pattern: str, prior: float = P0, threshold: float = MASTERY, kind: str = "mcq") -> TopicState:
    ts = TopicState("t", prior=prior, threshold=threshold)
    for i, c in enumerate(pattern):
        add_answer(ts, T0 + timedelta(minutes=i), c == "C", kind)
    return ts


# ---------------------------------------------------------------- the model


def test_three_correct_from_a_cold_start_is_not_yet_mastery():
    ts = run("CCC")
    assert ts.p == pytest.approx(0.948, abs=0.001)
    assert ts.status == "learning"


def test_a_fourth_correct_answer_masters_the_topic():
    ts = run("CCCC")
    assert ts.p == pytest.approx(0.987, abs=0.001)
    assert ts.status == "mastered"


def test_three_correct_after_a_strong_grade_is_mastery():
    ts = run("CCC", prior=P0_STRONG_GRADE)
    assert ts.p == pytest.approx(0.982, abs=0.001)
    assert ts.status == "mastered"


@pytest.mark.parametrize("pattern", ["WCC", "CCCW", "CWCC", "CC", "W"])
def test_not_mastered_without_three_correct_in_a_row(pattern):
    assert run(pattern).status == "learning"


def test_one_slip_after_mastery_does_not_undo_it():
    ts = run("CCCCW")
    assert ts.status == "mastered"
    assert ts.p == pytest.approx(0.917, abs=0.001)


def test_three_wrong_in_a_row_overturn_mastery():
    ts = run("CCCCWWW")
    assert ts.status == "learning" and ts.lost == "low"
    assert ts.low_at is not None


def test_gateway_topics_need_the_higher_bar():
    assert run("CCCC", threshold=GATEWAY_MASTERY).status == "mastered"  # 0.987
    assert run("CWCCC", threshold=MASTERY).status == "mastered"  # 0.952
    assert run("CWCCC", threshold=GATEWAY_MASTERY).status == "learning"


def test_a_hands_on_task_is_hard_to_guess():
    ts = run("CC", kind="practical")
    assert ts.p > 0.98 and ts.status == "learning"  # still only two answers
    ts = run("CCC", kind="practical")
    assert ts.status == "mastered" and ts.hands_on


def test_ten_answers_without_mastery_is_stuck_and_a_new_method_resets_it():
    ts = run("CW" * 5)
    assert ts.status == "stuck" and ts.run == 10
    new_method(ts, T0 + timedelta(hours=1))
    assert ts.status == "learning" and ts.run == 0 and ts.methods == 1


def test_levels():
    assert level(run("CCC"), True) == 0
    assert level(run("CCCC"), True) == 2  # the bank has a hands-on task: level 3 needs a pass on one
    assert level(run("CCCC"), False) == 3  # no hands-on task exists: the gateway bar (0.98) stands in
    assert level(run("CWCCC"), False) == 2  # mastered at 0.952, under the gateway bar
    ts = run("CCCC")
    add_answer(ts, T0 + timedelta(hours=1), True, "practical")
    assert level(ts, True) == 3


def test_rechecks_at_7_14_and_28_days():
    ts = run("CCCC")
    mastered = ts.mastered_at
    assert ts.due == mastered + timedelta(days=7)
    assert not ts.needs_refresh((mastered + timedelta(days=6)).date())
    assert ts.needs_refresh((mastered + timedelta(days=7)).date())
    add_answer(ts, mastered + timedelta(days=3), True)  # too early: ordinary practice, not a re-check
    assert ts.rechecks == [] and ts.interval == 7
    first = mastered + timedelta(days=8)
    add_answer(ts, first, True)
    assert ts.interval == 14 and ts.due == first + timedelta(days=14)
    second = first + timedelta(days=14)
    add_answer(ts, second, True)
    assert ts.interval == 28
    add_answer(ts, second + timedelta(days=30), True)
    assert ts.interval == 28 and ts.retention() == (3, 3)


def test_a_missed_recheck_returns_the_topic_to_learning_and_halves_the_interval():
    ts = run("CCCC")
    t = ts.mastered_at + timedelta(days=7)
    add_answer(ts, t, True)
    assert ts.interval == 14
    add_answer(ts, t + timedelta(days=14), False)
    assert ts.status == "learning" and ts.lost == "recheck" and ts.interval == 7 and ts.missed_at is not None
    for i in range(3):
        add_answer(ts, t + timedelta(days=15, minutes=i), True)
    assert ts.status == "mastered" and ts.missed_at is None


def test_bkt_matches_the_handoff_vector_at_its_guess_rate():
    # p=.20, one correct answer, guess .20 -> .5765 (P0 Numerical QA, F-005). We use guess .25 for MCQs.
    assert bkt(0.20, True, guess=0.20) == pytest.approx(0.576470588, abs=1e-9)
    assert bkt(0.20, True) == pytest.approx(0.526315789, abs=1e-9)
    assert bkt(0.6, False) < 0.6


# ---------------------------------------------------------------- the state the roadmap reads


def test_no_events_is_unknown_not_zero():
    st = build_state(kb(), profile(), [])
    assert st.topics == {} and st.topic_level == {} and st.skip_first == {}
    assert st.status(GRAPHS) == "unknown"


def test_same_input_twice_gives_the_same_state_and_plan():
    evs = answers(GRAPHS, "CCWC") + answers(SQL, "CCCC", T0 + timedelta(hours=1))
    a = build_plan(kb(), profile(), evs, TODAY)
    b = build_plan(kb(), profile(), list(reversed(evs)), TODAY)
    assert a["fingerprint"] == b["fingerprint"]
    assert build_state(kb(), profile(), evs).summary() == build_state(kb(), profile(), list(reversed(evs))).summary()


def test_skill_check_pass_is_provisional_and_skips_one_module_not_the_topic():
    evs = answers(GRAPHS, "CCC", source="diagnostic")
    st = build_state(kb(), profile(), evs)
    assert st.status(GRAPHS) == "provisional" and st.topics[GRAPHS].basis == "check"
    assert st.level(GRAPHS) == 0
    base = build_plan(kb(), profile(), [], TODAY)
    plan = build_plan(kb(), profile(), evs, TODAY)
    chain = [m.module_id for m in kb().chain[GRAPHS]]
    assert all(m in base["modules"] for m in chain)
    assert chain[0] not in plan["modules"]
    assert all(m in plan["modules"] for m in chain[1:])
    assert verify(kb(), profile(), evs, plan) == []


def test_a_pass_on_a_topic_with_one_needed_module_skips_nothing():
    # Backend SDE needs dsa at level 2: hashing has one module at that level, so it stays to confirm the pass
    topic = "dsa.hashing"
    evs = answers(topic, "CCC", source="diagnostic")
    plan = build_plan(kb(), profile("sde_backend"), evs, TODAY)
    first = kb().chain[topic][0].module_id
    assert build_state(kb(), profile("sde_backend"), evs).status(topic) == "provisional"
    assert first in plan["modules"]
    assert verify(kb(), profile("sde_backend"), evs, plan) == []


def test_a_wrong_confirmation_brings_the_first_module_back():
    evs = answers(GRAPHS, "CCC", source="diagnostic") + answers(GRAPHS, "W", T0 + timedelta(days=1), source="checkpoint")
    st = build_state(kb(), profile(), evs)
    assert st.status(GRAPHS) == "learning"
    plan = build_plan(kb(), profile(), evs, TODAY)
    assert kb().chain[GRAPHS][0].module_id in plan["modules"]


def test_a_correct_confirmation_masters_it_and_level_3_waits_for_a_hands_on_pass():
    evs = answers(GRAPHS, "CCC", source="diagnostic") + answers(GRAPHS, "C", T0 + timedelta(days=1), source="checkpoint")
    assert build_state(kb(), profile(), evs).status(GRAPHS) != "mastered"  # recognised only: the produce rule
    evs = answers(GRAPHS, "CCC", source="diagnostic") + answers(GRAPHS, "C", T0 + timedelta(days=1), kind="written", source="checkpoint")
    st = build_state(kb(), profile(), evs)
    assert st.status(GRAPHS) == "mastered" and st.level(GRAPHS) == 2
    plan = build_plan(kb(), profile(), evs, TODAY)
    chain = kb().chain[GRAPHS]
    assert chain[0].module_id not in plan["modules"]  # level 2
    assert all(m.module_id in plan["modules"] for m in chain[2:])  # level 3 stays
    assert verify(kb(), profile(), evs, plan) == []
    evs += answers(GRAPHS, "C", T0 + timedelta(days=2), kind="practical", source="practice")
    st = build_state(kb(), profile(), evs)
    assert st.level(GRAPHS) == 3
    plan = build_plan(kb(), profile(), evs, TODAY)
    assert not any(m.module_id in plan["modules"] for m in chain)
    assert verify(kb(), profile(), evs, plan) == []


def test_a_pass_also_covers_the_start_of_what_comes_before_it():
    sources = {e.src for e in kb().edges if e.dst == GRAPHS}
    assert sources
    evs = answers(GRAPHS, "CCC", source="diagnostic")
    st = build_state(kb(), profile(), evs)
    for src in sources:  # the topics it builds on
        assert st.status(src) == "provisional" and st.topics[src].basis == "inferred"
    # and the earlier topics of the same skill that are not harder; later or harder ones stay unknown
    graphs = kb().topics[GRAPHS]
    for t in kb().topics.values():
        if t.skill_id != graphs.skill_id or t.topic_id == GRAPHS:
            continue
        earlier = t.order < graphs.order and t.level <= graphs.level
        assert st.status(t.topic_id) == ("provisional" if earlier else "unknown"), t.topic_id
    # one wrong counted answer on an inferred topic ends it there; a wrong answer on the passed topic ends them all
    one = sorted(sources)[0]
    assert build_state(kb(), profile(), evs + answers(one, "W", T0 + timedelta(hours=1))).status(one) == "learning"
    assert build_state(kb(), profile(), evs + answers(GRAPHS, "W", T0 + timedelta(hours=1))).status(one) == "unknown"


def test_an_easy_last_topic_does_not_vouch_for_harder_ones_before_it():
    # NoSQL overview is the last database topic in teaching order but a level-1 one
    evs = answers("databases_sql.nosql_overview", "CCC", source="diagnostic")
    st = build_state(kb(), profile("sde_backend"), evs)
    assert st.status("databases_sql.relational_model") == "provisional"  # level 1, earlier
    assert st.status("databases_sql.transactions") == "unknown"  # level 3
    assert st.status("databases_sql.sql_queries") == "unknown"  # level 2


def test_grades_strong_is_provisional_weak_is_flagged_fail_is_nothing():
    course = next(c for c, topics in sorted(kb().course_topics.items()) if any(t.startswith("programming.") for t in topics))
    topics = sorted(kb().course_topics[course])
    strong = build_state(kb(), profile(grades={course: "B"}), [])
    assert all(strong.status(t) == "provisional" and strong.topics[t].basis == "grade" for t in topics)
    assert all(strong.topics[t].prior == P0_STRONG_GRADE for t in topics)
    assert strong.topic_level == {}
    weak = build_state(kb(), profile(grades={course: "C-"}), [])
    assert weak.topics == {} and set(weak.weak_grade) == set(topics) and weak.skip_first == {}
    d = build_state(kb(), profile(grades={course: "D"}), [])
    assert set(d.weak_grade) == set(topics)
    assert build_state(kb(), profile(grades={course: "F"}), []).evidence == {}
    # a grade vouches for the course's level, at most 2 for B or better and 1 for B- to D (docs/roadmap/semester-and-roadmap.md
    # 3.3, 7). A topic the bank can check is tested out at that level, so its modules up to it leave the roadmap while
    # the check is booked; any other is trusted at it. Neither counts as a level shown
    level = kb().course_topics[course]
    for grade, top in (("B", 2), ("B-", 1), ("C-", 1)):
        st = build_state(kb(), profile(grades={course: grade}), [])
        # B or better is a strong pass (provisional); B- to D a weak one, flagged
        assert (set(st.weak_grade) == set(topics)) is (top == 1)
        assert all((st.status(t) == "provisional") is (top == 2) for t in topics)
        vouched = {t: min(level[t], top) for t in topics}
        assert st.grade_level == vouched and st.topic_level == {}
        assert st.testing == {t: v for t, v in vouched.items() if t in kb().checkable}
        assert st.trusted == {t: v for t, v in vouched.items() if t not in kb().checkable}
    base = build_plan(kb(), profile(), [], TODAY)
    for grade, top in (("A", 2), ("C", 1)):
        plan = build_plan(kb(), profile(grades={course: grade}), [], TODAY)
        gone = set(base["modules"]) - set(plan["modules"])
        vouched = {m for m in gone if kb().modules[m].level <= min(level.get(kb().modules[m].topic_id, 0), top)}
        assert vouched and all(kb().modules[m].topic_id in topics for m in vouched)
        # a strong grade also makes the topic provisional, which covers its first module whatever its level
        assert all(kb().chain[kb().modules[m].topic_id][0].module_id == m for m in gone - vouched)
        booked = {e["task_id"] for d in plan["days"] for e in d["entries"] if e["kind"] == "extra"}
        assert {f"testout:{kb().modules[m].topic_id}" for m in vouched if kb().modules[m].topic_id in kb().checkable} <= booked
        assert verify(kb(), profile(grades={course: grade}), [], plan) == []
    # a failed grade vouches for nothing
    f = build_state(kb(), profile(grades={course: "F"}), [])
    assert f.grade_level == {} and f.testing == {} and f.trusted == {}


def test_the_reason_of_a_provisional_topic_says_what_was_tested():
    course = next(c for c, topics in sorted(kb().course_topics.items()) if any(t.startswith("programming.") for t in topics))
    topic = sorted(kb().course_topics[course])[0]
    graded = profile(grades={course: "B"})
    assert "Not tested here yet" in build_state(kb(), graded, []).why(topic)
    # one right answer in the skill check: still provisional, and the line must not say "not tested"
    st = build_state(kb(), graded, answers(topic, "C", source="diagnostic"))
    assert st.status(topic) == "provisional"
    assert "1 of 1 counted answer correct here so far" in st.why(topic) and "Not tested" not in st.why(topic)


def test_a_low_estimate_puts_a_review_of_the_prerequisite_in_front():
    sources = sorted({e.src for e in kb().edges if e.dst == GRAPHS})
    done = [
        {"type": "finished", "at": (T0 - timedelta(days=2, minutes=-i)).isoformat(), "module_id": m.module_id}
        for i, m in enumerate(m for src in sources for m in kb().chain[src])
    ]
    evs = done + answers(GRAPHS, "WWW")
    st = build_state(kb(), profile(), evs)
    assert GRAPHS in st.weak and GRAPHS not in st.recall
    plan = build_plan(kb(), profile(), evs, TODAY)
    reviews = {kb().modules[m].topic_id for m, info in plan["modules"].items() if info["kind"] == "review"}
    assert reviews == set(sources)
    assert verify(kb(), profile(), evs, plan) == []
    # one correct answer is not enough to clear it; an estimate back over 0.40 is
    assert GRAPHS in build_state(kb(), profile(), evs + answers(GRAPHS, "C", T0 + timedelta(hours=1))).weak
    assert GRAPHS not in build_state(kb(), profile(), evs + answers(GRAPHS, "CC", T0 + timedelta(hours=1))).weak


def test_a_missed_recheck_adds_one_review_of_the_topic():
    topic = "databases_sql.relational_model"
    chain = kb().chain[topic]
    done = [{"type": "finished", "at": (T0 + timedelta(minutes=30 + i)).isoformat(), "module_id": m.module_id} for i, m in enumerate(chain)]
    evs = answers(topic, "CCCC") + done + answers(topic, "W", T0 + timedelta(days=9), source="practice")
    st = build_state(kb(), profile(), evs)
    assert st.status(topic) == "learning" and topic in st.recall
    plan = build_plan(kb(), profile(), evs, TODAY + timedelta(days=9))
    repeats = [m for m, info in plan["modules"].items() if info["kind"] == "repeat"]
    assert repeats == [chain[-1].module_id]
    assert verify(kb(), profile(), evs, plan) == []


def test_replan_explains_a_skip_with_the_mastery_reason():
    prev = build_plan(kb(), profile(), [], TODAY)
    evs = answers(SQL, "CCC") + answers(SQL, "C", T0 + timedelta(minutes=5), kind="written")
    out = replan(kb(), profile(), evs, TODAY, prev)
    skipped = [c for c in out["shift"]["plan"]["changes"] if c["change"] == "skipped"]
    assert skipped and all(c["reason"].startswith("Mastered on") for c in skipped)
    assert verify(kb(), profile(), evs, out["shift"]["plan"]) == []


@pytest.mark.parametrize("goal", ["sde_entry_level", "sde_backend", "chemical_core_graduate_trainee"])
def test_every_goal_plans_and_verifies_with_mixed_evidence(goal):
    v = kb().variants[goal]
    topics = sorted((t for t in kb().topics.values() if t.skill_id in v.skills), key=lambda t: (t.skill_id, t.order))
    patterns = ["CCC", "CCCC", "WWW", "CWC", "CCCCC", "W", "CCCW"]
    evs: list[dict] = []
    for i, t in enumerate(topics):
        evs += answers(t.topic_id, patterns[i % len(patterns)], T0 + timedelta(hours=i), source="diagnostic" if i % 2 else "practice")
    for mode in ("full", "compress"):
        plan = build_plan(kb(), profile(goal), evs, TODAY, mode=mode)
        assert verify(kb(), profile(goal), evs, plan) == []


# ---------------------------------------------------------------- partial credit and the produce rule (docs/assessment/mastery-checks.md 2.4)


def test_partial_credit_matches_the_plan():
    from api.roadmap.evidence import bkt_soft, guess_slip

    assert bkt_soft(0.20, 1, 0.25, 0.10) == pytest.approx(bkt(0.20, True))  # s = 1 is exactly the old right
    assert bkt_soft(0.60, 0, 0.25, 0.10) == pytest.approx(bkt(0.60, False))  # s = 0 the old wrong
    assert bkt_soft(0.50, 0.65, 0.05, 0.10) == pytest.approx(0.67, abs=0.01)  # 65% on a written answer moves p up
    assert bkt_soft(0.20, 1, *guess_slip("mcq", 1)) == pytest.approx(0.491, abs=1e-3)  # the worked example, step 1
    assert guess_slip("mcq") == (0.25, 0.10) and guess_slip("mcq", 3) == (0.20, 0.12) and guess_slip("mcq", 2, "remember") == (0.30, 0.08)
    assert guess_slip("written") == (0.05, 0.10) and guess_slip("practical") == (0.03, 0.10)


def test_the_worked_example_masters_with_a_written_answer():
    ts = TopicState("t", needs_produce=True)
    for i, (lvl, action) in enumerate([(1, "remember"), (2, "apply"), (2, "understand")]):
        add_answer(ts, T0 + timedelta(minutes=i), True, "mcq", level=lvl, action=action)
    assert ts.p == pytest.approx(0.94, abs=0.01) and ts.status == "learning"
    weak = TopicState("t", needs_produce=True, p=ts.p, answers=3, correct=3, last=[True] * 3)
    add_answer(weak, T0 + timedelta(minutes=4), False, "written", score=0.25, level=3)
    assert weak.p == pytest.approx(0.88, abs=0.01) and weak.status == "learning"
    add_answer(ts, T0 + timedelta(minutes=4), True, "written", score=0.75, level=3, action="evaluate")
    assert ts.p == pytest.approx(0.98, abs=0.01) and ts.status == "mastered" and ts.shown == {"recognise", "explain"}


def test_four_easy_mcqs_no_longer_master_a_topic_with_written_items():
    ts = TopicState("t", needs_produce=True)
    for i in range(6):
        add_answer(ts, T0 + timedelta(minutes=i), True, "mcq", level=1)
    assert ts.p > 0.95 and ts.status == "learning"
    add_answer(ts, T0 + timedelta(minutes=7), True, "practical", score=0.9)
    assert ts.status == "mastered" and "do" in ts.shown


def test_confidence_marks_a_misconception_and_weakens_a_guess():
    sure = TopicState("t")
    add_answer(sure, T0, False, "mcq", confidence=2, question_id="q1")
    assert sure.misconception and sure.certain == [False]
    add_answer(sure, T0 + timedelta(minutes=1), True, "written", score=0.8)
    assert not sure.misconception  # explained right since
    lucky, known = TopicState("t"), TopicState("t")
    add_answer(lucky, T0, True, "mcq", confidence=0)
    add_answer(known, T0, True, "mcq", confidence=1)
    assert lucky.p < known.p


def test_prove_it_is_booked_at_085_and_again_only_after_a_failed_try():
    def booked(evs: list[dict]) -> list[str]:
        plan = build_plan(kb(), profile(), evs, TODAY)
        assert verify(kb(), profile(), evs, plan) == []
        return [e["task_id"] for d in plan["days"] for e in d["entries"] if e.get("task_id", "").startswith("prove:")]

    assert booked(answers(GRAPHS, "CC")) == []  # estimate under 0.85
    evs = answers(GRAPHS, "CCCC")
    assert booked(evs) == [f"prove:{GRAPHS}:1"]
    done = {"type": "finished", "at": (T0 + timedelta(days=1)).isoformat(), "seq": 99, "task_id": f"prove:{GRAPHS}:1"}
    assert booked(evs + [done]) == [f"prove:{GRAPHS}:2"]  # tried, not passed: once more
    passed = answers(GRAPHS, "C", T0 + timedelta(days=1), kind="practical")
    assert booked(evs + passed + [done]) == []
