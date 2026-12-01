"""Overrides that stick (strategy B2, handoff F-077/F-087): a rejection keeps its reason, and an elective the
student rules out is locked out of every later preview until they release it. Needs the throwaway database
(see conftest.py); skipped without it."""

from __future__ import annotations

from typing import Any

import pytest

from api import engine, tools
from tests.test_plan_consent import _db, student  # noqa: F401 - the fixture is used by name


def _elective_proposal(uid: int) -> tuple[int, str, str]:
    with _db() as db:
        db.execute("DELETE FROM plan_locks WHERE user_id = %s", (uid,))
        slot = tools.list_electives(db, uid)[0]
        course = slot["options"][0]["course_id"]
        out = tools.propose(db, uid, "choose_elective", {"slot_id": slot["slot_id"], "course_id": course})
    return out["proposal_id"], slot["slot_id"], course


def test_rejection_keeps_its_reason(student: dict[str, Any]) -> None:
    pid, _, _ = _elective_proposal(student["id"])
    r = student["client"].post(f"/api/me/proposals/{pid}", json={"accept": False, "reason": "too_much_work"})
    assert r.status_code == 200 and r.json()["reason"] == "too_much_work" and r.json()["lock"] is None
    with _db() as db:
        row = db.execute("SELECT status, reject_reason FROM proposals WHERE id = %s", (pid,)).fetchone()
    assert (row["status"], row["reject_reason"]) == ("rejected", "too_much_work")


def test_a_ruled_out_elective_cannot_come_back_until_released(student: dict[str, Any]) -> None:
    uid = student["id"]
    pid, slot, course = _elective_proposal(uid)
    r = student["client"].post(f"/api/me/proposals/{pid}", json={"accept": False, "reason": "not_interested", "rule_out": True})
    assert r.status_code == 200
    lock = r.json()["lock"]
    assert lock["course_id"] == course
    with _db() as db:
        # the buddy cannot propose it again, and the options say why
        with pytest.raises(tools.ToolError, match="ruled out"):
            tools.propose(db, uid, "choose_elective", {"slot_id": slot, "course_id": course})
        options = {o["course_id"]: o for s in tools.list_electives(db, uid) if s["slot_id"] == slot for o in s["options"]}
        assert options[course].get("ruled_out") is True
        # the checker treats the lock as a hard rule
        plan = engine.build(db, uid, overrides={"elective_choices": {slot: course}})
        assert any("ruled out" in p for p in engine.check(db, uid, plan, {"elective_choices": {slot: course}}))
    assert student["client"].delete(f"/api/me/locks/{lock['id']}").status_code == 204
    with _db() as db:
        assert tools.propose(db, uid, "choose_elective", {"slot_id": slot, "course_id": course})["status"] in ("pending", "impossible")


def test_only_an_elective_choice_can_be_ruled_out(student: dict[str, Any]) -> None:
    with _db() as db:
        out = tools.propose(db, student["id"], "add_test", {"topic_id": "dsa.trees_bst", "count": 3})
    r = student["client"].post(f"/api/me/proposals/{out['proposal_id']}", json={"accept": False, "rule_out": True})
    assert r.status_code == 409


def test_a_bad_reason_is_refused(student: dict[str, Any]) -> None:
    pid, _, _ = _elective_proposal(student["id"])
    r = student["client"].post(f"/api/me/proposals/{pid}", json={"accept": False, "reason": "meh"})
    assert r.status_code == 422


def test_another_students_lock_cannot_be_released(student: dict[str, Any]) -> None:
    assert student["client"].delete("/api/me/locks/999999").status_code == 404


def test_compare_goals_puts_the_current_goal_first_with_the_later_date(student: dict[str, Any]) -> None:
    with _db() as db:
        out = tools.compare_goals(db, student["id"])
    assert out["goals"][0]["current"] and out["goals"][0]["variant_id"] == "sde_entry_level"
    assert {g["variant_id"] for g in out["goals"]} == set(engine.kb().variants)
    assert out["keep_current_goal"] is not None and "later_date" in out["keep_current_goal"]
