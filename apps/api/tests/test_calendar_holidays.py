"""Holidays with names (calendar.json `holidays`, KB.holiday_names), and the shipped calendar's terms to May 2029. The
shipped-calendar checks are skipped when data/ is not there (it is not in git)."""

from __future__ import annotations

import json
import os
from datetime import date, timedelta
from pathlib import Path

import pytest

from api import tools
from api.engine import kb
from api.roadmap.kb import KBError, _holidays, load_kb
from api.routes import calendar

SHIPPED = Path(os.environ["SEED_DIR"]).parent / "knowledge_base"


def test_a_holiday_is_a_bare_date_or_a_date_with_a_name() -> None:
    days, names = _holidays([
        "2027-01-01",
        {"date": "2027-08-15", "name": "Independence Day", "official": True},
        {"date": "2027-08-15", "name": " Milad-un-Nabi (Id-e-Milad) ", "official": True, "tentative": True},
    ])
    assert days == {date(2027, 1, 1), date(2027, 8, 15)}
    assert date(2027, 1, 1) not in names  # no name given
    assert names[date(2027, 8, 15)] == [
        {"name": "Independence Day", "official": True, "tentative": False},
        {"name": "Milad-un-Nabi (Id-e-Milad)", "official": True, "tentative": True},
    ]
    for bad in ({"date": "2027-03-23"}, {"name": "Holi"}, {"date": "2027-03-23", "name": " "}, 20270323):
        with pytest.raises(KBError, match="BAD_HOLIDAY"):
            _holidays([bad])


def test_the_calendar_and_the_buddy_name_each_holiday(monkeypatch: pytest.MonkeyPatch) -> None:
    holi, eid, unnamed = date(2025, 10, 20), date(2025, 10, 21), date(2025, 10, 22)
    monkeypatch.setattr(kb(), "holidays", frozenset({holi, eid, unnamed}))
    monkeypatch.setattr(kb(), "holiday_names", {
        holi: [{"name": "Holi", "official": True, "tentative": False}],
        eid: [{"name": "Id-ul-Fitr", "official": False, "tentative": True}, {"name": "Diwali", "official": False, "tentative": False}],
    })
    marks = lambda d: [m for m in calendar._academic(d) if m["kind"] == "break"]  # noqa: E731
    assert marks(holi) == [{"title": "Holiday: Holi", "kind": "break"}]
    assert [m["title"] for m in marks(eid)] == ["Holiday: Id-ul-Fitr, date may move", "Holiday: Diwali"]
    assert marks(unnamed) == [{"title": "Holiday", "kind": "break"}]
    assert tools._holiday(holi) == {"date": "2025-10-20", "name": "Holi", "tentative": False}
    assert tools._holiday(eid) == {"date": "2025-10-21", "name": "Id-ul-Fitr and Diwali", "tentative": True}
    assert tools._holiday(unnamed) == {"date": "2025-10-22"}


shipped = pytest.mark.skipif(not (SHIPPED / "calendar.json").exists(), reason="no shipped calendar (data/ is not in git)")


@shipped
def test_the_shipped_calendar_runs_term_after_term_to_may_2029() -> None:
    """Each term: registration up to the day before teaching, the mid-sems and every recess inside teaching and apart,
    the end-sems after it; the next term's registration after this one's end-sems; odd and even in turn."""
    raw = json.loads((SHIPPED / "calendar.json").read_text())["terms"]
    seed = load_kb(SHIPPED)
    assert [t.term_id for t in seed.terms] == [t["term_id"] for t in raw]
    assert [t.term_id for t in seed.terms][-4:] == ["2027-odd", "2027-even", "2028-odd", "2028-even"]
    assert seed.terms[-1].end == date(2029, 5, 25)
    for prev, t, row in zip([None, *seed.terms], seed.terms, raw):
        opens, closes = (date.fromisoformat(x) for x in row["registration"])
        assert opens <= closes == t.teaching_start - timedelta(days=1), t.term_id
        assert t.teaching_start <= t.midsem[0] <= t.midsem[1] <= t.teaching_end < t.endsem[0] <= t.endsem[1], t.term_id
        for a, b in t.recess:
            assert t.teaching_start <= a <= b <= t.teaching_end and (b < t.midsem[0] or a > t.midsem[1]), t.term_id
        if prev is not None:
            assert prev.end < opens and prev.season != t.season, t.term_id


@shipped
def test_the_shipped_holidays_name_2027s_official_list_and_project_2028() -> None:
    seed = load_kb(SHIPPED)
    rows = [(d, h) for d, hs in seed.holiday_names.items() for h in hs]
    official = sorted((d, h["name"]) for d, h in rows if h["official"])
    assert len(official) == 17 and all(d.year == 2027 for d, _ in official)  # DoPT, 16 July 2026
    assert (date(2027, 3, 23), "Holi") in official and (date(2027, 10, 29), "Diwali") in official
    assert sum(1 for d, _ in rows if d.year == 2028) == 17
    assert set(seed.holiday_names) == seed.holidays  # every holiday has a name
    # each later year's recess is around its Dussehra or Holi; 2027-even's Holi is the Saturday after its recess
    by_id = {t.term_id: t for t in seed.terms}

    def day_of(name: str, term_id: str) -> date:
        t = by_id[term_id]
        return next(d for d, h in rows if h["name"] == name and t.teaching_start <= d <= t.teaching_end)

    for term_id, name in (("2027-odd", "Dussehra"), ("2028-odd", "Dussehra"), ("2028-even", "Holi")):
        assert any(a <= day_of(name, term_id) <= b for a, b in by_id[term_id].recess), term_id
    assert by_id["2027-even"].recess[0][1] + timedelta(days=1) == day_of("Holi", "2027-even")
