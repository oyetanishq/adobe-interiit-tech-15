"""The learning streak on Home: a grace day or a repaired day keeps the run and counts as a day of it."""

from datetime import date

from api.routes import dashboard

TODAY = date(2026, 12, 4)  # a Friday


def streak(monkeypatch, learned: list[str], repairs: dict[str, str] | None = None, grace: dict[str, str] | None = None):
    monkeypatch.setattr(dashboard, "_learning_days", lambda db, uid, today: set(learned))
    data = {"grace": grace or {}, "repairs": repairs or {}}
    return dashboard._streak(None, 1, TODAY, data, set())


LEARNED = ["2026-11-28", "2026-11-30", "2026-12-01", "2026-12-03"]  # 2 December missed


def test_a_missed_day_breaks_the_run_and_can_be_repaired(monkeypatch):
    s = streak(monkeypatch, LEARNED)
    assert s["learning"] == 1
    assert s["repair"]["eligible"] == "2026-12-02"


def test_a_repaired_day_counts(monkeypatch):
    s = streak(monkeypatch, LEARNED, repairs={"2026-12": "2026-12-02"})
    # 30 Nov, 1 Dec, the repaired 2 Dec and 3 Dec; 29 Nov was missed
    assert s["learning"] == 4
    assert s["repair"]["used"] == "2026-12-02"
    assert next(d for d in s["days"] if d["key"] == "2026-12-02")["state"] == "repair"


def test_a_grace_day_counts(monkeypatch):
    s = streak(monkeypatch, LEARNED, grace={"2026-11-30": "2026-12-02"})
    assert s["learning"] == 4

