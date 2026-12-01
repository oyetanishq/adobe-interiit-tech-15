"""Strategy B19: the buddy chat's intent guard (api/intent.py; handoff F-074, F-088). Pure, no database."""

from __future__ import annotations

import math

import pytest

from api import intent


def test_softmax_sums_to_one_and_matches_the_handoff_numbers() -> None:
    p = intent.softmax({"learn": 2.0, "plan": 0.0, "compare": 0.0, "records": 0.0})
    assert math.isclose(sum(p.values()), 1.0)
    assert math.isclose(p["learn"], math.e**2 / (math.e**2 + 3))
    assert round(p["learn"], 3) == 0.711


def test_trigger_and_matching_page_dispatches() -> None:
    g = intent.classify("What should I do next?", {"label": "Dashboard"})
    assert g.decision == "dispatch" and g.intent == "plan"
    assert g.p["plan"] >= intent.DISPATCH_P
    g = intent.classify("Can you explain joins?", {"label": "Practice quiz"})
    assert (g.decision, g.intent) == ("dispatch", "learn")


def test_one_trigger_without_a_page_is_not_sure_enough() -> None:
    g = intent.classify("move my deadline to June")
    assert g.decision == "clarify"
    assert round(g.p["plan"], 2) == 0.60
    # only one plausible intent: the answer could not change the action, so nothing is asked (F-088)
    assert not g.ask and g.options == []


def test_two_intents_split_asks_one_question_with_their_options() -> None:
    g = intent.classify("change my plan or compare goals")
    assert g.decision == "clarify" and g.ask
    assert set(g.options) == {"plan", "compare"}
    assert g.value >= intent.QUESTION_VALUE
    payload = intent.clarify_payload(g)
    assert payload["question"] == intent.QUESTION
    assert 2 <= len(payload["options"]) <= 4
    assert {o["label"] for o in payload["options"]} == {intent.OPTION_LABEL["plan"], intent.OPTION_LABEL["compare"]}


def test_a_change_where_the_page_disagrees_asks() -> None:
    g = intent.classify("move my deadline", {"label": "Profile"})
    assert g.decision == "clarify" and g.ask
    assert g.options[0] == "plan" and "records" in g.options


def test_a_read_with_one_trigger_and_another_page_does_not_ask() -> None:
    # a read-only question with one trigger: the page disagrees, but there is no change and no split
    g = intent.classify("what is my cgpa", {"label": "Dashboard"})
    assert g.decision == "clarify" and not g.ask


def test_nothing_matched_never_asks() -> None:
    g = intent.classify("hello there")
    assert g.decision == "clarify" and not g.ask
    assert all(math.isclose(v, 0.25) for v in g.p.values())
    assert intent.hint(g, "hello there") is None


def test_never_twice_in_a_row() -> None:
    assert intent.classify("change my plan or compare goals").ask
    assert not intent.classify("change my plan or compare goals", may_ask=False).ask


def test_a_tapped_option_dispatches_with_that_intent() -> None:
    assert intent.option_for("Compare my options", ["plan", "compare"]) == "compare"
    assert intent.option_for("  check or change my PLAN. ", ["plan", "compare"]) == "plan"
    assert intent.option_for("My grades and record", ["plan", "compare"]) is None  # not offered
    g = intent.chosen("compare")
    assert g.decision == "dispatch" and g.intent == "compare" and g.chosen
    h = intent.hint(g, "Compare my options")
    assert h and "compare_goals" in h and "without asking another question" in h


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("Explain recursion to me", "learn"),
        ("I have a doubt in DP", "learn"),
        ("reschedule my week", "plan"),
        ("Can I take a break next week", "plan"),
        ("ML vs SDE, which is better", "compare"),
        ("what is my CGPA", "records"),
        ("how many backlogs do I have", "records"),
    ],
)
def test_trigger_lists(message: str, expected: str) -> None:
    k = intent.triggers(message)
    assert k[expected] == 1


def test_triggers_match_whole_words_only() -> None:
    assert intent.triggers("my breakfast plan")["plan"] == 1
    assert intent.triggers("breakfast")["plan"] == 0  # "break" inside a word is not a trigger
    assert intent.triggers("solver")["learn"] == 0
    assert intent.triggers("what is this")["learn"] == 0  # "what is" is deliberately in no list


def test_learn_always_gets_the_pointer_rule_and_records_the_verified_rule() -> None:
    learn = intent.hint(intent.classify("explain my plan"), "explain my plan")  # a CLARIFY that may ask
    assert learn and "not a tutor" in learn
    records = intent.hint(intent.classify("what is my cgpa"), "what is my cgpa")  # CLARIFY without asking
    assert records and "get_record" in records and "never do grade arithmetic" in records
    dispatched = intent.hint(intent.classify("explain joins", {"label": "Practice quiz"}), "explain joins")
    assert dispatched and "do not explain" in dispatched


def test_every_page_maps_to_a_known_intent() -> None:
    assert set(intent.PAGES.values()) <= set(intent.INTENTS)
    assert intent.page_intent({"label": "Mastery"}) is None
    assert intent.page_intent(None) is None
