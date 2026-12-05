"""Semester Planning's three-valued rules through the API (routes/acads.py): every seeded student's minors, overload
prechecks and the draft check. Needs the throwaway database (see conftest.py); skipped without it."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest

from api import engine
from api.config import get_settings
from tests.seeded import plain_students


def _client(email: str) -> Any:
    from fastapi.testclient import TestClient

    from api.main import app

    c = TestClient(app)
    r = c.post("/api/auth/login", json={"email": email, "password": get_settings().seed_student_password})
    assert r.status_code == 200, r.text
    return c


@pytest.fixture(scope="module")
def students(api_client: Any) -> list[Any]:
    from api.db import connect

    out = []
    for p in plain_students():
        with connect() as db:
            uid = db.execute("SELECT id FROM users WHERE email = %s", (p["email"],)).fetchone()["id"]
            hard = engine.today_for(db, uid) + timedelta(days=300)
            engine.update_settings(db, uid, goal_variant_id="sde_entry_level", hard_date=hard, mode="full", weekday_minutes=[180, 180, 180, 180, 180, 300, 300], include_semester=False)
        out.append(_client(p["email"]))
    return out


def test_unknown_never_reads_as_eligible_and_every_rule_says_where_it_comes_from(students: list[Any]) -> None:
    for c in students:
        r = c.get("/api/me/acads/planning")
        assert r.status_code == 200, r.text
        view = r.json()["view"]
        assert view["credit_limit"]["provenance"]["label"] == "assumed"
        assert view["provenance"]["overload"]["label"] == "missing"
        for m in view["minors"]:
            passes = [rule["pass"] for rule in m["rules"]]
            assert m["eligible"] is (False if False in passes else True if all(p is True for p in passes) else None)
            assert m["source"]["label"] == "placeholder"
        for b in view["backlogs"]:
            # no overload rule on file: never a pass
            assert b["precheck"]["status"] in ("UNKNOWN", "FAIL")
            assert b["clash"]["status"] in ("CLASH", "CLEAR", "UNKNOWN")


def test_minors_show_only_between_semester_4_and_5_with_one_rule_and_a_fit(students: list[Any], monkeypatch: pytest.MonkeyPatch) -> None:
    """api/pathways.py: the window runs from the day after semester 4's end-sem exams to the day before semester 5's
    teaching starts; the web app shows the tab only while it is open."""
    from datetime import date

    from api.engine import kb

    checked = 0
    for c in students:
        view = c.get("/api/me/acads/planning").json()["view"]
        w = view["minors_window"]
        assert w["state"] in ("open", "not yet", "passed", "unknown") and w["open"] is (w["state"] == "open")
        for m in view["minors"]:
            assert [r["label"] for r in m["rules"]] == ["CGPA 8.0 or higher"]
            assert set(m["fit"]) >= {"score", "band", "why"} and m["fit_basis"] in ("listed", "department")
        scores = [m["fit"]["score"] for m in view["minors"]]
        known = [x for x in scores if x is not None]
        assert scores[: len(known)] == sorted(known, reverse=True)  # best fit first, unscored last
        if w["opens"] is None:
            continue
        opens, closes = date.fromisoformat(w["opens"]), date.fromisoformat(w["closes"])
        if closes >= max(t.end for t in kb().terms):
            continue  # past the test calendar, the page has no term to show
        for day, want in ((opens - timedelta(days=1), False), (opens, True), (closes, True), (closes + timedelta(days=1), False)):
            monkeypatch.setattr(engine, "base_today", lambda d=day: d)
            got = c.get("/api/me/acads/planning")
            assert got.status_code == 200, got.text
            assert got.json()["view"]["minors_window"]["open"] is want, (day, got.json()["view"]["minors_window"])
        monkeypatch.undo()
        checked += 1
    assert checked


def test_the_draft_check_counts_every_overload_and_finds_clashes(students: list[Any]) -> None:
    for c in students:
        view = c.get("/api/me/acads/planning").json()["view"]
        sections = [{"course_id": x["course_id"], "slot_id": x["slot_id"]} for x in view["courses"] if x["chosen"]]
        overloads = [b["course_id"] for b in view["backlogs"]]
        r = c.post("/api/me/acads/planning/check", json={"sections": sections, "overloads": overloads})
        assert r.status_code == 200, r.text
        out = r.json()
        assert out["overloads"]["credits"] == view["credits"] + sum(b["credits"] for b in view["backlogs"])
        assert out["overloads"]["status"] in (None, "UNKNOWN", "FAIL")
        for pair in out["clashes"]["pairs"]:
            assert pair["minutes"] > 0 and len(pair["courses"]) == 2
        # the same course twice is one course: it never clashes with itself
        same = c.post("/api/me/acads/planning/check", json={"sections": sections[:1] * 2, "overloads": []}).json()
        assert same["clashes"]["pairs"] == []
