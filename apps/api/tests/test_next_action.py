"""Strategy B9: one next-action score. Pure, no database."""

import pytest

from api import next_action as na
from api.next_action import Candidate


def test_weights_are_the_mean_of_the_two_handoff_rows() -> None:
    f010, f033 = (0.45, 0.35, 0.20, 0.15), (0.50, 0.20, 0.30, 0.10)
    assert (na.W_M, na.W_G, na.W_D, na.W_C) == pytest.approx(tuple((a + b) / 2 for a, b in zip(f010, f033, strict=True)))


def test_utility_formula_and_clip() -> None:
    assert na.utility(1, 1, 1, 0) == 1.0  # 0.475 + 0.275 + 0.25
    assert na.utility(0, 0, 0, 1) == 0.0  # clipped at 0
    assert na.utility(0.6, 0.8, 0.8, 0.5) == pytest.approx(0.475 * 0.6 + 0.275 * 0.8 + 0.25 * 0.8 - 0.125 * 0.5)


def test_bands() -> None:
    assert na.band(0.70) == "HIGH"
    assert na.band(0.6999) == "MEDIUM"
    assert na.band(0.45) == "MEDIUM"
    assert na.band(0.4499) == "LOW"


def test_gain_and_relevance() -> None:
    assert na.gain(None) == na.UNTESTED_GAIN
    assert na.gain(0.8) == pytest.approx(0.2)
    assert na.gain(0.4, stuck=True) == pytest.approx(0.3)
    assert na.relevance(0.62, "SHOULD") == pytest.approx(0.62)
    assert na.relevance(None, "MUST") == 1.0
    assert na.relevance(None, None) == 0.3
    assert na.relevance(0.9, "MUST", "semester") == na.COURSE_RELEVANCE


def test_exam_deadline_rises_near_the_exam() -> None:
    assert na.exam_deadline(None) == na.D_TODAY
    assert na.exam_deadline(30) == na.D_TODAY
    assert na.exam_deadline(0) == 1.0
    assert na.D_TODAY < na.exam_deadline(7) < 1.0


def test_cost_percentiles() -> None:
    assert na.cost_percentiles([30]) == [0.0]
    assert na.cost_percentiles([10, 20, 30]) == [0.0, 0.5, 1.0]
    assert na.cost_percentiles([10, 10, 40]) == [0.25, 0.25, 1.0]


def test_high_shows_one_action() -> None:
    out = na.decide([Candidate("a", "MUST module", 30, m=0.7, g=1.0, d=0.8), Candidate("b", "Optional", 30, m=0.3, g=0.3, d=0.8)])
    assert out["top"].id == "a" and out["band"] == "HIGH"
    assert out["second"] is None and not out["diagnostic"]
    assert [c["id"] for c in out["candidates"]] == ["a", "b"]


def test_medium_offers_the_runner_up() -> None:
    out = na.decide([Candidate("a", "x", 30, m=0.5, g=0.4, d=0.8), Candidate("b", "y", 40, m=0.5, g=0.3, d=0.8)])
    assert out["band"] == "MEDIUM"
    assert out["second"].id == "b"


def test_low_offers_a_diagnostic() -> None:
    out = na.decide([Candidate("a", "x", 30, m=0.1, g=0.3, d=0.1)])
    assert out["band"] == "LOW" and out["diagnostic"]


def test_started_work_wins_unless_clearly_beaten() -> None:
    started = Candidate("p", "half done", 30, m=0.3, g=0.6, d=na.D_PARTIAL, partial=True)
    close = Candidate("n", "a bit better", 30, m=0.5, g=0.6, d=na.D_TODAY)
    assert na.decide([close, started])["top"].id == "p"  # better, but not by the resume margin
    far = Candidate("f", "much better", 30, m=1.0, g=1.0, d=na.D_TODAY)
    assert na.decide([far, Candidate("p", "half done", 30, m=0.1, g=0.3, d=na.D_PARTIAL, partial=True)])["top"].id == "f"


def test_top_factors_name_the_biggest_contributions() -> None:
    c = Candidate("a", "x", 30, m=0.9, g=0.2, d=0.8)
    c.c = 0.0
    fs = na.factors(c)
    assert [f["factor"] for f in fs] == ["m", "d"]
    assert "90%" in fs[0]["text"]
    assert len(na.decide([c])["factors"]) == 2


def _act(ident: str, minutes: int, status: str = "upcoming", kind: str = "learn") -> dict:
    return {"id": ident, "title": ident, "minutes": minutes, "kind": kind, "category": "learning", "class": "MUST",
            "topic_id": None, "route": "/", "check": False, "status": status}


def test_the_next_step_follows_the_plans_order() -> None:
    """Today's goal work is in study order: a shorter step later in the day must not be picked before the first."""
    from datetime import date

    from api.routes.dashboard import _recommendation

    assessment = {"topics": []}
    acts = [_act("control_flow", 30), _act("functions", 30), _act("breaking_out_of_a_loop", 20)]
    rec = _recommendation(acts, [], date(2026, 12, 5), assessment, {}, {})
    assert rec is not None and rec["task"] == "control_flow"
    # once the first is done, the next in order
    acts[0]["status"] = "done"
    assert _recommendation(acts, [], date(2026, 12, 5), assessment, {}, {})["task"] == "functions"
    # started work still competes, wherever it sits
    acts[2]["status"] = "partial"
    assert _recommendation(acts, [], date(2026, 12, 5), assessment, {}, {})["task"] == "breaking_out_of_a_loop"
