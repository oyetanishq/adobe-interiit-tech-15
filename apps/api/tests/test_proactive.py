"""The proactive buddy's pure parts: sleep hours, priority, and what the bell is sent. No database needed."""

from datetime import datetime, timezone

from api import proactive
from api.proactive import Candidate, asleep, chip


def test_asleep_across_midnight() -> None:
    routine = {"bedtime": 23 * 60, "wake": 7 * 60}
    assert asleep(routine, 23 * 60 + 30)
    assert asleep(routine, 2 * 60)
    assert not asleep(routine, 7 * 60)
    assert not asleep(routine, 22 * 60 + 59)


def test_asleep_same_day_and_default() -> None:
    assert asleep({"bedtime": 60, "wake": 9 * 60}, 5 * 60)
    assert not asleep({"bedtime": 60, "wake": 9 * 60}, 30)
    assert asleep({}, 3 * 60)  # the calendar's default routine: 23:00 to 07:00
    assert not asleep(None, 12 * 60)


def test_priority_covers_every_family() -> None:
    made = [Candidate(f, "nudge", f, "", "x") for f in ["win", "recheck", "rethink", "calendar", "goal", "stuck", "reassess", "mood", "missed"]]
    made.sort(key=lambda c: proactive.PRIORITY.index(c.family))
    assert [c.family for c in made] == ["calendar", "goal", "missed", "mood", "stuck", "reassess", "rethink", "recheck", "win"]


def test_public_hides_chip_actions() -> None:
    row = {
        "id": 1,
        "family": "stuck",
        "kind": "question",
        "body": "Want a short set?",
        "chips": [chip("practice", "Yes", {"propose": {"tool": "add_test", "args": {"topic_id": "t"}}}), chip("chat", "Talk", {"chat": True}), chip("no", "No")],
        "href": None,
        "status": "unread",
        "answer": None,
        "created_at": datetime(2026, 11, 30, tzinfo=timezone.utc),
    }
    out = proactive.public(row)
    assert [c["opens_chat"] for c in out["chips"]] == [False, True, False]
    assert all("action" not in c for c in out["chips"])
    assert out["proposal"] is None


def test_voice_caps() -> None:
    assert proactive.VOICE_CAP == {"quiet": 1, "normal": 3, "chatty": 5}


# ---------------------------------------------------------------- the chat's calendar and memory tools (api/buddy_tools.py)

import pytest  # noqa: E402

from api import buddy_tools  # noqa: E402
from api.tools import ToolError  # noqa: E402


def test_clock_parsing() -> None:
    assert buddy_tools._minutes("18:30") == 18 * 60 + 30
    assert buddy_tools._minutes(" 7:05 ") == 7 * 60 + 5
    for bad in ("24:00", "6pm", "18.30", ""):
        with pytest.raises(ToolError):
            buddy_tools._minutes(bad)


def test_when_text() -> None:
    assert buddy_tools._when({"all_day": True, "start_min": None, "minutes": None}) == "all day"
    assert buddy_tools._when({"all_day": False, "start_min": 18 * 60, "minutes": 45}) == "18:00–18:45"


def test_tool_schemas_match_handlers() -> None:
    assert buddy_tools.NAMES == set(buddy_tools.HANDLERS)


def test_stuck_nudge_points_to_peers_not_the_buddy(monkeypatch) -> None:
    """The buddy never teaches topics: a stuck topic gets a practice set and Study Circles, no chat chip."""
    from datetime import date

    import api.mastery

    topic = {"topic_id": "dsa.trees_bst", "name": "Trees", "state": "stuck", "reason": "10 answers", "next_check": None}
    fake = {"skills": [{"skill_id": "dsa", "name": "DSA", "status": "learning", "mastered_on": None, "topics": [topic]}], "ready": {"ready": False}, "goal": {"name": "Backend SDE"}}
    monkeypatch.setattr(api.mastery, "mastery", lambda db, uid: fake)
    monkeypatch.setattr(proactive, "_band", lambda db, uid, tool: "UNKNOWN")
    [c] = proactive.mastery_triggers(None, 1, date(2026, 12, 1))  # type: ignore[arg-type]
    assert c.family == "stuck" and c.href == "/study-circles"
    assert not any((ch["action"] or {}).get("chat") for ch in c.chips)
    assert "Do not explain the topic" in c.facts


def test_buddy_prompt_forbids_teaching() -> None:
    from api.chat import SYSTEM

    assert "You are a buddy, not a teacher" in SYSTEM and "Side questions about a topic they study are fine" not in SYSTEM
    assert SYSTEM.index("not a teacher") < SYSTEM.index("What you can do")  # the rule comes first
    assert "Write maths as LaTeX" not in SYSTEM  # nothing that invites working a problem


def test_stuck_nudge_drops_the_test_offer_for_a_student_who_keeps_declining(monkeypatch) -> None:
    from datetime import date

    import api.mastery

    topic = {"topic_id": "dsa.trees_bst", "name": "Trees", "state": "stuck", "reason": "10 answers", "next_check": None}
    fake = {"skills": [{"skill_id": "dsa", "name": "DSA", "status": "learning", "mastered_on": None, "topics": [topic]}], "ready": {"ready": False}, "goal": {"name": "Backend SDE"}}
    monkeypatch.setattr(api.mastery, "mastery", lambda db, uid: fake)
    monkeypatch.setattr(proactive, "_band", lambda db, uid, tool: "AVOID")
    [c] = proactive.mastery_triggers(None, 1, date(2026, 12, 1))  # type: ignore[arg-type]
    assert [ch["id"] for ch in c.chips] == ["fine"]


def test_buddy_speaks_first_only_with_consent(monkeypatch) -> None:
    """F-082: with the proactive scope off, only reminders for the student's own calendar items reach the bell."""
    from datetime import date

    from api import consent

    cal = Candidate("calendar", "nudge", "cal:1", "", "x")
    nudge = Candidate("missed", "nudge", "missed:1", "", "x")
    monkeypatch.setattr(proactive, "calendar_reminders", lambda *a: [cal])
    for name in ("comeback_trigger", "plan_triggers", "mood_trigger", "mastery_triggers", "goal_triggers", "window_triggers", "escalation_triggers", "pattern_trigger"):
        monkeypatch.setattr(proactive, name, lambda *a: [nudge] if a else [])
    monkeypatch.setattr(consent, "allowed", lambda db, uid, scope: False)
    assert [c.family for c in proactive.candidates(None, 1, date(2026, 12, 1), 600)] == ["calendar"]  # type: ignore[arg-type]
    monkeypatch.setattr(consent, "allowed", lambda db, uid, scope: True)
    assert "missed" in [c.family for c in proactive.candidates(None, 1, date(2026, 12, 1), 600)]  # type: ignore[arg-type]
