"""Chat with the study buddy, and the student's decisions on the changes it proposes."""

from typing import Any, Literal

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from api import chat, engine, llm, tools
from api.db import Db
from api.routes.tracks import FitIn, _fit_label, _fix
from api.security import CurrentStudent

router = APIRouter(prefix="/api/me", tags=["chat"])


HISTORY_LIMIT = 120


def _messages(db: Db, session_id: int) -> list[dict[str, Any]]:
    rows = db.execute(
        "SELECT * FROM (SELECT m.id, m.session_id, m.role, m.content, m.created_at, m.cards, p.id AS pid FROM chat_messages m "
        "LEFT JOIN proposals p ON p.id = m.proposal_id WHERE m.session_id = %s ORDER BY m.id DESC LIMIT %s) t ORDER BY id",
        (session_id, HISTORY_LIMIT),
    ).fetchall()
    props = {}
    pids = [r["pid"] for r in rows if r["pid"]]
    if pids:
        for p in db.execute("SELECT * FROM proposals WHERE id = ANY(%s)", (pids,)).fetchall():
            props[p["id"]] = tools.public_proposal(p)
    return [
        {"id": r["id"], "session_id": r["session_id"], "role": r["role"], "content": r["content"], "created_at": r["created_at"].isoformat(), "proposal": props.get(r["pid"]), "cards": r["cards"] or []}
        for r in rows
    ]


def _sessions(db: Db, uid: int) -> list[dict[str, Any]]:
    """Past conversations for My Buddy's History, each with its first question and the title the student gave it, if any. Ordered by their last message,
    newest first, so the list stays put when a conversation is only opened (opening bumps chat_sessions.last_at to
    make it current); writing in one moves it to the top. `last_at` here is that last message's time."""
    rows = db.execute(
        "SELECT s.id, s.started_at, s.title, max(m.created_at) AS last_at, count(m.id) AS messages, "
        "(SELECT content FROM chat_messages WHERE session_id = s.id AND role = 'user' ORDER BY id LIMIT 1) AS first "
        "FROM chat_sessions s JOIN chat_messages m ON m.session_id = s.id WHERE s.user_id = %s "
        "GROUP BY s.id, s.title ORDER BY max(m.created_at) DESC, s.id DESC LIMIT 50",
        (uid,),
    ).fetchall()
    return [{"id": r["id"], "started_at": r["started_at"].isoformat(), "last_at": r["last_at"].isoformat(), "messages": r["messages"], "first": (r["first"] or "")[:140], "title": r["title"]} for r in rows]


@router.get("/chat")
def get_chat(user: CurrentStudent, db: Db) -> dict[str, Any]:
    """The current conversation (My Buddy shows one at a time) and the past ones for History."""
    uid = user["id"]
    sid = chat.current_session(db, uid)
    return {"enabled": llm.enabled(), "session_id": sid, "messages": _messages(db, sid), "sessions": _sessions(db, uid)}


@router.post("/chat/sessions/{session_id}/open")
def open_session(session_id: int, user: CurrentStudent, db: Db) -> dict[str, Any]:
    """Reopen a past conversation to continue it."""
    try:
        sid = chat.open_session(db, user["id"], session_id)
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    return {"session_id": sid, "messages": _messages(db, sid)}


TITLE_MAX = 80


class TitleIn(BaseModel):
    """A conversation's new name. Empty clears it, and the list shows the first question again."""

    title: str = Field(default="", max_length=TITLE_MAX)


@router.patch("/chat/sessions/{session_id}")
def rename_session(session_id: int, body: TitleIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    """Rename one of the student's conversations."""
    title = " ".join(body.title.split()) or None
    row = db.execute("UPDATE chat_sessions SET title = %s WHERE id = %s AND user_id = %s RETURNING id", (title, session_id, user["id"])).fetchone()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such conversation")
    return {"id": session_id, "title": title}


class PageIn(BaseModel):
    """The page the student opened the buddy from."""

    path: str = Field(default="", max_length=200)
    label: str = Field(default="", max_length=200)
    activity: str = Field(default="", max_length=200)


class MessageIn(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    page: PageIn | None = None


@router.post("/chat")
def send(body: MessageIn, user: CurrentStudent) -> StreamingResponse:
    if not llm.enabled():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "The assistant is off: set LLM_MODEL and LLM_API_KEY")
    return StreamingResponse(
        chat.turn(user["id"], user["name"], body.message, body.page.model_dump() if body.page else None),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.delete("/chat")
def forget(user: CurrentStudent, db: Db) -> dict[str, str]:
    """Clear buddy memory (Profile): its memory of the student and every conversation."""
    chat.forget(db, user["id"])
    return {"status": "cleared"}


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
    # with a rejection: why (optional), and for an elective choice whether to rule the course out for good
    reason: Literal["too_much_work", "not_interested", "already_know", "wrong_time", "other"] | None = None
    rule_out: bool = False


@router.delete("/locks/{lock_id}", status_code=status.HTTP_204_NO_CONTENT)
def release_lock(lock_id: int, user: CurrentStudent, db: Db) -> None:
    """The student changed their mind about something they ruled out: later previews may include it again."""
    try:
        tools.release_lock(db, user["id"], lock_id)
    except LookupError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such lock") from None


@router.post("/proposals/{proposal_id}/fit")
def with_fit(proposal_id: int, body: FitIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    """A change that doesn't fit by the target date, and what makes it fit, as one new card (the chat's "not possible"
    card showed no way out, B15). The fix is one of the card's own alternatives; nothing is saved until accepted."""
    uid = user["id"]
    row = db.execute("SELECT * FROM proposals WHERE id = %s AND user_id = %s", (proposal_id, uid)).fetchone()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such proposal")
    if row["status"] != "impossible" or not (row["preview"].get("alternatives") or {}):
        raise HTTPException(status.HTTP_409_CONFLICT, "Only a change that doesn't fit by your date can take a fix")
    change = row["change"]
    first = change["args"]["changes"] if change["tool"] == "change_several" else [{"tool": change["tool"], "args": change["args"]}]
    try:
        out = tools.propose(db, uid, "change_several", {"changes": [*first, _fix(db, uid, body)]})
    except tools.ToolError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    label = f"{row['preview'].get('label') or 'This change'} + {_fit_label(body)}"
    db.execute("UPDATE proposals SET preview = jsonb_set(preview, '{label}', to_jsonb(%s::text)) WHERE id = %s", (label, out["proposal_id"]))
    return tools.public_proposal(db.execute("SELECT * FROM proposals WHERE id = %s", (out["proposal_id"],)).fetchone())


@router.post("/proposals/{proposal_id}")
def decide(proposal_id: int, body: DecisionIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    try:
        with db.transaction():
            out = tools.decide(db, user["id"], proposal_id, body.accept, reason=body.reason, rule_out=body.rule_out)
    except LookupError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such proposal") from None
    except tools.ToolError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    return engine.to_json(out)
