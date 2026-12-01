"""Fact states and policy freshness (strategy B16; handoff F-049, F-081, F-083). Pure: no database."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from api import eligibility as el
from api import freshness as fr
from api import official
from api.engine import kb
from api.roadmap.kb import KBError, _meta

TODAY = date(2026, 12, 1)


@pytest.mark.parametrize(
    ("age", "band"),
    [(0, "RECENT"), (29, "RECENT"), (30, "REVIEW_SOON"), (91, "REVIEW_SOON"), (92, "REVIEW_NOW"), (400, "REVIEW_NOW")],
)
def test_freshness_bands(age: int, band: str) -> None:
    # F = exp(-age/180): 0.85 falls between day 29 and 30, 0.60 between day 91 and 92
    f = fr.freshness(TODAY - timedelta(days=age), TODAY)
    assert f["band"] == band and f["age_days"] == age


def test_undated_is_its_own_band() -> None:
    assert fr.freshness(None, TODAY)["band"] == "UNDATED"
    assert fr.band(None) == "UNDATED" and fr.band(0.85) == "RECENT" and fr.band(0.6) == "REVIEW_SOON" and fr.band(0.5999) == "REVIEW_NOW"


def test_validity_is_a_hard_predicate() -> None:
    a, b = date(2025, 7, 1), date(2026, 6, 30)
    assert fr.validity(a, b, date(2026, 1, 1))["status"] == "VALID"
    assert fr.validity(a, b, a)["status"] == "VALID" and fr.validity(a, b, b)["status"] == "VALID"
    assert fr.validity(a, b, date(2026, 7, 1))["status"] == "BLOCK"
    assert fr.validity(a, b, date(2025, 6, 30))["status"] == "BLOCK"
    assert fr.validity(a, b, date(2026, 1, 1), superseded_by="v2")["status"] == "BLOCK"  # a newer version exists
    assert fr.validity(None, None, TODAY)["status"] == "UNKNOWN"
    assert fr.validity(a, None, TODAY)["status"] == "VALID"  # open-ended


def test_blocked_or_old_rule_is_stale_and_never_asserted() -> None:
    verified = "Academic Regulations 2024, clause 7.3"
    fresh = el.provenance(verified, meta={"valid_from": "2025-07-01", "valid_to": "2027-06-30", "checked": "2026-11-20"}, today=TODAY)
    assert fresh["state"] == "CURRENT" and fresh["official_status"] == "VERIFIED" and fresh["can_assert"] and fresh["answer_mode"] == "DIRECT"
    blocked = el.provenance(verified, meta={"valid_from": "2024-07-01", "valid_to": "2025-06-30", "checked": "2026-11-20"}, today=TODAY)
    assert blocked["validity"]["status"] == "BLOCK" and blocked["state"] == "STALE" and blocked["official_status"] == "STALE" and not blocked["can_assert"]
    old = el.provenance(verified, meta={"valid_from": "2025-07-01", "checked": "2026-01-01"}, today=TODAY)
    assert old["freshness"]["band"] == "REVIEW_NOW" and old["state"] == "STALE" and not old["can_assert"]
    undated = el.provenance(verified, today=TODAY)
    assert undated["official_status"] == "VERIFIED" and undated["validity"]["status"] == "UNKNOWN" and not undated["can_assert"]
    disputed = el.provenance(verified, meta={"valid_from": "2025-07-01", "conflict": "The handbook says 72"}, today=TODAY)
    assert disputed["state"] == "CONFLICT" and disputed["official_status"] == "STALE" and not disputed["can_assert"]


def test_official_status_from_todays_files() -> None:
    target = kb().terms[0].teaching_start + timedelta(days=10)
    want = {
        "minors": "PLACEHOLDER",
        "timetable": "PLACEHOLDER",
        "open_electives": "PLACEHOLDER",
        "grades": "ASSUMED",
        "credit_limit": "ASSUMED",
        "overload": "ASSUMED",
        "catalogue": "ASSUMED",
    }
    for key, status in want.items():
        p = official.source(key, programme_id="btech_chemical", target=target)
        assert p["official_status"] == status, key
        assert p["can_assert"] is False, key
        assert p["freshness"]["band"] == "UNDATED", key  # no file carries a checked date today
    # the calendar names its source and holds for the terms it lists, and no further
    cal = official.source("calendar", target=target)
    assert cal["official_status"] == "VERIFIED" and cal["validity"]["status"] == "VALID" and cal["can_assert"]
    after = official.source("calendar", target=kb().terms[-1].end + timedelta(days=1))
    assert after["validity"]["status"] == "BLOCK" and after["official_status"] == "STALE" and not after["can_assert"]


def test_a_stale_rule_never_passes_an_overload_check() -> None:
    rule = {"cgpa_min": 6.0, "terms": ["odd", "even"], "source": "Academic Regulations, clause 9"}
    limit = {"min": None, "max": 75, "provenance": el.provenance("Given by the project team. Clause not recorded yet.")}
    args = {"semester": 3, "season": "odd", "in_term": False, "cgpa": 8.0, "credits_after": 70, "limit": limit}
    assert el.overload_precheck(**args, rule=rule)["status"] == "PASS"
    old = {**rule, "valid_from": "2020-07-01", "valid_to": "2021-06-30"}
    p = el.overload_precheck(**args, rule=old)
    assert p["status"] == "UNKNOWN"
    by = {c["key"]: c for c in p["checks"]}
    assert by["cgpa"]["pass"] is None and by["term"]["pass"] is None and "doesn't apply to this term" in by["cgpa"]["detail"]
    # a failing check on a stale rule is unknown too: the rule can't decide either way
    assert el.overload_precheck(**{**args, "cgpa": 5.0}, rule=old)["status"] == "UNKNOWN"
    stale_limit = {**limit, "provenance": el.provenance("Regulations clause 4", meta={"checked": "2025-01-01", "valid_from": "2024-01-01"})}
    assert {c["key"]: c["pass"] for c in el.overload_precheck(**{**args, "limit": stale_limit}, rule=rule)["checks"]}["credits"] is None


def test_a_stale_timetable_makes_clashes_unknown() -> None:
    sections = [{"course_id": "A", "sessions": [{"day": "Mon", "start": "09:00", "end": "10:00"}]}, {"course_id": "B", "sessions": [{"day": "Tue", "start": "09:00", "end": "10:00"}]}]
    assert el.clash_check(sections)["status"] == "CLEAR"
    assert el.clash_check(sections, el.provenance("timetable 2024", meta={"valid_to": "2024-12-31"}))["status"] == "UNKNOWN"
    assert el.gate(True, {"state": "CONFLICT"}) is None and el.gate(True, {"state": "CURRENT"}) is True and el.gate(False, None) is False


def test_non_official_source_quality() -> None:
    assert fr.answer_mode(fr.source_quality(True, 0)) == "DIRECT"
    assert fr.answer_mode(fr.source_quality(True, 20)) == "QUALIFY"  # exp(-20/180) = 0.89
    assert fr.answer_mode(fr.source_quality(True, 0, conflict=0.3)) == "ABSTAIN"
    assert fr.source_quality(False, 0) == 0.0  # not allowed: A = 0
    assert fr.source_quality(True, None) == 0.0  # undated


def test_weakest_source_leads() -> None:
    v = {"official_status": "VERIFIED", "can_assert": True}
    a = {"official_status": "ASSUMED", "can_assert": False}
    assert fr.weakest([v, a]) == {"official_status": "ASSUMED", "can_assert": False}
    assert fr.weakest([v]) == {"official_status": "VERIFIED", "can_assert": True}


def test_seed_meta_dates_are_checked() -> None:
    assert _meta({"checked": "2026-11-01", "version": "v3"}, "x") == {"checked": date(2026, 11, 1), "version": "v3"}
    assert _meta({}, "x") == {}
    with pytest.raises(KBError):
        _meta({"checked": "last week"}, "x")
    with pytest.raises(KBError):
        _meta({"valid_from": "2026-01-01", "valid_to": "2025-01-01"}, "x")
