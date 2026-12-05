"""Study Together calls (docs/community/circle-video-calls.md).

The first part needs no database: LiveKit tokens and webhook signatures, the join window, the transcript, and how a
model's summary is cleaned. The second part runs the api against the throwaway database (see conftest.py; skipped
without it), with LiveKit's room service and the summary thread replaced, so no video server or model is needed.
"""

from __future__ import annotations

import base64
import hashlib
import itertools
import json
import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from api import calls
from api import livekit as lk
from api.config import get_settings

SECRET = get_settings().livekit_api_secret
KEY = get_settings().livekit_api_key


# ── LiveKit tokens and webhooks ──────────────────────────────────────────────


def test_join_token_grants_one_room_and_no_files() -> None:
    t = lk.join_token(identity="7", name="Riya Sen", room="circle-3-s9")
    claims = lk.decode(t, SECRET)
    assert claims["sub"] == "7" and claims["iss"] == KEY and claims["name"] == "Riya Sen"
    v = claims["video"]
    assert v["room"] == "circle-3-s9" and v["roomJoin"] is True
    assert sorted(v["canPublishSources"]) == ["camera", "microphone", "screen_share", "screen_share_audio"]
    assert "roomAdmin" not in v and "roomCreate" not in v
    assert claims["exp"] - claims["nbf"] <= 2 * 3600 + 5


def test_tokens_are_checked() -> None:
    t = lk.join_token(identity="7", name="A", room="r")
    with pytest.raises(lk.LiveKitError):
        lk.decode(t, "another-secret-another-secret-0000")
    head, body, sig = t.split(".")
    forged = json.loads(base64.urlsafe_b64decode(body + "=="))
    forged["video"]["roomAdmin"] = True
    body2 = base64.urlsafe_b64encode(json.dumps(forged).encode()).rstrip(b"=").decode()
    with pytest.raises(lk.LiveKitError):
        lk.decode(f"{head}.{body2}.{sig}", SECRET)
    with pytest.raises(lk.LiveKitError):
        lk.decode(lk.join_token(identity="7", name="A", room="r", ttl_s=60, now=time.time() - 3600), SECRET)


def _signed(body: bytes, key: str = KEY, secret: str = SECRET) -> str:
    t = int(time.time())
    digest = base64.b64encode(hashlib.sha256(body).digest()).decode()
    return lk.encode({"iss": key, "nbf": t, "exp": t + 60, "sha256": digest}, secret)


def test_webhook_signature() -> None:
    body = json.dumps({"event": "room_finished", "room": {"name": "circle-1-s2"}}).encode()
    assert lk.verify_webhook(body, _signed(body))["event"] == "room_finished"
    assert lk.verify_webhook(body, "Bearer " + _signed(body))["event"] == "room_finished"
    with pytest.raises(lk.LiveKitError):
        lk.verify_webhook(body + b" ", _signed(body))  # body changed after signing
    with pytest.raises(lk.LiveKitError):
        lk.verify_webhook(body, _signed(body, key="someone-else"))
    with pytest.raises(lk.LiveKitError):
        lk.verify_webhook(body, None)


def test_room_names() -> None:
    assert lk.parse_room(lk.room_name(12, 345)) == (12, 345)
    for bad in ("", "circle-1", "circle-a-s2", "room-1-s2", "circle-1-x2"):
        assert lk.parse_room(bad) is None


# ── The join window ──────────────────────────────────────────────────────────


def test_phase_follows_the_window() -> None:
    start = datetime(2026, 12, 3, 10, 0, tzinfo=UTC)
    s = {"status": "scheduled", "starts_at": start, "minutes": 60}
    assert calls.phase(s, start - timedelta(minutes=11)) == "upcoming"
    assert calls.phase(s, start - timedelta(minutes=10)) == "open"
    assert calls.phase(s, start + timedelta(minutes=89)) == "open"
    assert calls.phase(s, start + timedelta(minutes=91)) == "ended"  # 60 planned + 30 grace
    assert calls.phase({**s, "status": "live"}, start + timedelta(minutes=30)) == "live"
    assert calls.phase({**s, "status": "cancelled"}, start) == "cancelled"


# ── Transcript and summary ───────────────────────────────────────────────────


