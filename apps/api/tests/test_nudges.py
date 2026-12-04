"""Strategy B13: the missing nudges. Pure parts: window stages, the student's clock, the lighter-day move."""

from dataclasses import dataclass
from datetime import date, datetime, timezone

from api import lighter, proactive
from api.proactive import asleep, local_minutes, stage, student_zone


def test_window_stages() -> None:
    assert stage(30) is None
    assert stage(14) == 14
    assert stage(10) == 14  # a student first seen 10 days out still gets the two-week nudge
    assert stage(3) == 3
    assert stage(1) == 3
    assert stage(0) is None  # open today: the semester pop-up takes over


def test_new_families_have_a_priority() -> None:
    for family in ("window", "escalate", "pattern"):
        assert family in proactive.PRIORITY
    assert proactive.PRIORITY.index("escalate") < proactive.PRIORITY.index("stuck")


def test_quiet_hours_follow_the_students_timezone() -> None:
    utc = datetime(2026, 12, 1, 20, 0, tzinfo=timezone.utc)  # 01:30 the next day in India
    india = {"bedtime": 23 * 60, "wake": 7 * 60, "tz": "Asia/Kolkata"}
    assert local_minutes(india, utc) == 90
    assert asleep(india, local_minutes(india, utc))
    london = {**india, "tz": "Europe/London"}
    assert local_minutes(london, utc) == 20 * 60
    assert not asleep(london, local_minutes(london, utc))


def test_unknown_timezone_falls_back_to_india_not_the_server() -> None:
    # B20: the server runs in UTC, so its clock put a student in India 5.5 hours behind
    utc = datetime(2026, 12, 1, 20, 0, tzinfo=timezone.utc)  # 01:30 in India
    for routine in (None, {}, {"tz": "Not/AZone"}, {"tz": 5}):
        assert local_minutes(routine, utc) == 90
    assert student_zone({"tz": "Not/AZone"}) is None


@dataclass
class _Day:
    goal: int
    kind: str = "weekend"
    base: int = 0
    semester: int = 0


def _plan() -> dict:
    def g(mid: str, cls: str, minutes: int = 30, part: str | None = None) -> dict:
        e = {"kind": "goal", "topic_id": "t", "module_id": mid, "title": mid.upper(), "minutes": minutes, "class": cls}
        return {**e, "part": part} if part else e

    day = lambda d, entries, goal=60: {"date": d, "kind": "teaching", "minutes": {"available": goal + 30, "semester": 30, "goal": goal}, "entries": entries}  # noqa: E731
    days = [
        day("2026-12-01", [{"kind": "semester", "unit_id": "u1", "title": "Course", "minutes": 30}, g("must1", "MUST"), g("opt1", "COULD")]),
        day("2026-12-02", [g("dep1", "COULD"), g("must2", "MUST")]),
        day("2026-12-03", [g("opt2", "SHOULD")]),
    ]
    mods = {m: {"form": "full", "minutes": 30, "class": c, "weight": 0.3, "first_day": None, "last_day": None} for m, c in [("must1", "MUST"), ("opt1", "COULD"), ("dep1", "COULD"), ("must2", "MUST"), ("opt2", "SHOULD")]}
    return {"today": "2026-12-01", "hard_date": "2026-12-20", "days": days, "modules": mods, "summary": {"finish_date": "2026-12-03"}, "changes": [], "fingerprint": "fp"}


def test_lighter_day_moves_optional_work_and_its_dependents_after_the_rest() -> None:
    plan = _plan()
    out = lighter.defer(plan, date(2026, 12, 1), {"opt1": ["dep1"]}, lambda d: _Day(goal=60))
    assert out is not None
    new, moved = out
    by = {d["date"]: [e.get("module_id") or e.get("unit_id") for e in d["entries"]] for d in new["days"]}
    assert by["2026-12-01"] == ["u1", "must1"]  # course work and the MUST module stay
    assert by["2026-12-02"] == ["must2"]
    # opt1 and the module that needs it go after the last kept goal work, in order, into free minutes
    assert by["2026-12-03"] == ["opt2", "opt1"]
    assert by["2026-12-04"] == ["dep1"]
    assert [e["module_id"] for e in moved] == ["opt1", "dep1"]
    assert new["modules"]["opt1"]["first_day"] == "2026-12-03" and new["summary"]["finish_date"] == "2026-12-04"
    assert {c["module_id"] for c in new["changes"]} == {"opt1", "dep1"}
    assert plan["days"][0]["entries"][2]["module_id"] == "opt1", "the input plan is not changed"


def test_lighter_day_keeps_work_a_must_module_needs() -> None:
    assert lighter.defer(_plan(), date(2026, 12, 1), {"opt1": ["must2"]}, lambda d: _Day(goal=60)) is None


def test_lighter_day_needs_room_before_the_goal_date() -> None:
    assert lighter.defer(_plan(), date(2026, 12, 1), {}, lambda d: _Day(goal=0)) is not None  # day 3 has room
    plan = _plan()
    plan["hard_date"] = "2026-12-02"
    assert lighter.defer(plan, date(2026, 12, 1), {}, lambda d: _Day(goal=0)) is None
