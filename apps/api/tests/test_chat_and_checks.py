"""B14, B15, B16 and B22 without a database: the claim path is gone, the chat's tool output stays whole JSON, a
checker refusal says what to do, the prompt lists every write tool, and a check counts a guess weakly."""

from __future__ import annotations

import json

import pytest

from api import bank, checks, lighter, tools
from api.chat import SYSTEM, fit_json
from api.engine import kb
from api.roadmap.state import build_state
from tests.test_evidence import profile


def test_the_engine_has_no_claim_path() -> None:
    """B14: nothing wrote a claim; "I already know it" books a check, and the answers decide."""
    some = next(iter(kb().modules))
    with pytest.raises(ValueError, match="unknown event type: claim"):
        build_state(kb(), profile(), [{"type": "claim", "module_id": some, "at": "2025-08-04T09:00:00"}])


def test_already_know_offers_a_check_for_a_topic_change() -> None:
    tid = next(iter(kb().topics))
    row = {"status": "rejected", "reject_reason": "already_know", "change": {"tool": "add_test", "args": {"topic_id": tid}}}
    assert tools.check_offer(row) == {"topic_id": tid, "name": kb().topics[tid].name}
    assert tools.check_offer({**row, "reject_reason": "too_much_work"}) is None
    assert tools.check_offer({**row, "change": {"tool": "claim_known", "args": {"topic_id": tid}}}) is None
    assert tools.check_offer({**row, "change": {"tool": "change_goal", "args": {"variant_id": "x"}}}) is None


def test_tool_output_is_shortened_not_cut() -> None:
    """B15: json.dumps(out)[:6000] reached the model as broken JSON."""
    out = {"label": "x", "changes": [{"module_id": f"m{i}", "reason": "r" * 80} for i in range(200)], "note": "kept"}
    text = fit_json(out, 6000)
    data = json.loads(text)
    assert len(text) <= 6000 and data["note"] == "kept"
    assert len(data["changes"]) + data["changes_left_out"] == 200
    assert fit_json({"a": 1}, 6000) == '{"a": 1}'


def test_a_checker_refusal_says_what_to_do() -> None:
    fixes = tools.checker_fixes([
        "chooses X for S, which the student ruled out",
        "2025-odd: 80 credits registered, over the limit of 75",
        "m1: placed on a day but not listed in the roadmap's modules",
        "m2: listed but never placed",
    ])
    assert len(fixes) == 3 and "ruled out" in fixes[0] and "credit limit" in fixes[1] and "our side" in fixes[2]


def test_the_prompt_lists_every_write_tool() -> None:
    """B16: a hand-written list had left out set_goals, change_several and lighter_day."""
    for name in tools.WRITE_NAMES | {lighter.TOOL}:
        assert name in SYSTEM, name
    assert "<<WRITE_TOOLS>>" not in SYSTEM and "is not remembered" not in SYSTEM


def test_a_right_guess_counts_weakly_in_a_check() -> None:
    """B22: mastery counted a right answer marked "Guessing" weakly; the check's own estimate counted it in full."""
    q = next(q for t in kb().topics for q in bank.topic_questions(t, "mcq"))

    def after(confidence: int | None) -> float:
        state = checks.new_state(q.topic_id, "learn", 0.3, (1, 3), None, 10)
        checks.record(state, q, 1.0, True, 20_000, confidence=confidence)
        return state["p"]

    assert 0.3 < after(0) < after(2) == after(None)