def test_transcript_merges_speech_and_chat_in_time_order() -> None:
    started = datetime(2026, 12, 3, 10, 0, tzinfo=UTC)
    segs = [{"start_ms": 5000, "name": "Riya", "user_id": 1, "text": "Let's do graphs"}, {"start_ms": 65000, "name": "Arjun", "user_id": 2, "text": "BFS first"}]
    msgs = [{"sent_at": started + timedelta(seconds=30), "name": "Arjun", "user_id": 2, "body": "link to notes"}]
    lines = calls.transcript_lines(segs, msgs, started)
    assert [line["text"] for line in lines] == ["Let's do graphs", "link to notes", "BFS first"]
    assert calls.render(lines).splitlines()[1] == "[00:30] Arjun (chat): link to notes"
    assert calls.stamp(3_725_000) == "1:02:05"


def test_chunks_split_between_lines() -> None:
    text = "\n".join(f"line {i} " + "x" * 50 for i in range(100))
    parts = calls.chunks(text, size=600)
    assert len(parts) > 1 and "\n".join(parts) == text
    assert all(len(p) <= 600 for p in parts)


def test_summary_keeps_only_what_fits_our_lists() -> None:
    members = {1: "Riya Sen", 2: "Arjun Kumar"}
    topics = {"topic:graphs": "Graphs", "course:CS201": "Data Structures"}
    reply = {
        "summary": "- Went through BFS",
        "decisions": ["Meet again Friday", "", 42],
        "action_items": [
            {"who": 2, "what": "Solve 3 BFS problems", "due": "2026-12-05"},
            {"who": 99, "what": "Someone not in the circle"},
            {"who": "1", "what": "Share notes", "due": "next week"},
            {"who": 1, "what": ""},
            "not an object",
        ],
        "topics": ["topic:graphs", "topic:made-up", "topic:graphs", 7],
    }
    out = calls.clean(reply, members, topics)
    assert out["summary"] == "- Went through BFS"
    assert out["decisions"] == ["Meet again Friday", "42"]
    assert [(a["who"], a["what"], a["due"]) for a in out["action_items"]] == [
        (2, "Solve 3 BFS problems", "2026-12-05"),
        (None, "Someone not in the circle", None),
        (1, "Share notes", None),
    ]
    assert out["topics"] == [{"key": "topic:graphs", "label": "Graphs"}]


# ── Through the api (throwaway database) ─────────────────────────────────────

PASSWORD = "calls-test-pass-1"
_n = itertools.count(1)


def _student() -> dict[str, Any]:
    from api import engine
    from api.security import password_hash
    from tests.test_plan_consent import _db

    email = f"calls-{uuid.uuid4().hex[:10]}@mycollege.edu"
    with _db() as db:
        uid = db.execute(
            "INSERT INTO users (email, password_hash, role, name, onboarded_at) VALUES (%s, %s, 'student', %s, now()) RETURNING id",
            (email, password_hash.hash(PASSWORD), f"Caller {next(_n)} Test"),
        ).fetchone()["id"]
        src = db.execute("SELECT * FROM students ORDER BY user_id LIMIT 1").fetchone()  # an academic record, for the calendar
        db.execute(
            "INSERT INTO students (user_id, roll_no, programme_id, admission_year, current_semester, honours) VALUES (%s, %s, %s, %s, %s, %s)",
            (uid, f"CALL{uuid.uuid4().hex[:8].upper()}", src["programme_id"], src["admission_year"], src["current_semester"], src["honours"]),
        )
        engine.update_settings(db, uid, goal_variant_id="sde:foundations", goals=[], hard_date=engine.today_for(db, uid) + timedelta(days=200),
                               mode="full", weekday_minutes=[120] * 7, include_semester=False)
    return {"id": uid, "email": email}


