"""Tunable numbers. Every value here is a starting value from plan.txt (marked * there)."""

from __future__ import annotations

import json
from pathlib import Path

DEFAULTS: dict = {
    # share of a day's self-study minutes that goes to semester courses
    "semester_share_teaching": 0.5,
    "exam_prep_days": 5,
    "semester_block_minutes": 60,
    # pace
    "pace_min_modules": 5,
    "pace_window": 10,
    "pace_min": 0.7,
    "pace_max": 1.5,
    "idle_ratio": 3.0,
    # buffer: needed + max(z * sqrt(sum var), share * needed) <= capacity
    "buffer_z": 1.28,
    "buffer_min_share": 0.10,
    "default_spread": 0.30,
    "min_spread": 0.05,
    # compress
    "one_shot_floor": 0.40,
    "must_cut": 75,
    "should_cut": 50,
    # how strong a pass is, and the level it vouches for (capped by the course's level; tested out or trusted,
    # roadmap/state.py): 2 also makes the course's topics provisional and raises their starting estimate, 1 is a weak
    # pass (flagged), 0 or missing is no evidence. Mastery itself is in evidence.py
    "grade_levels": {"A*": 2, "A": 2, "A-": 2, "B": 2, "B-": 1, "C": 1, "C-": 1, "D": 1},
    # smallest piece a module may be split into across days
    "min_part_minutes": 30,
    # search limits for the "what would make it fit" options
    "max_extra_minutes_per_day": 360,
    "max_extra_days": 365,
}


def load_policy(path: Path | None) -> dict:
    policy = json.loads(json.dumps(DEFAULTS))
    if path is not None and path.exists():
        policy.update(json.loads(path.read_text()))
    return policy


def r5(x: float) -> int:
    """Round minutes to the nearest 5."""
    return int((x + 2.5) // 5) * 5


def class_of(weight: int, policy: dict) -> str:
    if weight >= policy["must_cut"]:
        return "MUST"
    if weight >= policy["should_cut"]:
        return "SHOULD"
    return "COULD"
