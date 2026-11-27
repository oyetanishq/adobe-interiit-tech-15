"""Mastery maths against the FORK P0 handoff's numerical QA vectors."""

import pytest

from api.mastery import band, bkt, gap_band


def test_bkt_matches_handoff_f005():
    # p=.20, one correct answer -> .5765 (P0 Numerical QA, F-005)
    assert bkt(0.20, True) == pytest.approx(0.576470588, abs=1e-9)


def test_bkt_wrong_answer_lowers_the_estimate():
    assert bkt(0.6, False) < 0.6


def test_ready_needs_three_items():
    assert band(0.9, 2) == "PROVISIONAL"
    assert band(0.9, 3) == "READY"
    assert band(0.5, 1) == "DEVELOPING"
    assert band(0.1, 4) == "LOW"
    assert band(None, 0) == "UNKNOWN"


def test_gap_bands_follow_f065():
    assert gap_band(0.28) == "MODERATE"
    assert gap_band(0.5) == "LARGE"
    assert gap_band(0.1) == "SMALL"
    assert gap_band(None) == "UNKNOWN"
