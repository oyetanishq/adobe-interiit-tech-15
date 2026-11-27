"""Chat with the study buddy, and the student's decisions on the changes it proposes."""

from typing import Any

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from api import chat, engine, llm, tools
from api.db import Db
from api.security import CurrentStudent

router = APIRouter(prefix="/api/me", tags=["chat"])


HISTORY_LIMIT = 120


@router.get("/chat")
def get_chat(user: CurrentStudent, db: Db) -> dict[str, Any]:
    uid = user["id"]
    sid = chat.current_session(db, uid)
    # History spans sessions: a session closing (15 min idle or "new chat") moves the buddy's context to memory,
    # but the student still sees what was said. Only the newest HISTORY_LIMIT messages are sent.
    rows = db.execute(
        "SELECT * FROM (SELECT m.id, m.session_id, m.role, m.content, m.created_at, p.id AS pid FROM chat_messages m "
        "JOIN chat_sessions s ON s.id = m.session_id LEFT JOIN proposals p ON p.id = m.proposal_id "
        "WHERE s.user_id = %s ORDER BY m.id DESC LIMIT %s) t ORDER BY id",
        (uid, HISTORY_LIMIT),
    ).fetchall()
    props = {}
    pids = [r["pid"] for r in rows if r["pid"]]
    if pids:
        for p in db.execute("SELECT * FROM proposals WHERE id = ANY(%s)", (pids,)).fetchall():
            props[p["id"]] = tools.public_proposal(p)
    return {
        "enabled": llm.enabled(),
        "session_id": sid,
        "messages": [
            {"id": r["id"], "session_id": r["session_id"], "role": r["role"], "content": r["content"], "created_at": r["created_at"].isoformat(), "proposal": props.get(r["pid"])}
            for r in rows
        ],
    }


class MessageIn(BaseModel):
    message: str = Field(min_length=1, max_length=4000)


@router.post("/chat")
def send(body: MessageIn, user: CurrentStudent) -> StreamingResponse:
    if not llm.enabled():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "The assistant is off: set LLM_MODEL and LLM_API_KEY")
    return StreamingResponse(
        chat.turn(user["id"], user["name"], body.message),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/chat/new")
def new_chat(user: CurrentStudent, db: Db) -> dict[str, int]:
    """Start a fresh conversation. The previous one is saved to long-term memory in the background."""
    return {"session_id": chat.current_session(db, user["id"], new=True)}


@router.get("/proposals")
def proposals(user: CurrentStudent, db: Db) -> list[dict[str, Any]]:
    rows = db.execute("SELECT * FROM proposals WHERE user_id = %s ORDER BY id DESC LIMIT 30", (user["id"],)).fetchall()
    return [tools.public_proposal(r) for r in rows]


class AddTestIn(BaseModel):
    topic_id: str
    count: int = Field(default=5, ge=3, le=10)


@router.post("/proposals")
def propose_test(body: AddTestIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    """'Add to my plan' on a practice suggestion: the same preview card the buddy makes, nothing applied yet."""
    try:
        out = tools.propose(db, user["id"], "add_test", {"topic_id": body.topic_id, "count": body.count})
    except tools.ToolError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    row = db.execute("SELECT * FROM proposals WHERE id = %s", (out["proposal_id"],)).fetchone()
    return tools.public_proposal(row)


class DecisionIn(BaseModel):
    accept: bool


@router.post("/proposals/{proposal_id}")
def decide(proposal_id: int, body: DecisionIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    try:
        with db.transaction():
            out = tools.decide(db, user["id"], proposal_id, body.accept)
    except LookupError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such proposal") from None
    except tools.ToolError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    return engine.to_json(out)
