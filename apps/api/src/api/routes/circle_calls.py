"""Study Together: a circle's scheduled video calls (docs/community/circle-video-calls.md).

- Any member schedules a session; its creator or the circle's owner edits or cancels it (cancelled sessions stay, so
  members see it was called off). Every change is pushed to the circle's open pages (`session` event).
- Join opens 10 minutes before the start and closes 30 minutes after the planned end. The token endpoint is the only
  gate into the call: it checks membership and the window, then signs a LiveKit token for that one room.
- Chat goes through the api (stored, length-checked, blocked people hidden); the browsers also pass each message on
  the call's data channel so it shows at once.
- Each browser transcribes its own microphone (only with the person's consent) and sends the text here.
- LiveKit's webhooks keep who is in the call, and end the session when the room closes; then the summary is written
  (api/calls.py).
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field, StringConstraints, field_validator

from api import calls, engine
from api import circles as c
from api import livekit as lk
from api.config import get_settings
from api.db import Db
from api.security import AVATAR_SQL, CurrentStudent

router = APIRouter(prefix="/api/circles", tags=["circle calls"])
hooks = APIRouter(prefix="/api/livekit", tags=["circle calls"])

Text = Annotated[str, StringConstraints(strip_whitespace=True)]
MAX_AHEAD = timedelta(days=90)
SEGMENT_BATCH = 50
LATE_UPLOADS = timedelta(minutes=5)  # transcript uploads still taken this long after a call ends


def _not_found() -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, "This session doesn't exist.")


def _bad(detail: str) -> HTTPException:
    return HTTPException(status.HTTP_400_BAD_REQUEST, detail)


def _iso(t: datetime | None) -> str | None:
    return t.isoformat() if t else None


def _role(db: Db, circle_id: int, uid: int) -> str:
    r = db.execute("SELECT role FROM circle_members WHERE circle_id = %s AND user_id = %s", (circle_id, uid)).fetchone()
    if r is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This circle doesn't exist or you're not in it.")
    return r["role"]


def _session(db: Db, circle_id: int, session_id: int) -> dict[str, Any]:
    s = db.execute("SELECT * FROM circle_sessions WHERE id = %s AND circle_id = %s", (session_id, circle_id)).fetchone()
    if s is None:
        raise _not_found()
    return s


def _can_edit(s: dict[str, Any], uid: int, role: str) -> bool:
    return s["created_by"] == uid or role == "owner"


def _person(r: dict[str, Any], prefix: str = "") -> dict[str, Any] | None:
    if r.get(f"{prefix}id") is None:
        return None
    return {"id": r[f"{prefix}id"], "name": r[f"{prefix}name"], "avatar": r[f"{prefix}avatar"]}


def _in_call(db: Db, ids: list[int]) -> dict[int, list[dict[str, Any]]]:
    if not ids:
        return {}
    rows = db.execute(
        f"SELECT p.session_id, users.id, users.name, {AVATAR_SQL} FROM circle_session_people p JOIN users ON users.id = p.user_id "
        "WHERE p.session_id = ANY(%s) AND p.in_since IS NOT NULL ORDER BY p.in_since",
        (ids,),
    ).fetchall()
    out: dict[int, list[dict[str, Any]]] = {}
    for r in rows:
        out.setdefault(r["session_id"], []).append({"id": r["id"], "name": r["name"], "avatar": r["avatar"]})
    return out


def _out(s: dict[str, Any], uid: int, role: str, in_call: list[dict[str, Any]], summary_state: str | None) -> dict[str, Any]:
    opens, closes = calls.window(s)
    return {
        "id": s["id"],
        "circle_id": s["circle_id"],
        "title": s["title"],
        "agenda": s["agenda"],
        "starts_at": _iso(s["starts_at"]),
        "ends_at": _iso(s["starts_at"] + timedelta(minutes=s["minutes"])),
        "minutes": s["minutes"],
        "opens_at": _iso(opens),
        "closes_at": _iso(closes),
        "status": calls.phase(s),
        "transcript_on": s["transcript_on"],
        "created_by": _person(s, "creator_"),
        "can_edit": _can_edit(s, uid, role),
        "in_call": in_call,
        "started_at": _iso(s["started_at"]),
        "ended_at": _iso(s["ended_at"]),
        "summary_state": summary_state,
    }


SESSION_SQL = f"""
    SELECT s.*, users.id AS creator_id, users.name AS creator_name, {AVATAR_SQL.replace(' AS avatar', ' AS creator_avatar')}, y.state AS summary_state
    FROM circle_sessions s
    LEFT JOIN users ON users.id = s.created_by
    LEFT JOIN circle_session_summaries y ON y.session_id = s.id