@pytest.fixture
def circle(api_client: Any, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """A circle of three (owner, two members), an outsider, each logged in. The room service and the summary thread
    are replaced: rooms are recorded, and summaries are written at once in this thread."""
    from tests.test_plan_consent import _db, _login

    rooms: list[str] = []
    monkeypatch.setattr(lk, "create_room", lambda room, max_participants, empty_timeout_s=300: rooms.append(room))
    monkeypatch.setattr(lk, "delete_room", lambda room: None)
    monkeypatch.setattr(calls, "start_summary", lambda sid, delay_s=0, retry=False: calls._summary_job(sid, 0, retry))
    people = [_student() for _ in range(4)]
    with _db() as db:
        cid = db.execute("INSERT INTO circles (name, goal, size, visibility) VALUES ('Graph gang', 'academic', 6, 'private') RETURNING id").fetchone()["id"]
        for i, p in enumerate(people[:3]):
            db.execute("INSERT INTO circle_members (circle_id, user_id, role) VALUES (%s, %s, %s)", (cid, p["id"], "owner" if i == 0 else "member"))
    owner, a, b, outsider = ({**p, "c": _login(p["email"], PASSWORD)} for p in people)
    return {"id": cid, "owner": owner, "a": a, "b": b, "outsider": outsider, "rooms": rooms}


def _at(minutes: float) -> str:
    return (datetime.now(UTC) + timedelta(minutes=minutes)).isoformat()


def _plan(client: Any, cid: int, minutes_from_now: float = 120, length: int = 60, **extra: Any) -> Any:
    return client.post(f"/api/circles/{cid}/sessions", json={"title": "BFS and DFS", "agenda": "Graphs", "starts_at": _at(minutes_from_now), "minutes": length, **extra})


def _move(sid: int, minutes_from_now: float) -> None:
    from tests.test_plan_consent import _db

    with _db() as db:
        db.execute("UPDATE circle_sessions SET starts_at = now() + make_interval(secs => %s) WHERE id = %s", (minutes_from_now * 60, sid))


def _hook(client: Any, event: dict[str, Any]) -> Any:
    body = json.dumps(event).encode()
    return client.post("/api/livekit/webhook", content=body, headers={"Authorization": _signed(body), "Content-Type": "application/webhook+json"})


def test_scheduling_rules(circle: dict[str, Any]) -> None:
    cid, owner, a, b = circle["id"], circle["owner"]["c"], circle["a"]["c"], circle["b"]["c"]
    r = _plan(a, cid)
    assert r.status_code == 201, r.text
    s = r.json()
    assert s["status"] == "upcoming" and s["can_edit"] and s["created_by"]["id"] == circle["a"]["id"]
    assert _plan(circle["outsider"]["c"], cid).status_code == 404
    assert "overlaps" in _plan(b, cid, minutes_from_now=150).json()["detail"]
    assert _plan(b, cid, minutes_from_now=-30).status_code == 400
    assert _plan(b, cid, length=5).status_code == 422
    assert a.post(f"/api/circles/{cid}/sessions", json={"title": "x", "starts_at": "2030-01-01T10:00:00", "minutes": 30}).status_code == 422  # no timezone

    body = {"title": "BFS only", "agenda": "", "starts_at": _at(180), "minutes": 45, "transcript_on": False}
    assert b.patch(f"/api/circles/{cid}/sessions/{s['id']}", json=body).status_code == 403  # not the creator
    r = owner.patch(f"/api/circles/{cid}/sessions/{s['id']}", json=body)  # the circle's owner may
    assert r.status_code == 200 and r.json()["title"] == "BFS only" and r.json()["transcript_on"] is False

    assert b.delete(f"/api/circles/{cid}/sessions/{s['id']}").status_code == 403
    assert a.delete(f"/api/circles/{cid}/sessions/{s['id']}").status_code == 204
    listed = {x["id"]: x for x in b.get(f"/api/circles/{cid}/sessions").json()["sessions"]}
    assert listed[s["id"]]["status"] == "cancelled"
    assert _plan(b, cid, minutes_from_now=150).status_code == 201  # a cancelled session no longer blocks the slot


def test_joining_and_the_call(circle: dict[str, Any]) -> None:
    cid, owner, a, b = circle["id"], circle["owner"]["c"], circle["a"]["c"], circle["b"]["c"]
    sid = _plan(a, cid).json()["id"]
    r = b.post(f"/api/circles/{cid}/sessions/{sid}/token", json={"transcribe": True})
    assert r.status_code == 400 and "10 minutes before" in r.json()["detail"]

    _move(sid, 5)
    assert circle["outsider"]["c"].post(f"/api/circles/{cid}/sessions/{sid}/token", json={}).status_code == 404
    r = b.post(f"/api/circles/{cid}/sessions/{sid}/token", json={"transcribe": True})
    assert r.status_code == 200, r.text
    j = r.json()
    claims = lk.decode(j["token"], SECRET)
    assert claims["sub"] == str(circle["b"]["id"]) and claims["video"]["room"] == lk.room_name(cid, sid) == j["room"]
    assert j["transcribe"] is True and j["can_end"] is False and j["session"]["status"] == "live"
    assert circle["rooms"] == [lk.room_name(cid, sid)]
    assert a.post(f"/api/circles/{cid}/sessions/{sid}/token", json={}).json()["can_end"] is True

    # who is in the call comes from LiveKit's webhooks
    room = {"name": lk.room_name(cid, sid)}
    assert _hook(b, {"event": "participant_joined", "room": room, "participant": {"identity": str(circle["b"]["id"])}}).status_code == 204
    assert [p["id"] for p in a.get(f"/api/circles/{cid}/sessions").json()["sessions"][0]["in_call"]] == [circle["b"]["id"]]
    body = json.dumps({"event": "participant_joined", "room": room, "participant": {"identity": "1"}}).encode()
    assert b.post("/api/livekit/webhook", content=body, headers={"Authorization": _signed(body, secret="x" * 40)}).status_code == 401

    # chat
    assert b.post(f"/api/circles/{cid}/sessions/{sid}/messages", json={"body": "  "}).status_code == 422
    assert b.post(f"/api/circles/{cid}/sessions/{sid}/messages", json={"body": "notes: page 4"}).status_code == 201
    assert [m["body"] for m in a.get(f"/api/circles/{cid}/sessions/{sid}/messages").json()] == ["notes: page 4"]
    assert circle["outsider"]["c"].get(f"/api/circles/{cid}/sessions/{sid}/messages").status_code == 404

    # transcript: only your own voice, only with consent, a resent line kept once
    seg = {"segments": [{"seq": 0, "start_ms": 1000, "end_ms": 4000, "text": "BFS uses a queue"}, {"seq": 1, "start_ms": 5000, "end_ms": 9000, "text": "DFS a stack"}]}
    assert a.post(f"/api/circles/{cid}/sessions/{sid}/segments", json=seg).status_code == 403  # a joined without consent
    assert b.post(f"/api/circles/{cid}/sessions/{sid}/segments", json=seg).json() == {"saved": 2}
    assert b.post(f"/api/circles/{cid}/sessions/{sid}/segments", json=seg).json() == {"saved": 0}
    assert b.post(f"/api/circles/{cid}/sessions/{sid}/consent", json={"transcribe": False}).json() == {"transcribe": False}
    assert b.post(f"/api/circles/{cid}/sessions/{sid}/segments", json=seg).status_code == 403

    # only the creator or the owner ends it; then the summary (the model is off here, so it is skipped with a note)
    assert b.post(f"/api/circles/{cid}/sessions/{sid}/end").status_code == 403
    assert owner.post(f"/api/circles/{cid}/sessions/{sid}/end").status_code == 204
    d = b.get(f"/api/circles/{cid}/sessions/{sid}").json()
    assert d["status"] == "ended" and d["in_call"] == []
    assert d["summary"]["state"] == "skipped" and "assistant is off" in d["summary"]["note"]
    assert [(line["text"], line["chat"]) for line in d["transcript"]] == [("notes: page 4", True), ("BFS uses a queue", False), ("DFS a stack", False)]
    assert [p["id"] for p in d["people"]] == [circle["b"]["id"]]
    assert b.post(f"/api/circles/{cid}/sessions/{sid}/token", json={}).json()["detail"] == "This session has ended."
    assert b.post(f"/api/circles/{cid}/sessions/{sid}/messages", json={"body": "late"}).status_code == 400

    assert a.delete(f"/api/circles/{cid}/sessions/{sid}/transcript").status_code == 403
    assert owner.delete(f"/api/circles/{cid}/sessions/{sid}/transcript").status_code == 204
    assert b.get(f"/api/circles/{cid}/sessions/{sid}").json()["transcript"] == []


def test_room_closing_early_is_a_break_not_the_end(circle: dict[str, Any]) -> None:
    cid, a = circle["id"], circle["a"]["c"]
    sid = _plan(a, cid).json()["id"]
    _move(sid, 5)
    a.post(f"/api/circles/{cid}/sessions/{sid}/token", json={})
    assert _hook(a, {"event": "room_finished", "room": {"name": lk.room_name(cid, sid)}}).status_code == 204
    assert a.get(f"/api/circles/{cid}/sessions/{sid}").json()["status"] == "live"  # still before the planned end
    _move(sid, -61)
    assert _hook(a, {"event": "room_finished", "room": {"name": lk.room_name(cid, sid)}}).status_code == 204
    assert a.get(f"/api/circles/{cid}/sessions/{sid}").json()["status"] == "ended"


def test_a_session_nobody_ended_settles_when_its_window_closes(circle: dict[str, Any]) -> None:
    cid, a = circle["id"], circle["a"]["c"]
    sid = _plan(a, cid).json()["id"]
    _move(sid, -95)  # 60 planned + 30 grace are over
    assert a.get(f"/api/circles/{cid}/sessions").json()["sessions"][0]["status"] == "ended"


def test_summary_from_the_model_is_cleaned_and_action_items_go_to_calendars(circle: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    cid, owner, a, b = circle["id"], circle["owner"]["c"], circle["a"]["c"], circle["b"]["c"]
    a_id, b_id = circle["a"]["id"], circle["b"]["id"]
    sid = _plan(a, cid).json()["id"]
    _move(sid, 5)
    a.post(f"/api/circles/{cid}/sessions/{sid}/token", json={"transcribe": True})
    _hook(a, {"event": "participant_joined", "room": {"name": lk.room_name(cid, sid)}, "participant": {"identity": str(a_id)}})
    a.post(f"/api/circles/{cid}/sessions/{sid}/segments", json={"segments": [{"seq": 0, "start_ms": 0, "end_ms": 3000, "text": "I'll write up the BFS notes"}]})

    seen: list[str] = []

    def fake_ask(messages: list[dict[str, str]], json_mode: bool = True) -> str:
        seen.append(messages[-1]["content"])
        return json.dumps({
            "summary": "- BFS explained",
            "decisions": ["Next call Friday"],
            "action_items": [{"who": a_id, "what": "Write up the BFS notes", "due": "2026-12-10"}, {"who": 123456789, "what": "Ghost"}, {"who": b_id, "what": "Read chapter 5"}],
            "topics": ["topic:does-not-exist"],
        })

    monkeypatch.setattr(calls.llm, "enabled", lambda: True)
    monkeypatch.setattr(calls, "_ask", fake_ask)
    assert a.post(f"/api/circles/{cid}/sessions/{sid}/end").status_code == 204
    assert "I'll write up the BFS notes" in seen[0] and "MEMBERS" in seen[0]

    y = a.get(f"/api/circles/{cid}/sessions/{sid}").json()["summary"]
    assert y["state"] == "done" and y["summary_md"] == "- BFS explained" and y["topics"] == []
    assert [(x["who"], x["what"]) for x in y["action_items"]] == [(a_id, "Write up the BFS notes"), (None, "Ghost"), (b_id, "Read chapter 5")]
    assert y["attended"] == 1 and y["transcribed"] == 1

    assert b.post(f"/api/circles/{cid}/sessions/{sid}/actions/0/calendar").status_code == 403  # a's item
    r = a.post(f"/api/circles/{cid}/sessions/{sid}/actions/0/calendar")
    assert r.status_code == 201 and r.json()["date"] == "2026-12-10"
    assert a.post(f"/api/circles/{cid}/sessions/{sid}/actions/0/calendar").status_code == 400  # already added
    assert owner.post(f"/api/circles/{cid}/sessions/{sid}/actions/1/calendar").status_code == 201  # for nobody in particular
    items = a.get("/api/me/calendar?start=2026-12-10&end=2026-12-10").json()["days"][0]["items"]
    assert [i["title"] for i in items] == ["Write up the BFS notes"]
    assert a.get(f"/api/circles/{cid}/sessions/{sid}").json()["summary"]["action_items"][0]["added"] is True


def test_calendar_shows_circle_calls_in_the_students_timezone(circle: dict[str, Any]) -> None:
    from tests.test_plan_consent import _db

    cid, a, b = circle["id"], circle["a"]["c"], circle["b"]["c"]
    with _db() as db:
        db.execute(
            "INSERT INTO learner_settings (user_id, routine) VALUES (%s, '{\"tz\": \"Asia/Kolkata\"}') "
            "ON CONFLICT (user_id) DO UPDATE SET routine = COALESCE(learner_settings.routine, '{}'::jsonb) || '{\"tz\": \"Asia/Kolkata\"}'",
            (circle["b"]["id"],),
        )
    start = (datetime.now(UTC) + timedelta(days=3)).replace(hour=13, minute=0, second=0, microsecond=0)  # 18:30 in India
    r = a.post(f"/api/circles/{cid}/sessions", json={"title": "Mock interviews", "starts_at": start.isoformat(), "minutes": 90})
    assert r.status_code == 201, r.text
    day = start.date().isoformat()
    got = b.get(f"/api/me/calendar?start={day}&end={day}").json()["days"][0]["circle_sessions"]
    assert [(x["title"], x["start"], x["minutes"], x["circle"]) for x in got] == [("Mock interviews", 18 * 60 + 30, 90, "Graph gang")]
    assert circle["outsider"]["c"].get(f"/api/me/calendar?start={day}&end={day}").json()["days"][0]["circle_sessions"] == []
    b.delete(f"/api/circles/{cid}/sessions/{r.json()['id']}")  # b is not the creator: refused, still shown
    a.delete(f"/api/circles/{cid}/sessions/{r.json()['id']}")
    assert b.get(f"/api/me/calendar?start={day}&end={day}").json()["days"][0]["circle_sessions"] == []
