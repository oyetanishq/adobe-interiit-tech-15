"""The logged-in user's own sessions: list them, log out one, or log out all the others."""

from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, Request, Response, status

from api.schemas import SessionOut
from api.security import COOKIE_NAME, COOKIE_OPTIONS, CurrentUser, current_session_id, list_sessions, revoke_session, revoke_user_sessions

router = APIRouter(prefix="/api/auth/sessions", tags=["sessions"])


@router.get("")
def my_sessions(user: CurrentUser, request: Request) -> list[SessionOut]:
    """Your sessions, newest first."""
    current = current_session_id(request)
    return [
        SessionOut(
            id=s["id"],
            created_at=datetime.fromtimestamp(int(s["created_at"]), tz=UTC),
            user_agent=s.get("user_agent", ""),
            ip=s.get("ip", ""),
            current=s["id"] == current,
        )
        for s in list_sessions(user["id"])
    ]


@router.delete("/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def log_out_session(session_id: str, user: CurrentUser, request: Request, response: Response) -> None:
    """Log out one of your sessions. Logging out the current one also clears its cookie."""
    if not revoke_session(user["id"], session_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    if session_id == current_session_id(request):
        response.delete_cookie(COOKIE_NAME, **COOKIE_OPTIONS)


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
def log_out_other_sessions(user: CurrentUser, request: Request) -> None:
    """Log out every session except the one making this request."""
    revoke_user_sessions(user["id"], keep=current_session_id(request))