"""


def _one(db: Db, circle_id: int, session_id: int, uid: int, role: str) -> dict[str, Any]:
    s = db.execute(SESSION_SQL + " WHERE s.id = %s AND s.circle_id = %s", (session_id, circle_id)).fetchone()
    if s is None:
        raise _not_found()
    return _out(s, uid, role, _in_call(db, [s["id"]]).get(s["id"], []), s["summary_state"])


def _changed(circle_id: int, session_id: int) -> None:
    c.publish(circle_id, {"type": "session", "id": session_id})


# ── Scheduling ───────────────────────────────────────────────────────────────


class SessionIn(BaseModel):
    title: Annotated[Text, Field(min_length=1, max_length=100)]
    agenda: Annotated[Text, Field(max_length=1000)] = ""
    starts_at: datetime
    minutes: int = Field(ge=15, le=180)
    transcript_on: bool = True

    @field_validator("starts_at")
    @classmethod
    def aware(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            raise ValueError("give the time with its timezone")
        return v.astimezone(UTC)


def _check_time(db: Db, circle_id: int, body: SessionIn, skip: int | None = None) -> None:
    now = calls.now()
    if body.starts_at < now - timedelta(minutes=1):
        raise _bad("Pick a start time that hasn't passed.")
    if body.starts_at > now + MAX_AHEAD:
        raise _bad("Sessions can be planned up to 90 days ahead.")
    clash = db.execute(
        "SELECT title, starts_at FROM circle_sessions WHERE circle_id = %s AND status IN ('scheduled', 'live') AND id <> %s "
        "AND starts_at < %s AND starts_at + make_interval(mins => minutes) > %s LIMIT 1",
        (circle_id, skip or 0, body.starts_at + timedelta(minutes=body.minutes), body.starts_at),
    ).fetchone()
    if clash:
        raise _bad(f"It overlaps “{clash['title']}”, already planned for this circle.")


@router.get("/{circle_id}/sessions")
def sessions(circle_id: int, user: CurrentStudent, db: Db) -> dict[str, Any]:
    """The circle's sessions: upcoming and live first (soonest first), then the last 20 past or cancelled."""
    uid = user["id"]
    role = _role(db, circle_id, uid)
    calls.settle(db, circle_id)
    rows = db.execute(
        SESSION_SQL + " WHERE s.circle_id = %s AND (s.status IN ('scheduled', 'live') OR s.starts_at > now() - interval '60 days') ORDER BY s.starts_at",
        (circle_id,),
    ).fetchall()
    who = _in_call(db, [r["id"] for r in rows])
    items = [_out(r, uid, role, who.get(r["id"], []), r["summary_state"]) for r in rows]
    current = [s for s in items if s["status"] in ("upcoming", "open", "live")]
    past = sorted((s for s in items if s["status"] in ("ended", "cancelled")), key=lambda s: s["starts_at"], reverse=True)[:20]
    return {"sessions": current + past, "calls_enabled": lk.enabled(), "server_time": calls.now().isoformat()}


