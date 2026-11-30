"""The bell (docs/proactive-buddy.md): what the buddy said first, and the student's answers to it.

- GET lists the latest notifications, and marks the student as seen (the background loop only checks students
  seen in the last two weeks).
- A chip answer is saved on the notification and to the buddy's memory. A chip that proposes a change makes the
  same preview card the chat makes; nothing changes until the student accepts it.
- "Reply in chat" starts a new conversation that opens with the buddy's message.
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from api import chat, proactive, tools
from api.db import Db
from api.security import CurrentStudent

router = APIRouter(prefix="/api/me/notifications", tags=["notifications"])

LIMIT = 20


def _row(db: Db, uid: int, nid: int) -> dict[str, Any]:
    row = db.execute("SELECT * FROM buddy_notifications WHERE id = %s AND user_id = %s", (nid, uid)).fetchone()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such notification")
    return row


def _proposal(db: Db, pid: int | None) -> dict[str, Any] | None:
    if pid is None:
        return None
    p = db.execute("SELECT * FROM proposals WHERE id = %s", (pid,)).fetchone()
    return tools.public_proposal(p) if p else None


@router.get("")
def notifications(user: CurrentStudent, db: Db) -> dict[str, Any]:
    db.execute(
        "UPDATE learner_settings SET last_seen_at = now() WHERE user_id = %s AND (last_seen_at IS NULL OR last_seen_at < now() - interval '5 minutes')",
        (user["id"],),
    )
    rows = db.execute(
        "SELECT * FROM buddy_notifications WHERE user_id = %s AND status <> 'dismissed' ORDER BY created_at DESC, id DESC LIMIT %s",
        (user["id"], LIMIT),
    ).fetchall()
    voice = db.execute("SELECT buddy_voice FROM learner_settings WHERE user_id = %s", (user["id"],)).fetchone()
    return {
        "items": [proactive.public(r, _proposal(db, r["proposal_id"])) for r in rows],
        "unread": sum(r["status"] == "unread" for r in rows),
        "voice": voice["buddy_voice"] if voice else "normal",
    }


@router.post("/read")
def read_all(user: CurrentStudent, db: Db) -> dict[str, str]:
    """Opening the bell marks what is in it as read (questions stay open until answered)."""
    db.execute("UPDATE buddy_notifications SET status = 'read' WHERE user_id = %s AND status = 'unread'", (user["id"],))
    return {"status": "ok"}


@router.post("/{nid}/dismiss")
def dismiss(nid: int, user: CurrentStudent, db: Db) -> dict[str, str]:
    _row(db, user["id"], nid)
    db.execute("UPDATE buddy_notifications SET status = 'dismissed' WHERE id = %s", (nid,))
    return {"status": "dismissed"}


class AnswerIn(BaseModel):
    chip: str


@router.post("/{nid}/answer")
def answer(nid: int, body: AnswerIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    row = _row(db, user["id"], nid)
    if row["status"] == "answered":
        raise HTTPException(status.HTTP_409_CONFLICT, "You already answered this one")
    picked = next((c for c in row["chips"] if c["id"] == body.chip), None)
    if picked is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Not one of the answers")
    action = picked.get("action") or {}
    pid = None
    if "propose" in action:
        try:
            out = tools.propose(db, user["id"], action["propose"]["tool"], action["propose"]["args"])
        except tools.ToolError as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, f"I couldn’t prepare that: {exc}") from None
        pid = out["proposal_id"]
    row = db.execute(
        "UPDATE buddy_notifications SET status = 'answered', answer = %s, proposal_id = COALESCE(%s, proposal_id) WHERE id = %s RETURNING *",
        (picked["label"], pid, nid),
    ).fetchone()
    proactive.remember(user["id"], nid, row["body"], picked["label"])
    return proactive.public(row, _proposal(db, row["proposal_id"]))


@router.post("/{nid}/chat")
def reply_in_chat(nid: int, user: CurrentStudent, db: Db) -> dict[str, int]:
    """Start a new conversation that opens with the buddy's message; the page then opens My Buddy."""
    row = _row(db, user["id"], nid)
    sid = chat.current_session(db, user["id"], new=True)
    db.execute("INSERT INTO chat_messages (session_id, role, content) VALUES (%s, 'assistant', %s)", (sid, row["body"]))
    db.execute("UPDATE chat_sessions SET last_at = now() WHERE id = %s", (sid,))
    if row["status"] != "answered":
        db.execute("UPDATE buddy_notifications SET status = 'answered', answer = 'Replied in chat' WHERE id = %s", (nid,))
    return {"session_id": sid}


class VoiceIn(BaseModel):
    voice: Literal["quiet", "normal", "chatty"]


@router.put("/voice")
def set_voice(body: VoiceIn, user: CurrentStudent, db: Db) -> dict[str, str]:
    """How often the buddy may speak up: quiet 1, normal 3, chatty 5 a day."""
    from api import engine

    engine.update_settings(db, user["id"], buddy_voice=body.voice)
    return {"voice": body.voice}


@router.post("/check")
def check_now(user: CurrentStudent, db: Db) -> dict[str, Any]:
    """Run the buddy's checks for this student now, without waiting for the loop (demos, after a clock jump).
    The usual limits apply, except the two-hour gap between messages."""
    made = proactive.run_for(db, user["id"], ignore_gap=True)
    return {"made": len(made)}
