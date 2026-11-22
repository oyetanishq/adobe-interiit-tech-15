import json
import random
from datetime import date

import pytest

from conftest import CALENDAR, COURSES, GOALS, MODULES, PREREQS, write_kb
from recmodel.daycap import day_info
from recmodel.enrol import enrolment
from recmodel.kb import KBError, load_kb
from recmodel.state import build_state


def test_fixture_loads_and_derives_module_prerequisites(kb):
    # inside a topic each module needs the one before it
    assert kb.prereqs["prog.functions.b"] == ("prog.functions.a",)
    # a topic edge attaches to the first module of the later topic
    assert "prog.functions.b" in kb.prereqs["algo.arrays.a"]
    assert kb.dependents["net.layers.a"] == ("web.http.a",)


@pytest.mark.parametrize(
    "change, code",
    [
        ({"files": {"modules.csv": MODULES + "x.y,nope.topic,Bad,1,60,1,,,draft\n"}}, "UNKNOWN_TOPIC"),
        ({"files": {"modules.csv": MODULES.replace("Variables,1,60", "Variables,9,60")}}, "BAD_LEVEL"),
        ({"files": {"modules.csv": MODULES.replace("Variables,1,60", "Variables,1,0")}}, "BAD_MINUTES"),
        ({"files": {"prerequisites.csv": PREREQS + "algo.arrays,prog.functions,2,draft\n"}}, "PREREQ_CYCLE"),
        ({"goals": json.loads(json.dumps(GOALS).replace('"necessity": 60', '"necessity": 80'))}, "IMPORTANCE_MISMATCH"),
        ({"calendar": json.loads(json.dumps(CALENDAR).replace("2025-09-15", "2025-12-15"))}, "BAD_CALENDAR"),
        ({"calendar": json.loads(json.dumps(CALENDAR).replace('"odd"', '"autumn"'))}, "BAD_CALENDAR"),
        ({"files": {"courses.csv": COURSES.replace("E5-A,x,5,Catalysis,3-0-0,9,option,E5", "E5-A,x,5,Catalysis,3-0-0,9,option,C5")}}, "BAD_ELECTIVE"),
        ({"files": {"courses.csv": COURSES.replace("Plant design,3-0-0,9,core", "Plant design,3-0-0,9,main")}}, "BAD_COURSE_KIND"),
    ],
)
def test_broken_seed_is_rejected_with_a_named_error(tmp_path, change, code):
    with pytest.raises(KBError) as err:
        load_kb(write_kb(tmp_path / "kb", **change))
    assert err.value.code == code


def test_day_kinds_and_shares(kb, profile):
    def day(iso):
        return day_info(kb, profile, date.fromisoformat(iso))

    teaching = day("2025-08-05")
    assert (teaching.kind, teaching.base, teaching.semester, teaching.goal) == ("teaching", 180, 90, 90)
    weekend = day("2025-08-09")
    assert (weekend.kind, weekend.base, weekend.semester) == ("weekend", 300, 150)
    assert day("2025-09-12").kind == "exam_prep" and day("2025-09-12").goal == 0
    assert day("2025-09-16").kind == "exam" and day("2025-09-16").goal == 0
    recess = day("2025-10-07")
    assert (recess.kind, recess.semester, recess.goal) == ("recess", 0, 300)
    after = day("2025-11-25")
    assert (after.kind, after.semester, after.goal) == ("break", 0, 300)


def test_a_term_with_no_courses_takes_no_semester_share(kb, profile):
    profile["semester"] = 9  # past the last semester in the catalogue
    enrolled = enrolment(kb, profile, date(2025, 8, 5))
    assert enrolled == {"T1": []}
    assert day_info(kb, profile, date(2025, 8, 5), enrolment=enrolled).semester == 0


