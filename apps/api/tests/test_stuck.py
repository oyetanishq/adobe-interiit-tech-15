"""Strategy B12: measured gain around an intervention (F-024) and the escalation order. Pure, no database."""

from datetime import date, datetime, timedelta

import pytest

from api import stuck
from api.stuck import Answer, Intervention

T0 = datetime(2026, 11, 1, 10, 0)


def test_beta_smoothed_mean() -> None:
    assert stuck.mu(0, 0) == 0.5
    assert stuck.mu(3, 4) == pytest.approx(4 / 6)


def test_bands() -> None:
    assert stuck.judge(1, 5, 4, 5)["band"] == stuck.IMPROVED  # 2/7 -> 5/7
    assert stuck.judge(2, 5, 2, 5)["band"] == stuck.NO_GAIN
    assert stuck.judge(4, 5, 1, 5)["band"] == stuck.WORSENED
    r = stuck.judge(1, 3, 2, 3)  # 2/5 -> 3/5: +0.20
    assert r["delta"] == pytest.approx(0.2) and r["band"] == stuck.IMPROVED


def test_band_thresholds_exactly() -> None:
    # n = 8 each side: one more right moves mu by exactly 0.1
    assert stuck.judge(4, 8, 4, 8)["band"] == stuck.NO_GAIN
    assert stuck.judge(4, 8, 5, 8)["band"] == stuck.INCONCLUSIVE  # +0.10
    assert stuck.judge(4, 8, 3, 8)["band"] == stuck.WORSENED  # -0.10
    assert stuck.judge(2, 8, 4, 8)["band"] == stuck.IMPROVED  # +0.20


def test_needs_three_each_side() -> None:
    assert not stuck.judge(0, 2, 3, 3)["enough"]
    assert stuck.judge(0, 3, 3, 3)["enough"]


def _answers(start: datetime, pattern: str, context: str = "practice") -> list[Answer]:
    return [Answer(start + timedelta(minutes=i), ch == "1", context) for i, ch in enumerate(pattern)]


def test_measure_windows_do_not_overlap() -> None:
    a = _answers(T0, "0101") + _answers(T0 + timedelta(days=1), "0010") + _answers(T0 + timedelta(days=2), "1111")
    ivs = [Intervention(T0 + timedelta(hours=12), "worked example"), Intervention(T0 + timedelta(days=1, hours=12), "worked example")]
    first, second = stuck.measure(a, ivs)
    assert (first["c_pre"], first["n_pre"], first["c_post"], first["n_post"]) == (2, 4, 1, 4)
    assert (second["c_pre"], second["n_pre"], second["c_post"], second["n_post"]) == (1, 4, 4, 4)
    assert second["band"] == stuck.IMPROVED


def test_a_practice_sets_own_answers_count_on_neither_side() -> None:
    done = T0 + timedelta(days=1)
    a = _answers(T0, "000") + _answers(done - timedelta(minutes=10), "111", "checkpoint") + _answers(done + timedelta(hours=1), "000")
    (r,) = stuck.measure(a, [Intervention(done, "practice set")])
    assert (r["n_pre"], r["c_pre"], r["n_post"], r["c_post"]) == (3, 0, 3, 0)


def _no_gain(day: int) -> dict:
    return {**stuck.judge(1, 4, 1, 4), "at": (T0 + timedelta(days=day)).isoformat(), "method": "worked example"}


def test_escalation_needs_two_measured_failures() -> None:
    today = date(2026, 11, 20)
    assert stuck.step([_no_gain(1)], False, {}, today) is None
    thin = {**stuck.judge(1, 2, 1, 4), "at": T0.isoformat(), "method": "worked example"}
    assert stuck.step([_no_gain(1), thin], False, {}, today) is None  # n_pre < 3 doesn't count
    assert stuck.step([_no_gain(1), _no_gain(2)], False, {}, today) == 0
    assert stuck.step([_no_gain(1), _no_gain(2)], True, {}, today) is None  # mastered since


def test_an_improvement_resets_the_count() -> None:
    better = {**stuck.judge(1, 4, 4, 4), "at": T0.isoformat(), "method": "worked example"}
    assert stuck.step([_no_gain(1), better, _no_gain(3)], False, {}, date(2026, 11, 20)) is None


def test_escalation_order_resource_circle_mentor() -> None:
    today = date(2026, 11, 20)
    two = [_no_gain(1), _no_gain(2)]
    assert stuck.STEPS == ["resource", "circle", "mentor"]
    assert stuck.step(two, False, {}, today) == 0
    # a further failed method moves one step on
    assert stuck.step([*two, _no_gain(3)], False, {}, today) == 1
    # or a week after a step was offered without mastery
    assert stuck.step(two, False, {0: today - timedelta(days=2)}, today) == 0
    assert stuck.step(two, False, {0: today - timedelta(days=7)}, today) == 1
    assert stuck.step(two, False, {0: today - timedelta(days=20), 1: today - timedelta(days=8)}, today) == 2
    # and it never goes past the mentor
    assert stuck.step([*two, _no_gain(3), _no_gain(4), _no_gain(5)], False, {2: today - timedelta(days=30)}, today) == 2


def test_advice_never_sends_to_the_buddy_chat() -> None:
    ev = stuck.summary([_no_gain(1), _no_gain(2)])
    assert "1 of 4 right before, 1 of 4 after" in ev
    hrefs = [stuck.advice(k, "Joins", ev, {"title": "Joins II", "href": "/journey?module=m2"})["href"] for k in stuck.STEPS]
    assert hrefs == ["/journey?module=m2", "/study-circles", "/mastery"]
    assert all("/buddy" not in h for h in hrefs)
    assert ev in stuck.advice("mentor", "Joins", ev, None)["text"]
    assert "worked example" in stuck.advice("resource", "Joins", ev, None)["text"]  # says it is not more of the same
