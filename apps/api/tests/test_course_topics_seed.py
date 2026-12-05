"""The shipped seed's course -> topic map (data/knowledge_base/course_topics.csv), loaded on its own: the other engine
tests run on the old fixture catalogue. Skipped when the seed folder is not there (data/ is not in git)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from api.roadmap.build import build_plan
from api.roadmap.kb import load_kb
from api.roadmap.state import build_state
from api.roadmap.verify import verify
from tests.test_evidence import profile

ROADMAP = Path(os.environ["SEED_DIR"]).parent / "knowledge_base"
pytestmark = pytest.mark.skipif(not (ROADMAP / "course_topics.csv").exists(), reason="no shipped seed (data/ is not in git)")
GOAL = "chemical:foundations"


@pytest.fixture(scope="module")
def seed():
    return load_kb(ROADMAP)


def test_the_seed_maps_courses_to_whole_topics(seed) -> None:
    """B2: with no map, grades never set a starting point and the semester never took a topic off the goal."""
    assert len(seed.course_topics) >= 40
    for cid, topics in seed.course_topics.items():
        assert cid in seed.courses
        for tid, level in topics.items():
            assert level == seed.topics[tid].level, f"{cid} covers {tid} to {level}, not the whole topic"


def test_a_strong_grade_sets_the_start_and_a_weak_one_flags(seed) -> None:
    course = "CH3-01"  # Numerical Techniques: numerical topics the chemical foundations need
    topics = set(seed.course_topics[course]) & seed.variants[GOAL].only_topics
    assert topics
    strong = build_state(seed, profile(GOAL, grades={course: "A"}), [])
    assert all(strong.status(t) == "provisional" and strong.topics[t].basis == "grade" for t in topics)
    weak = build_state(seed, profile(GOAL, grades={course: "C-"}), [])
    assert topics <= set(weak.weak_grade) and not weak.skip_first
    p = profile(GOAL, grades={course: "A"})
    assert verify(seed, p, [], build_plan(seed, p, [], seed.terms[0].teaching_start)) == []
