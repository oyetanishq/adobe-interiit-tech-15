"""B5: a student whose days give the goal little time still gets a roadmap. Parts used to be at least 30 minutes with
no exception, so at 25 minutes a day nothing was ever placed, and at 40 a day a 90-minute module took 40, then waited
forever for a day that holds the other 50: every module after it went unplaced too."""

from __future__ import annotations

import pytest

from api.engine import kb
from api.roadmap.build import build_plan
from api.roadmap.verify import verify
from tests.test_evidence import TODAY, profile
from tests.test_several_goals import two_goals


def short(minutes: int, p: dict | None = None) -> dict:
    p = p or profile()
    p["hours"] = {"weekday_minutes": [minutes] * 7}
    p["goal"]["hard_date"] = "2027-12-31"
    return p


def parts(plan: dict) -> dict[str, list[int]]:
    out: dict[str, list[int]] = {}
    for d in plan["days"]:
        for e in d["entries"]:
            if e["kind"] != "semester" and e.get("part"):
                out.setdefault(e.get("module_id") or e.get("task_id") or e["title"], []).append(e["minutes"])
    return out


@pytest.mark.parametrize("minutes", [25, 40])
def test_every_module_is_placed_on_short_days(minutes: int) -> None:
    p = short(minutes)
    plan = build_plan(kb(), p, [], TODAY)
    assert plan["status"] == "fits" and plan["unplaced"] == []
    assert verify(kb(), p, [], plan) == []
    floor = min(30, minutes)
    for mid, ms in parts(plan).items():
        assert all(m >= floor for m in ms[:-1]), f"{mid}: a part shorter than {floor} min before the last one ({ms})"


def test_capacity_counts_only_minutes_a_part_fits_in() -> None:
    # 40 a day: class days give the goal 20 minutes, too short for a part, so they are not room for goal work
    from datetime import date, timedelta

    from api.roadmap.daycap import day_info

    p = short(40)
    plan = build_plan(kb(), p, [], TODAY)
    goal, d = [], TODAY
    while d <= date.fromisoformat(p["goal"]["hard_date"]):
        goal.append(day_info(kb(), p, d).goal)
        d += timedelta(days=1)
    assert 0 < min(g for g in goal if g) < 30
    assert plan["summary"]["goal_capacity_minutes"] == sum(g for g in goal if g >= 30) < sum(goal)


def test_several_goals_on_short_days() -> None:
    p = short(40, two_goals())
    p["goals"][0]["hard_date"] = "2027-12-31"
    plan = build_plan(kb(), p, [], TODAY)
    assert plan["unplaced"] == [] and verify(kb(), p, [], plan) == []
