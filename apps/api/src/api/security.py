"""Passwords, Redis-backed sessions, and the logged-in-user dependencies."""

import hashlib
import secrets
import time
from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request, Response, status
from pwdlib import PasswordHash

from api.config import get_settings
from api.db import Db, redis_client

settings = get_settings()

password_hash = PasswordHash.recommended()  # argon2

# The cookie holds only a random token.
# Not named "session": every localhost port shares cookies, so a generic name could clash with other dev apps.
COOKIE_NAME = "lb_session"
# Used by both set_cookie and delete_cookie so the browser treats them as the same cookie.
# max_age is passed to set_cookie only: delete_cookie does not accept it.
COOKIE_OPTIONS: dict[str, Any] = {"path": "/", "httponly": True, "samesite": "lax", "secure": settings.cookie_secure}

# Redis layout:
#   session:<sid>             hash {user_id, created_at, user_agent, ip}; expires with the session
#   user_sessions:<user_id>   set of that user's sids, so their sessions can be listed and logged out
# sid = sha256(cookie token). It is safe to show in the API (it can't be used as a cookie), and Redis
# never holds a usable token.


def session_id(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def current_session_id(request: Request) -> str | None:
    token = request.cookies.get(COOKIE_NAME)
    return session_id(token) if token else None


def _key(sid: str) -> str:
    return f"session:{sid}"


def _user_key(user_id: int | str) -> str:
    return f"user_sessions:{user_id}"


def _delete_session(sid: str) -> bool:
    """Remove one session and its entry in its owner's set. False if it no longer existed."""
    user_id = redis_client.hget(_key(sid), "user_id")
    with redis_client.pipeline() as pipe:
        pipe.delete(_key(sid))
        if user_id:
            pipe.srem(_user_key(user_id), sid)
        deleted = pipe.execute()[0]
    return deleted == 1


def start_session(request: Request, response: Response, user_id: int) -> None:
    """Log a user in: drop any session this browser already had, then issue a fresh token."""
    old_sid = current_session_id(request)
    if old_sid:
        _delete_session(old_sid)

    token = secrets.token_urlsafe(32)
    sid = session_id(token)
    ttl = settings.session_ttl_seconds
    with redis_client.pipeline() as pipe:
        pipe.hset(
            _key(sid),
            mapping={
                "user_id": user_id,
                "created_at": int(time.time()),
                "user_agent": request.headers.get("user-agent", ""),
                "ip": request.client.host if request.client else "",
            },
        )
        pipe.expire(_key(sid), ttl)
        pipe.sadd(_user_key(user_id), sid)
        pipe.expire(_user_key(user_id), ttl)  # reset on every login, so the set outlives all its sessions
        pipe.execute()

    response.set_cookie(COOKIE_NAME, token, max_age=ttl, **COOKIE_OPTIONS)


def end_session(request: Request, response: Response) -> None:
    """Log out. Works without a valid session, so stale cookies get cleared too."""
    sid = current_session_id(request)
    if sid:
        _delete_session(sid)
    response.delete_cookie(COOKIE_NAME, **COOKIE_OPTIONS)


def list_sessions(user_id: int) -> list[dict[str, str]]:
    """The user's live sessions, newest first. Ids whose session has expired are pruned from the set."""
    sids = sorted(redis_client.smembers(_user_key(user_id)))
    with redis_client.pipeline() as pipe:
        for sid in sids:
            pipe.hgetall(_key(sid))
        rows = pipe.execute()

    live = [{"id": sid, **row} for sid, row in zip(sids, rows) if row]
    expired = [sid for sid, row in zip(sids, rows) if not row]
    if expired:
        redis_client.srem(_user_key(user_id), *expired)
    return sorted(live, key=lambda s: int(s["created_at"]), reverse=True)


def revoke_session(user_id: int, sid: str) -> bool:
    """Log out one of this user's sessions. False if it isn't theirs or is already gone."""
    if not redis_client.sismember(_user_key(user_id), sid):
        return False
    return _delete_session(sid)


def revoke_user_sessions(user_id: int, keep: str | None = None) -> None:
    """Log out all of a user's sessions, except `keep` if given."""
    sids = [sid for sid in redis_client.smembers(_user_key(user_id)) if sid != keep]
    if not sids:
        return
    with redis_client.pipeline() as pipe:
        pipe.delete(*(_key(sid) for sid in sids))
        pipe.srem(_user_key(user_id), *sids)
        pipe.execute()


# A user's profile photo version: when it last changed, in milliseconds (the photo's URL carries it, so a new
# photo is never served from cache); null without one
AVATAR_SQL = "(SELECT (extract(epoch FROM a.updated_at) * 1000)::bigint FROM user_avatars a WHERE a.user_id = users.id) AS avatar"


def current_user(request: Request, db: Db) -> dict[str, Any]:
    """The logged-in user, read fresh from Postgres on every request; 401 otherwise."""
    sid = current_session_id(request)
    user_id = redis_client.hget(_key(sid), "user_id") if sid else None
    if sid and user_id:
        user = db.execute(
            f"SELECT id, email, name, role, buddy, (role <> 'student' OR onboarded_at IS NOT NULL) AS onboarded, {AVATAR_SQL} FROM users WHERE id = %s",
            (int(user_id),),
        ).fetchone()
        if user:
            return user
        _delete_session(sid)  # the session outlived its user, e.g. a deleted student
    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not logged in")


CurrentUser = Annotated[dict[str, Any], Depends(current_user)]


def require_student(user: CurrentUser) -> dict[str, Any]:
    if user["role"] != "student":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Students only")
    return user


CurrentStudent = Annotated[dict[str, Any], Depends(require_student)]


def require_admin(user: CurrentUser) -> dict[str, Any]:
    if user["role"] != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admins only")
    return user
