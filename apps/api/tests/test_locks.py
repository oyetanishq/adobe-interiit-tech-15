"""Overrides that stick (strategy B2, handoff F-077/F-087): a rejection keeps its reason, and an elective the
student rules out is locked out of every later preview until they release it. Needs the throwaway database
(see conftest.py); skipped without it."""

from __future__ import annotations

from typing import Any

import pytest

from api import engine, tools
from tests.test_plan_consent import _db, student  # noqa: F401 - the fixture is used by name


def _elective_proposal(uid: int) -> tuple[int, str, str]:
    """A proposal to choose an elective: the first one on offer the student can take (a course already chosen for
    another slot of their record can't count in this one too)."""
    with _db() as db:
        db.execute("DELETE FROM plan_locks WHERE user_id = %s", (uid,))
        for slot in tools.list_electives(db, uid):
            for option in slot["options"]:
                try:
                    out = tools.propose(db, uid, "choose_elective", {"slot_id": slot["slot_id"], "course_id": option["course_id"]})
                except tools.ToolError:
                    continue
                return out["proposal_id"], slot["slot_id"], option["course_id"]
    raise AssertionError("no elective the student can choose")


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


def test_a_turned_down_change_is_remembered_with_its_reason(student: dict[str, Any]) -> None:
    """B13: the reason was stored but never read, and the same change could come back the next day."""
    from api import chat, proactive

    uid = student["id"]
    args = {"topic_id": "dsa.trees_bst", "count": 3}
    with _db() as db:
        db.execute("DELETE FROM proposals WHERE user_id = %s", (uid,))
        pid = tools.propose(db, uid, "add_test", args)["proposal_id"]
    assert student["client"].post(f"/api/me/proposals/{pid}", json={"accept": False, "reason": "too_much_work"}).status_code == 200
    with _db() as db:
        # the buddy's context says what was turned down and why
        (seen,) = chat.state_parts(db, uid)["turned_down_recently_by_the_student"]
        assert seen["reason"] == "too much work"
        # asked again, the card still comes (the student may change their mind), and the buddy is told it was a no
        again = tools.propose(db, uid, "add_test", args)
        assert again["turned_down_before"]["reason"] == "too much work" and "turned this same change down" in again["instruction"]
        # the bell doesn't offer it again: the chip goes, and a message with no other offer goes with it
        offer = proactive.chip("check", "Add a check", {"propose": {"tool": "add_test", "args": args}})
        other = proactive.chip("other", "Something else", {"propose": {"tool": "add_test", "args": {**args, "count": 5}}})
        alone = proactive.Candidate("stuck", "suggestion", "stuck:b13", "", "line", chips=[offer, proactive.chip("no", "Not now")])
        mixed = proactive.Candidate("stuck", "suggestion", "stuck:b13b", "", "line", chips=[offer, other])
        kept = proactive._without_turned_down(db, uid, [alone, mixed])
    assert [c.key for c in kept] == ["stuck:b13b"] and [ch["id"] for ch in kept[0].chips] == ["other"]


def test_semester_planning_leaves_out_a_ruled_out_elective(student: dict[str, Any]) -> None:
    """B13: the chat respected a ruled-out elective, but Semester Planning still offered it in the slot and its ranking."""
    from api.routes import acads

    uid = student["id"]
    pid, slot, course = _elective_proposal(uid)
    assert student["client"].post(f"/api/me/proposals/{pid}", json={"accept": False, "rule_out": True}).status_code == 200
    with _db() as db:
        view = acads._view(db, uid)
    here = next((s for s in view["electives"]["this_term"] if s["slot_id"] == slot), None)
    if here is None:
        pytest.skip("the slot isn't in the term the view plans")
    assert course not in {o["course_id"] for o in here["options"]}
    assert next(o for o in view["electives"]["all"] if o["course_id"] == course)["ruled_out"] is True
