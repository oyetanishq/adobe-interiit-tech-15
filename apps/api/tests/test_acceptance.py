"""Suggestion acceptance (strategy B2, handoff F-077): Beta(1,1) smoothing, 30-day decay, 5 effective decisions."""

from api.tools import acceptance_bands


def test_needs_five_effective_decisions() -> None:
    assert acceptance_bands([("add_test", False, 0)] * 4)["add_test"]["band"] == "UNKNOWN"


def test_bands_follow_the_handoff_cut_points() -> None:
    # 4 of 5 accepted today: (1 + 4) / (2 + 5) = 0.714, PREFERRED (the handoff's F-036/F-077 example)
    five = [("choose_elective", True, 0)] * 4 + [("choose_elective", False, 0)]
    assert acceptance_bands(five)["choose_elective"] == {"mu": 0.714, "n_eff": 5.0, "band": "PREFERRED"}
    assert acceptance_bands([("add_test", False, 0)] * 6)["add_test"]["band"] == "AVOID"
    mixed = [("set_hours", True, 0)] * 3 + [("set_hours", False, 0)] * 3
    assert acceptance_bands(mixed)["set_hours"]["band"] == "MIXED"


def test_old_decisions_fade() -> None:
    old = [("add_test", False, 90)] * 6  # three months ago: weight e^-3 each, far under five
    assert acceptance_bands(old)["add_test"]["band"] == "UNKNOWN"