def test_grade_supports_at_most_level_two_and_a_weak_pass_less(kb, profile):
    profile["grades"] = {"P1": "A"}
    assert build_state(kb, profile, []).level("prog.basics") == 2
    profile["grades"] = {"P1": "D"}
    assert build_state(kb, profile, []).level("prog.basics") == 1
    profile["grades"] = {"P1": "F"}
    assert build_state(kb, profile, []).level("prog.basics") == 0


def test_finishing_a_module_is_exposure_not_mastery(kb, profile):
    events = [
        {"type": "started", "module_id": "algo.arrays.a", "at": "2025-08-04T18:00:00"},
        {"type": "finished", "module_id": "algo.arrays.a", "at": "2025-08-04T20:00:00"},
    ]
    st = build_state(kb, profile, events)
    assert st.level("algo.arrays") == 0
    assert st.exposure["algo.arrays"] == 2
    assert "algo.arrays.a" in st.finished_at


def test_scores_set_the_level_and_outrank_a_grade(kb, profile):
    profile["grades"] = {"P1": "A"}
    strong = [{"type": "score", "topic_id": "algo.arrays", "level": 3, "score": 0.85, "at": "2025-08-10T10:00:00"}]
    assert build_state(kb, profile, strong).level("algo.arrays") == 3
    weak = [{"type": "score", "topic_id": "prog.basics", "level": 2, "score": 0.2, "at": "2025-08-10T10:00:00"}]
    st = build_state(kb, profile, weak)
    assert st.level("prog.basics") == 1 and st.weak["prog.basics"][0] == 2
    middling = [{"type": "score", "topic_id": "prog.basics", "level": 2, "score": 0.6, "at": "2025-08-10T10:00:00"}]
    assert build_state(kb, profile, middling).level("prog.basics") == 2
    # every item keeps its source
    assert {e["source"] for e in st.evidence["prog.basics"]} == {"grade", "score"}


def _done(module_id, day, minutes):
    return [
        {"type": "started", "module_id": module_id, "at": f"2025-08-{day:02d}T18:00:00"},
        {"type": "finished", "module_id": module_id, "at": f"2025-08-{day:02d}T18:00:00", "spent_minutes": minutes},
    ]


def test_pace_needs_five_modules_then_follows_the_median_within_limits(kb, profile):
    slow = ["prog.basics.a", "prog.basics.b", "prog.functions.a", "prog.functions.b", "algo.arrays.a"]
    four = [e for i, m in enumerate(slow[:4]) for e in _done(m, i + 4, kb.modules[m].minutes * 1.3)]
    assert build_state(kb, profile, four).pace == 1000
    five = [e for i, m in enumerate(slow) for e in _done(m, i + 4, kb.modules[m].minutes * 1.3)]
    assert build_state(kb, profile, five).pace == 1300
    very_slow = [e for i, m in enumerate(slow) for e in _done(m, i + 4, kb.modules[m].minutes * 2.5)]
    assert build_state(kb, profile, very_slow).pace == 1500


def test_a_very_long_gap_is_idle_time_not_slowness(kb, profile):
    events = [
        {"type": "started", "module_id": "prog.basics.a", "at": "2025-08-04T18:00:00"},
        {"type": "finished", "module_id": "prog.basics.a", "at": "2025-08-06T18:00:00"},
    ]
    assert build_state(kb, profile, events).ratios == []


def test_event_order_does_not_change_the_state(kb, profile):
    events = [e for i, m in enumerate(["prog.basics.a", "prog.basics.b", "prog.functions.a"]) for e in _done(m, i + 4, 100)]
    events.append({"type": "score", "topic_id": "algo.arrays", "level": 2, "score": 0.9, "at": "2025-08-09T10:00:00"})
    events.append({"type": "claim", "module_id": "web.http.a", "at": "2025-08-09T11:00:00"})
    base = build_state(kb, profile, events).summary()
    for seed in range(5):
        shuffled = events[:]
        random.Random(seed).shuffle(shuffled)
        assert build_state(kb, profile, shuffled).summary() == base
