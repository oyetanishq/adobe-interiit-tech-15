"""Strategy B10 through the API: every elective option carries its F-041 fit and the slot lists them best first, the
draft check carries the F-042 workload, and Studio orders by the same gap-weighted fit. Needs the throwaway database
(see conftest.py); skipped without it."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest

from api import engine
from api.config import get_settings
from tests.seeded import plain_students

BANDS = {"HIGH", "MEDIUM", "LOW", "INSUFFICIENT_DATA"}


@pytest.fixture(scope="module")
def students(api_client: Any) -> list[Any]:
    from fastapi.testclient import TestClient

    from api.db import connect
    from api.main import app

    out = []
    for i, p in enumerate(plain_students()):
        goal = "chemical_core_graduate_trainee" if i % 2 == 0 else "sde_entry_level"
        with connect() as db:
            uid = db.execute("SELECT id FROM users WHERE email = %s", (p["email"],)).fetchone()["id"]
            hard = engine.today_for(db, uid) + timedelta(days=300)
            engine.update_settings(db, uid, goal_variant_id=goal, hard_date=hard, mode="full", weekday_minutes=[180, 180, 180, 180, 180, 300, 300], include_semester=True)
        c = TestClient(app)
        assert c.post("/api/auth/login", json={"email": p["email"], "password": get_settings().seed_student_password}).status_code == 200
        out.append(c)
    return out


def _key(o: dict[str, Any]) -> tuple[bool, float]:
    return (o["fit"]["score"] is None, -(o["fit"]["score"] or 0))


def test_options_carry_their_fit_best_first(students: list[Any]) -> None:
    for c in students:
        view = c.get("/api/me/acads/planning").json()["view"]
        assert view["capacity_hours"] == 25
        for slot in view["electives"]["this_term"]:
            keys = [_key(o) for o in slot["options"]]
            assert keys == sorted(keys)
            for o in slot["options"]:
                f = o["fit"]
                assert f["band"] in BANDS and len(f["reasons"]) <= 2 and f["why"]
                assert (f["score"] is None) == (f["band"] == "INSUFFICIENT_DATA")
                assert "grade" not in str(f).lower()


def test_the_draft_check_has_the_workload(students: list[Any]) -> None:
    for c in students:
        view = c.get("/api/me/acads/planning").json()["view"]
        sections = [{"course_id": x["course_id"], "slot_id": x["slot_id"]} for x in view["courses"] if x["chosen"]]
        w = c.post("/api/me/acads/planning/check", json={"sections": sections, "overloads": []}).json()["workload"]
        assert w["capacity_hours"] == 25 and w["estimate"] is True
        assert len(w["courses"]) == len(view["courses"])
        assert w["status"] in ("LOW LOAD", "WATCH", "OVER CAPACITY", "UNKNOWN")
        if w["ratio"] is not None:
            assert w["ratio"] == pytest.approx(1.2 * w["course_hours"] / 25, abs=0.01)
        more = [b["course_id"] for b in view["backlogs"] if b["weekly_hours"] is not None]
        if more:
            w2 = c.post("/api/me/acads/planning/check", json={"sections": sections, "overloads": more}).json()["workload"]
            assert w2["course_hours"] >= w["course_hours"]


def test_studio_is_ordered_by_fit(students: list[Any]) -> None:
    for c in students:
        view = c.get("/api/me/studio").json()
        for kind in ("projects", "professors", "openings"):
            scores = [x["fit"]["score"] for x in view[kind]]
            assert scores == sorted(scores, reverse=True)
            assert all(x["fit"]["band"] in BANDS for x in view[kind])

