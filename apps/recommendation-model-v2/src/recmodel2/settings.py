"""v2's own tunable numbers. Every value is a starting value (marked * in plan.md), not a finding.

They live under the "v2" key of the policy, next to v1's numbers, so one policy object carries both.
seed/policy.json overrides any of them.
"""

from __future__ import annotations

import copy

V2_DEFAULTS: dict = {
    # Bayesian knowledge tracing, one estimate per student, topic and level
    "bkt": {
        "guess": 0.25,  # four options
        "slip": 0.10,
        "learn": 0.15,  # the same for every student (Koedinger et al. 2023)
        "prior_none": 0.30,  # no evidence yet
        "prior_claim": 0.50,  # the student says they know it; the check quiz decides
        "prior_shown": 0.95,  # a grade or an outside score already supports the level
        "mastered": 0.95,  # Corbett and Anderson's criterion
        "weak": 0.40,
        "prereq_low": 0.60,  # a tested prerequisite under this is taken as the cause of a weak result
    },
    "quiz": {
        "topic_questions": 5,
        "mixed_questions": 8,
        "check_questions": 3,
        "practice_questions": 5,
        "minutes_per_question": 2,
        "max_repairs": 2,  # weak results per topic before it is flagged for a person
        "max_gap_weeks": 1,  # a quiz sits at most this many weeks after the work it tests
        "bank_target": 15,  # questions wanted per topic and level
    },
    "solver": {
        "enabled": True,
        "deterministic_time": 0.5,  # CP-SAT's machine-independent budget for each objective
        "wall_seconds": 60.0,  # a safety stop that should never be reached before the budget above
        "encodings": ["step"],  # "step", "assign", or both in the order to try them
    },
    # which prerequisite edges block. A model-proposed edge never blocks until a person changes its status.
    "blocking_statuses": ["approved", "draft"],
}


def with_v2(policy: dict) -> dict:
    """The policy with every v2 number present."""
    merged = copy.deepcopy(V2_DEFAULTS)
    given = policy.get("v2") or {}
    for key, value in given.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key].update(value)
        else:
            merged[key] = value
    out = dict(policy)
    out["v2"] = merged
    return out