@router.post("/{circle_id}/sessions", status_code=status.HTTP_201_CREATED)
def create(circle_id: int, body: SessionIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    uid = user["id"]
    role = _role(db, circle_id, uid)
    _check_time(db, circle_id, body)
    r = db.execute(
        "INSERT INTO circle_sessions (circle_id, created_by, title, agenda, starts_at, minutes, transcript_on) VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (circle_id, uid, body.title, body.agenda, body.starts_at, body.minutes, body.transcript_on),
    ).fetchone()
    _changed(circle_id, r["id"])
    return _one(db, circle_id, r["id"], uid, role)


@router.patch("/{circle_id}/sessions/{session_id}")
def edit(circle_id: int, session_id: int, body: SessionIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    uid = user["id"]
    role = _role(db, circle_id, uid)
    s = _session(db, circle_id, session_id)
    if not _can_edit(s, uid, role):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the person who planned it, or the circle's owner, can change it.")
    if s["status"] != "scheduled" or calls.phase(s) not in ("upcoming", "open"):
        raise _bad("This session has already started or finished.")
    _check_time(db, circle_id, body, skip=session_id)
    db.execute(
        "UPDATE circle_sessions SET title = %s, agenda = %s, starts_at = %s, minutes = %s, transcript_on = %s, updated_at = now() WHERE id = %s",
        (body.title, body.agenda, body.starts_at, body.minutes, body.transcript_on, session_id),
    )
    _changed(circle_id, session_id)
    return _one(db, circle_id, session_id, uid, role)


@router.delete("/{circle_id}/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def cancel(circle_id: int, session_id: int, user: CurrentStudent, db: Db) -> None:
    """Cancel a session that hasn't started. It stays in the list as cancelled."""
    uid = user["id"]
    role = _role(db, circle_id, uid)
    s = _session(db, circle_id, session_id)
    if not _can_edit(s, uid, role):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the person who planned it, or the circle's owner, can cancel it.")
    if s["status"] == "live":
        raise _bad("The call is on. End it for everyone instead.")
    if s["status"] != "scheduled":
        raise _bad("This session is already over.")
    db.execute("UPDATE circle_sessions SET status = 'cancelled', updated_at = now() WHERE id = %s", (session_id,))
    _changed(circle_id, session_id)


@router.get("/{circle_id}/sessions/{session_id}")
def detail(circle_id: int, session_id: int, user: CurrentStudent, db: Db) -> dict[str, Any]:
    """A session with who came, and after the call its summary and transcript."""
    uid = user["id"]
    role = _role(db, circle_id, uid)
    calls.settle(db, circle_id)
    out = _one(db, circle_id, session_id, uid, role)
    people = db.execute(
        f"SELECT users.id, users.name, {AVATAR_SQL}, p.joined_at, p.seconds_in_call + COALESCE(GREATEST(0, extract(epoch FROM now() - p.in_since))::int, 0) AS seconds, "
        "p.consent_transcript FROM circle_session_people p JOIN users ON users.id = p.user_id WHERE p.session_id = %s AND p.joined_at IS NOT NULL ORDER BY p.joined_at",
        (session_id,),
    ).fetchall()
    out["people"] = [{"id": p["id"], "name": p["name"], "avatar": p["avatar"], "seconds": p["seconds"], "transcribed": p["consent_transcript"]} for p in people]
    y = db.execute("SELECT * FROM circle_session_summaries WHERE session_id = %s", (session_id,)).fetchone()
    out["summary"] = None
    if y:
        out["summary"] = {
            "state": y["state"],
            "note": y["note"],
            "summary_md": y["summary_md"],
            "decisions": y["decisions"],
            "action_items": [{**a, "index": i, "added": uid in a.get("added_by", [])} for i, a in enumerate(y["action_items"])],
            "topics": y["topics"],
            "transcribed": y["transcribed"],
            "attended": y["attended"],
        }
    out["transcript"] = []
    if out["status"] == "ended":
        blocked = {r["blocked_id"] for r in db.execute("SELECT blocked_id FROM circle_blocks WHERE user_id = %s", (uid,)).fetchall()}
        segs = db.execute(
            "SELECT g.start_ms, g.user_id, g.text, u.name FROM circle_session_segments g JOIN users u ON u.id = g.user_id WHERE g.session_id = %s ORDER BY g.start_ms, g.id",
            (session_id,),
        ).fetchall()
        msgs = db.execute("SELECT m.*, u.name FROM circle_session_messages m LEFT JOIN users u ON u.id = m.user_id WHERE m.session_id = %s ORDER BY m.id", (session_id,)).fetchall()
        started_at = _session(db, circle_id, session_id)["started_at"]
        lines = calls.transcript_lines([dict(g) for g in segs], [dict(m) for m in msgs], started_at)
        out["transcript"] = [{**line, "at": calls.stamp(line["ms"])} for line in lines if line["user_id"] not in blocked]
    return out


# ── Joining ──────────────────────────────────────────────────────────────────


class JoinIn(BaseModel):
    transcribe: bool = False


@router.post("/{circle_id}/sessions/{session_id}/token")
def token(circle_id: int, session_id: int, body: JoinIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    """The way into the call: a LiveKit token for this session's room, inside the join window only."""
    uid = user["id"]
    role = _role(db, circle_id, uid)
    if not lk.enabled():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Video calls aren't set up on this server.")
    calls.settle(db, circle_id)
    s = _session(db, circle_id, session_id)
    ph = calls.phase(s)
    if ph == "cancelled":
        raise _bad("This session was cancelled.")
    if ph == "ended":
        raise _bad("This session has ended.")
    if ph == "upcoming":
        opens, _ = calls.window(s)
        raise _bad(f"You can join from {opens.isoformat()}, 10 minutes before it starts.")
    room = lk.room_name(circle_id, session_id)
    size = db.execute("SELECT size FROM circles WHERE id = %s", (circle_id,)).fetchone()["size"]
    try:
        lk.create_room(room, max_participants=size)
    except lk.LiveKitError as e:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "The video server isn't answering. Try again in a moment.") from e
    started = db.execute(
        "UPDATE circle_sessions SET status = 'live', started_at = COALESCE(started_at, now()), updated_at = now() WHERE id = %s RETURNING started_at, status", (session_id,)
    ).fetchone()
    transcribe = bool(body.transcribe and s["transcript_on"])
    db.execute(
        "INSERT INTO circle_session_people (session_id, user_id, consent_transcript) VALUES (%s, %s, %s) "
        "ON CONFLICT (session_id, user_id) DO UPDATE SET consent_transcript = EXCLUDED.consent_transcript",
        (session_id, uid, transcribe),
    )
    if ph != "live":
        _changed(circle_id, session_id)
    me = db.execute(f"SELECT id, name, {AVATAR_SQL} FROM users WHERE id = %s", (uid,)).fetchone()
    blocked = [r["blocked_id"] for r in db.execute("SELECT blocked_id FROM circle_blocks WHERE user_id = %s", (uid,)).fetchall()]
    _, closes = calls.window(s)
    return {
        "url": get_settings().livekit_public_url,
        "token": lk.join_token(identity=str(uid), name=me["name"], room=room, metadata=json.dumps({"avatar": me["avatar"]})),
        "room": room,
        "server_time": calls.now().isoformat(),
        "started_at": _iso(started["started_at"]),
        "ends_at": _iso(s["starts_at"] + timedelta(minutes=s["minutes"])),
        "closes_at": _iso(closes),
        "me": {"id": uid, "name": me["name"], "avatar": me["avatar"]},
        "transcribe": transcribe,
        "transcript_on": s["transcript_on"],
        "can_end": _can_edit(s, uid, role),
        "blocked": blocked,
        "session": _one(db, circle_id, session_id, uid, role),
    }


class ConsentIn(BaseModel):
    transcribe: bool


@router.post("/{circle_id}/sessions/{session_id}/consent")
def consent(circle_id: int, session_id: int, body: ConsentIn, user: CurrentStudent, db: Db) -> dict[str, bool]:
    """Turn transcribing your own voice on or off during the call."""
    uid = user["id"]
    _role(db, circle_id, uid)
    s = _session(db, circle_id, session_id)
    on = bool(body.transcribe and s["transcript_on"])
    r = db.execute("UPDATE circle_session_people SET consent_transcript = %s WHERE session_id = %s AND user_id = %s RETURNING 1", (on, session_id, uid)).fetchone()
    if r is None:
        raise _bad("Join the call first.")
    return {"transcribe": on}


@router.post("/{circle_id}/sessions/{session_id}/end", status_code=status.HTTP_204_NO_CONTENT)
def end(circle_id: int, session_id: int, user: CurrentStudent, db: Db) -> None:
    """End the call for everyone (its creator or the circle's owner), then write the summary."""
    uid = user["id"]
    role = _role(db, circle_id, uid)
    s = _session(db, circle_id, session_id)
    if not _can_edit(s, uid, role):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the person who planned it, or the circle's owner, can end it.")
    if s["status"] in ("ended", "cancelled"):
        return
    _finish(db, circle_id, session_id)
    if lk.enabled():
        try:
            lk.delete_room(lk.room_name(circle_id, session_id))
        except lk.LiveKitError:
            pass  # the room closes on its own once empty


def _finish(db: Db, circle_id: int, session_id: int) -> None:
    r = db.execute(
        "UPDATE circle_sessions SET status = 'ended', ended_at = now(), updated_at = now() WHERE id = %s AND status IN ('scheduled', 'live') RETURNING started_at",
        (session_id,),
    ).fetchone()
    calls.close_presence(db, session_id)
    if r is None:
        return
    _changed(circle_id, session_id)
    if r["started_at"] is not None:
        calls.start_summary(session_id)


# ── Chat ─────────────────────────────────────────────────────────────────────


def _message(r: dict[str, Any]) -> dict[str, Any]:
    return {"id": r["id"], "author": _person(r, "author_"), "body": r["body"], "sent_at": _iso(r["sent_at"])}


MESSAGE_SQL = f"""
    SELECT m.id, m.body, m.sent_at, users.id AS author_id, users.name AS author_name, {AVATAR_SQL.replace(' AS avatar', ' AS author_avatar')}
    FROM circle_session_messages m LEFT JOIN users ON users.id = m.user_id
"""


@router.get("/{circle_id}/sessions/{session_id}/messages")
def messages(circle_id: int, session_id: int, user: CurrentStudent, db: Db) -> list[dict[str, Any]]:
    uid = user["id"]
    _role(db, circle_id, uid)
    _session(db, circle_id, session_id)
    rows = db.execute(
        MESSAGE_SQL + " WHERE m.session_id = %s AND (m.user_id IS NULL OR m.user_id NOT IN (SELECT blocked_id FROM circle_blocks WHERE user_id = %s)) ORDER BY m.id DESC LIMIT 300",
        (session_id, uid),
    ).fetchall()
    return [_message(r) for r in reversed(rows)]


class MessageIn(BaseModel):
    body: Annotated[Text, Field(min_length=1, max_length=1000)]


@router.post("/{circle_id}/sessions/{session_id}/messages", status_code=status.HTTP_201_CREATED)
def send(circle_id: int, session_id: int, body: MessageIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    uid = user["id"]
    _role(db, circle_id, uid)
    s = _session(db, circle_id, session_id)
    if calls.phase(s) not in ("open", "live"):
        raise _bad("The call isn't on.")
    r = db.execute("INSERT INTO circle_session_messages (session_id, user_id, body) VALUES (%s, %s, %s) RETURNING id", (session_id, uid, body.body)).fetchone()
    return _message(db.execute(MESSAGE_SQL + " WHERE m.id = %s", (r["id"],)).fetchone())


# ── Transcript ───────────────────────────────────────────────────────────────


class SegmentIn(BaseModel):
    seq: int = Field(ge=0, le=1_000_000)
    start_ms: int = Field(ge=0)
    end_ms: int = Field(ge=0)
    text: Annotated[Text, Field(min_length=1, max_length=2000)]


class SegmentsIn(BaseModel):
    segments: list[SegmentIn] = Field(max_length=SEGMENT_BATCH)


@router.post("/{circle_id}/sessions/{session_id}/segments")
def segments(circle_id: int, session_id: int, body: SegmentsIn, user: CurrentStudent, db: Db) -> dict[str, int]:
    """Lines of your own speech, transcribed in your browser. Only while the call is on (and a few minutes after),
    only when transcripts are on for the session and you agreed. A line sent twice is kept once."""
    uid = user["id"]
    _role(db, circle_id, uid)
    s = _session(db, circle_id, session_id)
    late = s["status"] == "ended" and s["ended_at"] and calls.now() - s["ended_at"] < LATE_UPLOADS
    if calls.phase(s) not in ("open", "live") and not late:
        raise _bad("The call isn't on.")
    if not s["transcript_on"]:
        raise _bad("Transcripts are off for this session.")
    p = db.execute("SELECT consent_transcript FROM circle_session_people WHERE session_id = %s AND user_id = %s", (session_id, uid)).fetchone()
    if not p or not p["consent_transcript"]:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Turn on “Transcribe my voice” first.")
    limit_ms = (s["minutes"] + 60) * 60_000
    saved = 0
    for g in body.segments:
        if g.end_ms < g.start_ms or g.end_ms - g.start_ms > 60_000 or g.start_ms > limit_ms:
            continue
        r = db.execute(
            "INSERT INTO circle_session_segments (session_id, user_id, client_seq, start_ms, end_ms, text) VALUES (%s, %s, %s, %s, %s, %s) "
            "ON CONFLICT (session_id, user_id, client_seq) DO NOTHING RETURNING 1",
            (session_id, uid, g.seq, g.start_ms, g.end_ms, g.text),
        ).fetchone()
        saved += r is not None
    return {"saved": saved}


@router.delete("/{circle_id}/sessions/{session_id}/transcript", status_code=status.HTTP_204_NO_CONTENT)
def delete_transcript(circle_id: int, session_id: int, user: CurrentStudent, db: Db) -> None:
    """The circle's owner deletes a call's transcript (spoken lines and chat). The summary stays."""
    uid = user["id"]
    if _role(db, circle_id, uid) != "owner":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the circle's owner can delete a transcript.")
    s = _session(db, circle_id, session_id)
    if s["status"] != "ended":
        raise _bad("Wait until the call is over.")
    db.execute("DELETE FROM circle_session_segments WHERE session_id = %s", (session_id,))
    db.execute("DELETE FROM circle_session_messages WHERE session_id = %s", (session_id,))
    _changed(circle_id, session_id)


# ── Summary ──────────────────────────────────────────────────────────────────


@router.post("/{circle_id}/sessions/{session_id}/summary", status_code=status.HTTP_202_ACCEPTED)
def retry_summary(circle_id: int, session_id: int, user: CurrentStudent, db: Db) -> dict[str, str]:
    """Write the summary again after it failed or was skipped (its creator or the circle's owner)."""
    uid = user["id"]
    role = _role(db, circle_id, uid)
    s = _session(db, circle_id, session_id)
    if not _can_edit(s, uid, role):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the person who planned it, or the circle's owner, can do this.")
    if s["status"] != "ended":
        raise _bad("Wait until the call is over.")
    calls.start_summary(session_id, delay_s=0, retry=True)
    return {"state": "running"}


@router.post("/{circle_id}/sessions/{session_id}/actions/{index}/calendar", status_code=status.HTTP_201_CREATED)
def add_action(circle_id: int, session_id: int, index: int, user: CurrentStudent, db: Db) -> dict[str, Any]:
    """Put an action item from the summary in your own calendar, as a task on its due date (or today). Only the
    person it is for, or anyone in the circle when it is for nobody in particular."""
    uid = user["id"]
    _role(db, circle_id, uid)
    _session(db, circle_id, session_id)
    with db.transaction():
        y = db.execute("SELECT action_items FROM circle_session_summaries WHERE session_id = %s AND state = 'done' FOR UPDATE", (session_id,)).fetchone()
        if y is None or not 0 <= index < len(y["action_items"]):
            raise _not_found()
        items = y["action_items"]
        a = items[index]
        if a.get("who") not in (None, uid):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "This one is for someone else.")
        if uid in a.get("added_by", []):
            raise _bad("It's already in your calendar.")
        day = a.get("due") or engine.today_for(db, uid).isoformat()
        item = db.execute(
            "INSERT INTO calendar_items (user_id, kind, title, day, all_day, notes) VALUES (%s, 'task', %s, %s, true, %s) RETURNING id",
            (uid, a["what"][:100], day, f"From a Study Together call: {_session(db, circle_id, session_id)['title']}"[:500]),
        ).fetchone()
        a["added_by"] = [*a.get("added_by", []), uid]
        db.execute("UPDATE circle_session_summaries SET action_items = %s WHERE session_id = %s", (json.dumps(items), session_id))
    return {"calendar_item_id": item["id"], "date": day}


# ── LiveKit webhooks ─────────────────────────────────────────────────────────


@hooks.post("/webhook", status_code=status.HTTP_204_NO_CONTENT)
async def webhook(request: Request) -> None:
    """Who joined and left, and when a room closed. Signed by LiveKit with our API secret."""
    from fastapi.concurrency import run_in_threadpool

    if not lk.enabled():
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    body = await request.body()
    try:
        event = lk.verify_webhook(body, request.headers.get("authorization"))
    except lk.LiveKitError as e:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed by our LiveKit.") from e
    await run_in_threadpool(_apply, event)


def _apply(event: dict[str, Any]) -> None:
    from api.db import connect

    kind = event.get("event")
    ids = lk.parse_room((event.get("room") or {}).get("name", ""))
    if ids is None:
        return
    circle_id, session_id = ids
    identity = (event.get("participant") or {}).get("identity", "")
    with connect() as db:
        if db.execute("SELECT 1 FROM circle_sessions WHERE id = %s AND circle_id = %s", (session_id, circle_id)).fetchone() is None:
            return
        if kind == "participant_joined" and identity.isdigit():
            db.execute(
                "INSERT INTO circle_session_people (session_id, user_id, joined_at, in_since) VALUES (%s, %s, now(), now()) "
                "ON CONFLICT (session_id, user_id) DO UPDATE SET joined_at = COALESCE(circle_session_people.joined_at, now()), in_since = now(), left_at = NULL",
                (session_id, int(identity)),
            )
            _changed(circle_id, session_id)
        elif kind == "participant_left" and identity.isdigit():
            calls.close_presence(db, session_id, int(identity))
            _changed(circle_id, session_id)
        elif kind == "room_finished":
            # Everyone left. Before the planned end that is a break, not the end: the session stays open to rejoin
            # (and settles when its window closes). From the planned end on, the call is over.
            calls.close_presence(db, session_id)
            s = db.execute("SELECT starts_at, minutes FROM circle_sessions WHERE id = %s", (session_id,)).fetchone()
            if calls.now() >= s["starts_at"] + timedelta(minutes=s["minutes"]):
                _finish(db, circle_id, session_id)
            else:
                _changed(circle_id, session_id)
