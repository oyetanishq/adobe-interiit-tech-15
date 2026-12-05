"""The exam pause (docs/roadmap/exam-pause.md): no roadmap tasks before and during exams, a rest after, then a ramp back."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import pytest

from api.engine import kb
from api.roadmap.build import check_profile
from api.roadmap.daycap import day_info, pause
from api.roadmap.kb import KBError

ON = {"on": True, "before": 7, "rest": 2, "ramp": 5}


def profile(**more: Any) -> dict[str, Any]:
    return {"hours": {"weekday_minutes": [120] * 7}, "include_semester": False, "breaks": [], "exam_pause": ON, **more}


def endsem() -> tuple[date, date]:
    return kb().terms[0].endsem


def test_no_roadmap_tasks_a_week_before_and_during_exams() -> None:
    a, b = endsem()
    p = profile()
    assert day_info(kb(), p, a - timedelta(days=8)).goal > 0  # eight days before: a normal day
    for d in (a - timedelta(days=7), a - timedelta(days=1), a, b):
        info = day_info(kb(), p, d)
        assert info.goal == 0 and info.kind in ("exam_prep", "exam"), d


def test_two_rest_days_then_a_ramp_back_to_full_time() -> None:
    _, b = endsem()
    p = profile()
    rest = [day_info(kb(), p, b + timedelta(days=k)) for k in (1, 2)]
    assert all(d.base == 0 and d.kind == "exam_rest" for d in rest)  # no study at all
    ramp = [day_info(kb(), p, b + timedelta(days=2 + k)).goal for k in range(1, 6)]
    full = day_info(kb(), {**p, "exam_pause": {"on": False}}, b + timedelta(days=3)).goal
    assert ramp == sorted(ramp) and 0 < ramp[0] < full and ramp[-1] < full  # grows, starting near a third
    assert abs(ramp[0] - full / 3) <= 5
    assert pause(kb(), p, b + timedelta(days=8)) is None  # a week after the exam: back to normal


def test_turned_off_it_changes_nothing() -> None:
    a, _ = endsem()
    off = profile(exam_pause={"on": False, "before": 7, "rest": 2, "ramp": 5})
    assert pause(kb(), off, a - timedelta(days=7)) is None
    assert day_info(kb(), off, a - timedelta(days=7)) == day_info(kb(), {k: v for k, v in off.items() if k != "exam_pause"}, a - timedelta(days=7))


def test_the_students_own_exam_pauses_like_an_institute_one() -> None:
    a, b = endsem()
    own = (b + timedelta(days=40), b + timedelta(days=41))  # well clear of the institute's exams
    p = profile(breaks=[{"from": own[0].isoformat(), "to": own[1].isoformat(), "kind": "exam", "reason": "GATE"}])
    assert day_info(kb(), p, own[0] - timedelta(days=3)).goal == 0
    assert day_info(kb(), p, own[1] + timedelta(days=1)).kind == "exam_rest"
    assert day_info(kb(), p, own[1] + timedelta(days=3)).kind == "ramp"


def test_a_vacation_comes_back_gradually_but_has_no_stop_before() -> None:
    _, b = endsem()
    start, end = b + timedelta(days=60), b + timedelta(days=66)
    p = profile(breaks=[{"from": start.isoformat(), "to": end.isoformat(), "reason": "vacation"}])
    assert pause(kb(), p, start - timedelta(days=2)) is None
    assert day_info(kb(), p, start).kind == "off"
    after = day_info(kb(), p, end + timedelta(days=1))
    assert after.kind == "ramp" and 0 < after.goal < 120


def test_settings_and_exam_breaks_are_checked() -> None:
    with pytest.raises(KBError):
        check_profile(kb(), profile(breaks=[{"from": "2027-01-01", "to": "2027-01-02", "kind": "party"}]))
    with pytest.raises(KBError):
        check_profile(kb(), profile(exam_pause={"on": True, "before": 90, "rest": 2, "ramp": 5}))


def test_one_set_of_limits_and_the_default_is_on() -> None:
    """B9: Profile allowed rest up to 14 and ramp up to 21, the engine 30 for each; a missing setting meant "off"."""
    from api.roadmap.daycap import PAUSE_DEFAULT, PAUSE_MAX
    from api.roadmap.kb import KBError
    from api.routes.profile import ExamPauseIn

    assert PAUSE_DEFAULT == {"on": True, "before": 7, "rest": 2, "ramp": 5}
    for k, top in PAUSE_MAX.items():
        ExamPauseIn(**{**PAUSE_DEFAULT, k: top})
        with pytest.raises(ValueError):
            ExamPauseIn(**{**PAUSE_DEFAULT, k: top + 1})
        p = {**profile(), "exam_pause": {**PAUSE_DEFAULT, k: top + 1}}
        with pytest.raises(KBError, match="between 0 and"):
            check_profile(kb(), p)
