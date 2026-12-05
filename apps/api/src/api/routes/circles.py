"""Study Circles (docs/community/study-circles.md).

- Your circles, invitations to you, your requests to join, and Discover (open circles, best match first).
- A circle: its members and what each can help with, the feed (messages and doubts with reply threads), the
  library (links), and for the owner the requests, invites and settings.
- /live is a websocket that pushes the circle's changes to its open pages. Changes are always made with the normal
  API calls; the socket only tells the other pages (api.circles.publish → Redis → every API process → sockets).

Seats: members plus invites that are still valid never exceed the size. A request doesn't hold a seat; accepting it
needs one.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
from datetime import datetime
from typing import Annotated, Any, Literal

import redis.asyncio as aioredis
from fastapi import APIRouter, HTTPException, Query, WebSocket, WebSocketDisconnect, status
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field, StringConstraints, field_validator

from api import circles as c
from api.config import get_settings
from api.db import Db, connect, redis_client
from api.security import AVATAR_SQL, COOKIE_NAME, CurrentStudent, session_id

router = APIRouter(prefix="/api/circles", tags=["circles"])

Goal = Literal["academic", "career", "both", "project"]
Visibility = Literal["open", "private"]
LinkKind = Literal["notes", "past_questions", "revision", "project", "video", "other"]
Text = Annotated[str, StringConstraints(strip_whitespace=True)]
PAGE = 40
MAX_CIRCLES = 6  # circles one student can be in at once


def _not_found() -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, "This circle doesn't exist or you're not in it.")


def _bad(detail: str) -> HTTPException:
    return HTTPException(status.HTTP_400_BAD_REQUEST, detail)


def _ms(t: datetime | None) -> str | None:
    return t.isoformat() if t else None


# ── Reading ──────────────────────────────────────────────────────────────────


def _role(db: Db, circle_id: int, uid: int) -> str | None:
    r = db.execute("SELECT role FROM circle_members WHERE circle_id = %s AND user_id = %s", (circle_id, uid)).fetchone()
    return r["role"] if r else None


def _member(db: Db, circle_id: int, uid: int) -> str:
    role = _role(db, circle_id, uid)
    if role is None:
        raise _not_found()
    return role


def _owner(db: Db, circle_id: int, uid: int) -> None:
    if _member(db, circle_id, uid) != "owner":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the circle's owner can do this.")


def _members(db: Db, ids: list[int]) -> dict[int, list[dict[str, Any]]]:
    """The members of each circle, owner first, then by when they joined."""
    if not ids:
        return {}
    rows = db.execute(
        f"""
        SELECT m.circle_id, m.role, m.joined_at, users.id, users.name, {AVATAR_SQL}, s.current_semester AS semester
        FROM circle_members m JOIN users ON users.id = m.user_id LEFT JOIN students s ON s.user_id = users.id
        WHERE m.circle_id = ANY(%s)
        ORDER BY m.circle_id, m.role = 'owner' DESC, m.joined_at, users.id
        """,
        (ids,),
    ).fetchall()
    out: dict[int, list[dict[str, Any]]] = {}
    for r in rows:
        out.setdefault(r["circle_id"], []).append(
            {"id": r["id"], "name": r["name"], "avatar": r["avatar"], "role": r["role"], "semester": r["semester"], "joined_at": _ms(r["joined_at"])}
        )
    return out


def _summaries(db: Db, uid: int, where: str, params: tuple[Any, ...]) -> list[dict[str, Any]]:
    """Circles as cards: who is in them, free seats, and the latest message and open doubts."""
    rows = db.execute(
        f"""
        SELECT ci.*, me.role AS my_role,
            (SELECT count(*) FROM circle_invites i WHERE i.circle_id = ci.id AND i.expires_at > now()) AS invited,
            (SELECT count(*) FROM circle_posts p WHERE p.circle_id = ci.id AND p.doubt AND p.solved_at IS NULL) AS open_doubts,
            (SELECT count(*) FROM circle_links l WHERE l.circle_id = ci.id) AS links,
            last.body AS last_body, last.created_at AS last_at, last.doubt AS last_doubt, lu.name AS last_author
        FROM circles ci
        LEFT JOIN circle_members me ON me.circle_id = ci.id AND me.user_id = %s
        LEFT JOIN LATERAL (
            SELECT p.body, p.created_at, p.doubt, p.author_id FROM circle_posts p
            WHERE p.circle_id = ci.id AND p.parent_id IS NULL
              AND (p.author_id IS NULL OR p.author_id NOT IN (SELECT blocked_id FROM circle_blocks WHERE user_id = %s))
            ORDER BY p.id DESC LIMIT 1
        ) last ON true
        LEFT JOIN users lu ON lu.id = last.author_id
        WHERE {where}
        ORDER BY ci.id
        """,
        (uid, uid, *params),
    ).fetchall()
    members = _members(db, [r["id"] for r in rows])
    out = []
    for r in rows:
        people = members.get(r["id"], [])
        out.append(
            {
                "id": r["id"],
                "name": r["name"],
                "about": r["about"],
                "goal": r["goal"],
                "size": r["size"],
                "visibility": r["visibility"],
                "color": r["color"],
                "members": people,
                "open_seats": max(0, r["size"] - len(people) - r["invited"]),
                "my_role": r["my_role"],
                "open_doubts": r["open_doubts"],
                "links": r["links"],
                "last_post": None
                if r["last_at"] is None
                else {"author": r["last_author"], "body": r["last_body"][:140], "doubt": r["last_doubt"], "created_at": _ms(r["last_at"])},
                "created_at": _ms(r["created_at"]),
            }
        )
    return out


def _summary(db: Db, uid: int, circle_id: int) -> dict[str, Any]:
    found = _summaries(db, uid, "ci.id = %s", (circle_id,))
    if not found:
        raise _not_found()
    return found[0]


def _open_seats(db: Db, circle_id: int) -> int:
    r = db.execute(
        """
        SELECT ci.size - (SELECT count(*) FROM circle_members m WHERE m.circle_id = ci.id)
                       - (SELECT count(*) FROM circle_invites i WHERE i.circle_id = ci.id AND i.expires_at > now()) AS seats
        FROM circles ci WHERE ci.id = %s
        """,
        (circle_id,),
    ).fetchone()
    return int(r["seats"]) if r else 0


def _blocked(db: Db, uid: int) -> list[int]:
    return [r["blocked_id"] for r in db.execute("SELECT blocked_id FROM circle_blocks WHERE user_id = %s", (uid,)).fetchall()]


def _skill_people(db: Db, people: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """Each person's visible offer and need keys, and the labels of every key seen."""
    labels: dict[str, str] = {}
    out = []
    for p in people:
        items = c.skills(db, p["id"])
        for side in c.SIDES:
            for i in items[side]:
                labels[i["key"]] = i["label"]
        keys = c.visible_keys(items)
        out.append({**p, "offer": keys["offer"], "need": keys["need"], "items": items})
    return out, labels


# ── Your circles and Discover ────────────────────────────────────────────────


@router.get("")
def home(user: CurrentStudent, db: Db) -> dict[str, Any]:
    uid = user["id"]
    mine = _summaries(db, uid, "me.user_id IS NOT NULL", ())
    invites = db.execute(
        """
        SELECT i.circle_id, i.expires_at, u.name AS invited_by FROM circle_invites i LEFT JOIN users u ON u.id = i.invited_by
        WHERE i.user_id = %s AND i.expires_at > now()
        """,
        (uid,),
    ).fetchall()
    requests = db.execute(
        "SELECT circle_id, state, created_at FROM circle_join_requests WHERE user_id = %s AND state = 'pending'", (uid,)
    ).fetchall()
    by_id = {s["id"]: s for s in _summaries(db, uid, "ci.id = ANY(%s)", ([r["circle_id"] for r in [*invites, *requests]],))}
    return {
        "circles": mine,
        "invites": [{"circle": by_id[i["circle_id"]], "invited_by": i["invited_by"], "expires_at": _ms(i["expires_at"])} for i in invites if i["circle_id"] in by_id],
        "requests": [{"circle": by_id[r["circle_id"]], "created_at": _ms(r["created_at"])} for r in requests if r["circle_id"] in by_id],
    }


@router.get("/discover")
def discover(user: CurrentStudent, db: Db, goal: Goal | None = None) -> list[dict[str, Any]]:
    """Open circles you're not in, with free seats and no blocked member, best match first."""
    uid = user["id"]
    where = "ci.visibility = 'open' AND me.user_id IS NULL" + (" AND ci.goal = %s" if goal else "")
    found = [s for s in _summaries(db, uid, where, (goal,) if goal else ()) if s["open_seats"] > 0]
    blocked = set(_blocked(db, uid))
    found = [s for s in found if not blocked & {p["id"] for p in s["members"]}]
    mine = db.execute("SELECT current_semester FROM students WHERE user_id = %s", (uid,)).fetchone()
    my_items = c.skills(db, uid)
    me = {**c.visible_keys(my_items), "semester": mine["current_semester"] if mine else None}
    requested = {
        r["circle_id"]: r["state"] for r in db.execute("SELECT circle_id, state FROM circle_join_requests WHERE user_id = %s", (uid,)).fetchall()
    }
    out = []
    for s in found:
        people, labels = _skill_people(db, s["members"])
        labels.update({i["key"]: i["label"] for side in c.SIDES for i in my_items[side]})
        fit = c.match(me, people, labels)
        out.append({**s, "match": fit, "request": requested.get(s["id"])})
    out.sort(key=lambda s: (-s["match"]["score"], -s["open_seats"], s["id"]))
    return out


class CircleIn(BaseModel):
    name: Annotated[Text, Field(min_length=1, max_length=60)]
    about: Annotated[Text, Field(max_length=280)] = ""
    goal: Goal
    size: Annotated[int, Field(ge=3, le=8)]
    visibility: Visibility


@router.post("", status_code=status.HTTP_201_CREATED)
def create(body: CircleIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    uid = user["id"]
    count = db.execute("SELECT count(*) AS n FROM circle_members WHERE user_id = %s", (uid,)).fetchone()["n"]
    if count >= MAX_CIRCLES:
        raise _bad(f"You can be in at most {MAX_CIRCLES} circles. Leave one to start another.")
    with db.transaction():
        row = db.execute(
            "INSERT INTO circles (name, about, goal, size, visibility, color) VALUES (%s, %s, %s, %s, %s, floor(random() * 6)) RETURNING id",
            (body.name, body.about, body.goal, body.size, body.visibility),
        ).fetchone()
        db.execute("INSERT INTO circle_members (circle_id, user_id, role) VALUES (%s, %s, 'owner')", (row["id"], uid))
    return _summary(db, uid, row["id"])


# ── Your skill lists (before /{circle_id}, so "me" is not read as a circle) ──


@router.get("/me/skills")
def my_skills(user: CurrentStudent, db: Db) -> dict[str, Any]:
    return {"skills": c.skills(db, user["id"]), "catalogue": c.catalogue(db)}


class SkillChange(BaseModel):
    key: str
    side: Literal["offer", "need"]
    action: Literal["add", "hide", "reset"]


@router.put("/me/skills")
def change_skill(body: SkillChange, user: CurrentStudent, db: Db) -> dict[str, Any]:
    """Add an item, hide one, or reset it to what mastery and grades say."""
    uid = user["id"]
    if not c.label(db, body.key):
        raise _bad("Choose an item from the list.")
    if body.action == "reset":
        db.execute("DELETE FROM circle_skill_overrides WHERE user_id = %s AND item = %s AND side = %s", (uid, body.key, body.side))
    else:
        db.execute(
            """INSERT INTO circle_skill_overrides (user_id, item, side, action) VALUES (%s, %s, %s, %s)
               ON CONFLICT (user_id, item, side) DO UPDATE SET action = EXCLUDED.action""",
            (uid, body.key, body.side, body.action),
        )
    for r in db.execute("SELECT circle_id FROM circle_members WHERE user_id = %s", (uid,)).fetchall():
        c.publish(r["circle_id"], {"type": "members"})
    return {"skills": c.skills(db, uid)}



# ── One circle ───────────────────────────────────────────────────────────────


@router.get("/{circle_id}")
def detail(circle_id: int, user: CurrentStudent, db: Db) -> dict[str, Any]:
    """The circle, each member's skills, Skill Exchange pairs, and for the owner the waiting requests and invites."""
    uid = user["id"]
    role = _member(db, circle_id, uid)
    s = _summary(db, uid, circle_id)
    people, labels = _skill_people(db, s["members"])
    members = [{k: v for k, v in p.items() if k not in ("offer", "need", "items")} | {"skills": p["items"]} for p in people]
    for p in members:  # someone else's hidden items stay private
        if p["id"] != uid:
            p["skills"] = {side: [i for i in items if not i.get("hidden")] for side, items in p["skills"].items()}
    out: dict[str, Any] = {**s, "members": members, "pairs": c.pairs(uid, people, labels), "blocked": _blocked(db, uid), "me": uid}
    if role == "owner":
        out["requests"] = [
            {**dict(r), "created_at": _ms(r["created_at"])}
            for r in db.execute(
                f"""
                SELECT users.id, users.name, {AVATAR_SQL}, s.current_semester AS semester, r.note, r.created_at
                FROM circle_join_requests r JOIN users ON users.id = r.user_id LEFT JOIN students s ON s.user_id = users.id
                WHERE r.circle_id = %s AND r.state = 'pending' ORDER BY r.created_at
                """,
                (circle_id,),
            ).fetchall()
        ]
        out["invites"] = [
            {**dict(r), "expires_at": _ms(r["expires_at"])}
            for r in db.execute(
                f"""
                SELECT users.id, users.name, {AVATAR_SQL}, i.expires_at FROM circle_invites i JOIN users ON users.id = i.user_id
                WHERE i.circle_id = %s AND i.expires_at > now() ORDER BY i.created_at
                """,
                (circle_id,),
            ).fetchall()
        ]
    return out


class CircleEdit(BaseModel):
    name: Annotated[Text, Field(min_length=1, max_length=60)] | None = None
    about: Annotated[Text, Field(max_length=280)] | None = None
    goal: Goal | None = None
    size: Annotated[int, Field(ge=3, le=8)] | None = None
    visibility: Visibility | None = None


@router.patch("/{circle_id}")
def edit(circle_id: int, body: CircleEdit, user: CurrentStudent, db: Db) -> dict[str, Any]:
    _owner(db, circle_id, user["id"])
    change = body.model_dump(exclude_none=True)
    if "size" in change:
        used = db.execute(
            """SELECT (SELECT count(*) FROM circle_members WHERE circle_id = %s)
                    + (SELECT count(*) FROM circle_invites WHERE circle_id = %s AND expires_at > now()) AS n""",
            (circle_id, circle_id),
        ).fetchone()["n"]
        if change["size"] < used:
            raise _bad(f"{used} seats are taken or held by invites, so the size can't go below {used}.")
    if change:
        sets = ", ".join(f"{k} = %s" for k in change)
        db.execute(f"UPDATE circles SET {sets} WHERE id = %s", (*change.values(), circle_id))
    c.publish(circle_id, {"type": "circle"})
    return _summary(db, user["id"], circle_id)


def _drop_member(db: Db, circle_id: int, uid: int) -> None:
    """Remove a member. An owner who leaves hands the circle to the longest-standing member; the last one out
    deletes the circle."""
    with db.transaction():
        gone = db.execute("DELETE FROM circle_members WHERE circle_id = %s AND user_id = %s RETURNING role", (circle_id, uid)).fetchone()
        if gone is None:
            raise _not_found()
        nxt = db.execute("SELECT user_id FROM circle_members WHERE circle_id = %s ORDER BY joined_at, user_id LIMIT 1", (circle_id,)).fetchone()
        if nxt is None:
            db.execute("DELETE FROM circles WHERE id = %s", (circle_id,))
            return
        if gone["role"] == "owner":
            db.execute("UPDATE circle_members SET role = 'owner' WHERE circle_id = %s AND user_id = %s", (circle_id, nxt["user_id"]))


@router.post("/{circle_id}/leave", status_code=status.HTTP_204_NO_CONTENT)
def leave(circle_id: int, user: CurrentStudent, db: Db) -> None:
    _drop_member(db, circle_id, user["id"])
    c.publish(circle_id, {"type": "members"})


@router.delete("/{circle_id}/members/{member_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_member(circle_id: int, member_id: int, user: CurrentStudent, db: Db) -> None:
    _owner(db, circle_id, user["id"])
    if member_id == user["id"]:
        raise _bad("To leave your own circle, use Leave circle.")
    _drop_member(db, circle_id, member_id)
    c.publish(circle_id, {"type": "members"})


@router.delete("/{circle_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_circle(circle_id: int, user: CurrentStudent, db: Db) -> None:
    _owner(db, circle_id, user["id"])
    c.publish(circle_id, {"type": "members"})
    db.execute("DELETE FROM circles WHERE id = %s", (circle_id,))


# ── Joining: requests and invites ────────────────────────────────────────────


def _join(db: Db, circle_id: int, uid: int) -> None:
    """Add a member, if a seat is free (their own invite's seat counts as free) and they have room for another circle."""
    count = db.execute("SELECT count(*) AS n FROM circle_members WHERE user_id = %s", (uid,)).fetchone()["n"]
    if count >= MAX_CIRCLES:
        raise _bad(f"A student can be in at most {MAX_CIRCLES} circles.")
    with db.transaction():
        db.execute("SELECT id FROM circles WHERE id = %s FOR UPDATE", (circle_id,))
        own = db.execute("DELETE FROM circle_invites WHERE circle_id = %s AND user_id = %s AND expires_at > now() RETURNING 1", (circle_id, uid)).fetchone()
        if not own and _open_seats(db, circle_id) <= 0:
            raise _bad("This circle is full.")
        db.execute("INSERT INTO circle_members (circle_id, user_id) VALUES (%s, %s) ON CONFLICT DO NOTHING", (circle_id, uid))
        db.execute("DELETE FROM circle_join_requests WHERE circle_id = %s AND user_id = %s", (circle_id, uid))


class RequestIn(BaseModel):
    note: Annotated[Text, Field(max_length=200)] = ""


@router.post("/{circle_id}/requests", status_code=status.HTTP_204_NO_CONTENT)
def ask_to_join(circle_id: int, body: RequestIn, user: CurrentStudent, db: Db) -> None:
    uid = user["id"]
    ci = db.execute("SELECT visibility FROM circles WHERE id = %s", (circle_id,)).fetchone()
    if not ci or ci["visibility"] != "open" or _role(db, circle_id, uid):
        raise _not_found()
    if _open_seats(db, circle_id) <= 0:
        raise _bad("This circle is full.")
    if db.execute(
        "SELECT 1 FROM circle_blocks b JOIN circle_members m ON m.user_id IN (b.user_id, b.blocked_id) WHERE m.circle_id = %s AND %s IN (b.user_id, b.blocked_id)",
        (circle_id, uid),
    ).fetchone():
        raise _not_found()
    prior = db.execute("SELECT state FROM circle_join_requests WHERE circle_id = %s AND user_id = %s", (circle_id, uid)).fetchone()
    if prior and prior["state"] == "declined":
        raise _bad("The owner declined your earlier request to this circle.")
    db.execute(
        "INSERT INTO circle_join_requests (circle_id, user_id, note) VALUES (%s, %s, %s) ON CONFLICT (circle_id, user_id) DO UPDATE SET note = EXCLUDED.note",
        (circle_id, uid, body.note),
    )
    c.publish(circle_id, {"type": "requests"})


@router.delete("/{circle_id}/requests", status_code=status.HTTP_204_NO_CONTENT)
def withdraw_request(circle_id: int, user: CurrentStudent, db: Db) -> None:
    db.execute("DELETE FROM circle_join_requests WHERE circle_id = %s AND user_id = %s AND state = 'pending'", (circle_id, user["id"]))
    c.publish(circle_id, {"type": "requests"})


class Answer(BaseModel):
    accept: bool


@router.post("/{circle_id}/requests/{student_id}", status_code=status.HTTP_204_NO_CONTENT)
def answer_request(circle_id: int, student_id: int, body: Answer, user: CurrentStudent, db: Db) -> None:
    _owner(db, circle_id, user["id"])
    found = db.execute("SELECT 1 FROM circle_join_requests WHERE circle_id = %s AND user_id = %s AND state = 'pending'", (circle_id, student_id)).fetchone()
    if not found:
        raise _bad("This request was withdrawn or already answered.")
    if body.accept:
        _join(db, circle_id, student_id)
        c.publish(circle_id, {"type": "members"})
    else:
        db.execute("UPDATE circle_join_requests SET state = 'declined' WHERE circle_id = %s AND user_id = %s", (circle_id, student_id))
        c.publish(circle_id, {"type": "requests"})


@router.get("/{circle_id}/people")
def people(circle_id: int, user: CurrentStudent, db: Db, q: Annotated[str, Query(max_length=60)] = "") -> list[dict[str, Any]]:
    """Students the owner can invite: not in the circle, not invited already, not blocked either way."""
    _owner(db, circle_id, user["id"])
    rows = db.execute(
        f"""
        SELECT users.id, users.name, {AVATAR_SQL}, s.current_semester AS semester
        FROM users JOIN students s ON s.user_id = users.id
        WHERE users.role = 'student' AND users.name ILIKE %s
          AND users.id NOT IN (SELECT user_id FROM circle_members WHERE circle_id = %s)
          AND users.id NOT IN (SELECT user_id FROM circle_invites WHERE circle_id = %s AND expires_at > now())
          AND users.id NOT IN (SELECT blocked_id FROM circle_blocks WHERE user_id = %s)
          AND users.id NOT IN (SELECT user_id FROM circle_blocks WHERE blocked_id = %s)
        ORDER BY users.name LIMIT 12
        """,
        (f"%{q.strip()}%", circle_id, circle_id, user["id"], user["id"]),
    ).fetchall()
    return [dict(r) for r in rows]


class InviteIn(BaseModel):
    user_id: int


@router.post("/{circle_id}/invites", status_code=status.HTTP_204_NO_CONTENT)
def invite(circle_id: int, body: InviteIn, user: CurrentStudent, db: Db) -> None:
    _owner(db, circle_id, user["id"])
    if not db.execute("SELECT 1 FROM users WHERE id = %s AND role = 'student'", (body.user_id,)).fetchone():
        raise _bad("Choose a student to invite.")
    if _role(db, circle_id, body.user_id):
        raise _bad("They're already in this circle.")
    with db.transaction():
        db.execute("SELECT id FROM circles WHERE id = %s FOR UPDATE", (circle_id,))
        db.execute("DELETE FROM circle_invites WHERE circle_id = %s AND user_id = %s AND expires_at <= now()", (circle_id, body.user_id))
        if _open_seats(db, circle_id) <= 0:
            raise _bad("Every seat is taken or held by an invite.")
        db.execute(
            "INSERT INTO circle_invites (circle_id, user_id, invited_by) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
            (circle_id, body.user_id, user["id"]),
        )
    c.publish(circle_id, {"type": "requests"})


@router.delete("/{circle_id}/invites/{student_id}", status_code=status.HTTP_204_NO_CONTENT)
def cancel_invite(circle_id: int, student_id: int, user: CurrentStudent, db: Db) -> None:
    _owner(db, circle_id, user["id"])
    db.execute("DELETE FROM circle_invites WHERE circle_id = %s AND user_id = %s", (circle_id, student_id))
    c.publish(circle_id, {"type": "requests"})


@router.post("/{circle_id}/invite", status_code=status.HTTP_204_NO_CONTENT)
def answer_invite(circle_id: int, body: Answer, user: CurrentStudent, db: Db) -> None:
    """The invited student accepts or declines."""
    uid = user["id"]
    if not db.execute("SELECT 1 FROM circle_invites WHERE circle_id = %s AND user_id = %s AND expires_at > now()", (circle_id, uid)).fetchone():
        raise _bad("This invitation has expired or was withdrawn.")
    if body.accept:
        _join(db, circle_id, uid)
        c.publish(circle_id, {"type": "members"})
    else:
        db.execute("DELETE FROM circle_invites WHERE circle_id = %s AND user_id = %s", (circle_id, uid))
        c.publish(circle_id, {"type": "requests"})


# ── Feed ─────────────────────────────────────────────────────────────────────

POST_SQL = f"""
    SELECT p.id, p.circle_id, p.parent_id, p.body, p.doubt, p.topic, p.solved_at, p.created_at, p.edited_at,
        sb.name AS solved_by_name, users.id AS author_id, users.name AS author_name, {AVATAR_SQL},
        (SELECT count(*) FROM circle_posts r WHERE r.parent_id = p.id) AS replies,
        (SELECT max(r.created_at) FROM circle_posts r WHERE r.parent_id = p.id) AS last_reply_at
    FROM circle_posts p LEFT JOIN users ON users.id = p.author_id LEFT JOIN users sb ON sb.id = p.solved_by
"""


def _post(db: Db, r: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": r["id"],
        "parent_id": r["parent_id"],
        "author": None if r["author_id"] is None else {"id": r["author_id"], "name": r["author_name"], "avatar": r["avatar"]},
        "body": r["body"],
        "doubt": r["doubt"],
        "topic": c.label(db, r["topic"]) if r["topic"] else None,
        "solved_at": _ms(r["solved_at"]),
        "solved_by": r["solved_by_name"],
        "replies": r["replies"],
        "last_reply_at": _ms(r["last_reply_at"]),
        "created_at": _ms(r["created_at"]),
        "edited_at": _ms(r["edited_at"]),
    }


def _one_post(db: Db, post_id: int) -> dict[str, Any]:
    return _post(db, db.execute(POST_SQL + " WHERE p.id = %s", (post_id,)).fetchone())


def _post_in(db: Db, circle_id: int, post_id: int) -> dict[str, Any]:
    r = db.execute("SELECT * FROM circle_posts WHERE id = %s AND circle_id = %s", (post_id, circle_id)).fetchone()
    if not r:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This message was deleted.")
    return r


@router.get("/{circle_id}/posts")
def feed(
    circle_id: int,
    user: CurrentStudent,
    db: Db,
    before: int | None = None,
    show: Literal["all", "open", "solved"] = "all",
) -> dict[str, Any]:
    """The newest page of the feed (or the page before a post), oldest first. Blocked people's posts are left out."""
    uid = user["id"]
    _member(db, circle_id, uid)
    where = ["p.circle_id = %s", "p.parent_id IS NULL", "(p.author_id IS NULL OR p.author_id NOT IN (SELECT blocked_id FROM circle_blocks WHERE user_id = %s))"]
    params: list[Any] = [circle_id, uid]
    if before:
        where.append("p.id < %s")
        params.append(before)
    if show == "open":
        where.append("p.doubt AND p.solved_at IS NULL")
    elif show == "solved":
        where.append("p.doubt AND p.solved_at IS NOT NULL")
    rows = db.execute(POST_SQL + f" WHERE {' AND '.join(where)} ORDER BY p.id DESC LIMIT %s", (*params, PAGE + 1)).fetchall()
    return {"posts": [_post(db, r) for r in reversed(rows[:PAGE])], "more": len(rows) > PAGE}


@router.get("/{circle_id}/posts/{post_id}")
def thread(circle_id: int, post_id: int, user: CurrentStudent, db: Db) -> dict[str, Any]:
    uid = user["id"]
    _member(db, circle_id, uid)
    head = _post_in(db, circle_id, post_id)
    if head["parent_id"]:
        raise _bad("Open the doubt this reply belongs to.")
    rows = db.execute(
        POST_SQL + " WHERE p.parent_id = %s AND (p.author_id IS NULL OR p.author_id NOT IN (SELECT blocked_id FROM circle_blocks WHERE user_id = %s)) ORDER BY p.id",
        (post_id, uid),
    ).fetchall()
    return {"post": _one_post(db, post_id), "replies": [_post(db, r) for r in rows]}


def _topic(db: Db, key: str | None) -> str | None:
    if not key:
        return None
    if not c.label(db, key):
        raise _bad("Choose a topic from the list.")
    return key


class PostIn(BaseModel):
    body: Annotated[Text, Field(min_length=1, max_length=4000)]
    doubt: bool = False
    topic: str | None = None


@router.post("/{circle_id}/posts", status_code=status.HTTP_201_CREATED)
def send(circle_id: int, body: PostIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    _member(db, circle_id, user["id"])
    row = db.execute(
        "INSERT INTO circle_posts (circle_id, author_id, body, doubt, topic) VALUES (%s, %s, %s, %s, %s) RETURNING id",
        (circle_id, user["id"], body.body, body.doubt, _topic(db, body.topic) if body.doubt else None),
    ).fetchone()
    post = _one_post(db, row["id"])
    c.publish(circle_id, {"type": "post", "post": post})
    return post


class ReplyIn(BaseModel):
    body: Annotated[Text, Field(min_length=1, max_length=4000)]


@router.post("/{circle_id}/posts/{post_id}/replies", status_code=status.HTTP_201_CREATED)
def reply(circle_id: int, post_id: int, body: ReplyIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    _member(db, circle_id, user["id"])
    head = _post_in(db, circle_id, post_id)
    if head["parent_id"]:
        raise _bad("Replies go one level deep: reply to the doubt itself.")
    row = db.execute(
        "INSERT INTO circle_posts (circle_id, author_id, parent_id, body) VALUES (%s, %s, %s, %s) RETURNING id",
        (circle_id, user["id"], post_id, body.body),
    ).fetchone()
    out = _one_post(db, row["id"])
    c.publish(circle_id, {"type": "reply", "reply": out, "post": _one_post(db, post_id)})
    return out


class PostEdit(BaseModel):
    doubt: bool | None = None
    solved: bool | None = None
    topic: str | None = None


@router.patch("/{circle_id}/posts/{post_id}")
def change_post(circle_id: int, post_id: int, body: PostEdit, user: CurrentStudent, db: Db) -> dict[str, Any]:
    """Mark a message as a doubt (its author), or a doubt as solved or open again (its author or the owner)."""
    uid = user["id"]
    role = _member(db, circle_id, uid)
    p = _post_in(db, circle_id, post_id)
    if p["parent_id"]:
        raise _bad("A reply can't be a doubt.")
    mine = p["author_id"] == uid
    if body.doubt is not None or "topic" in body.model_fields_set:
        if not mine:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the person who wrote it can change this.")
        doubt = p["doubt"] if body.doubt is None else body.doubt
        topic = _topic(db, body.topic) if "topic" in body.model_fields_set else p["topic"]
        db.execute(
            "UPDATE circle_posts SET doubt = %s, topic = %s, solved_at = CASE WHEN %s THEN solved_at END, solved_by = CASE WHEN %s THEN solved_by END WHERE id = %s",
            (doubt, topic if doubt else None, doubt, doubt, post_id),
        )
    if body.solved is not None:
        if not (mine or role == "owner"):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the person who asked, or the owner, can mark it solved.")
        if not db.execute("SELECT doubt FROM circle_posts WHERE id = %s", (post_id,)).fetchone()["doubt"]:
            raise _bad("Only a doubt can be solved.")
        db.execute(
            "UPDATE circle_posts SET solved_at = CASE WHEN %s THEN now() END, solved_by = CASE WHEN %s THEN %s::bigint END WHERE id = %s",
            (body.solved, body.solved, uid, post_id),
        )
    post = _one_post(db, post_id)
    c.publish(circle_id, {"type": "post_update", "post": post})
    return post


@router.delete("/{circle_id}/posts/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_post(circle_id: int, post_id: int, user: CurrentStudent, db: Db) -> None:
    uid = user["id"]
    role = _member(db, circle_id, uid)
    p = _post_in(db, circle_id, post_id)
    if p["author_id"] != uid and role != "owner":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the person who wrote it, or the owner, can delete it.")
    db.execute("DELETE FROM circle_posts WHERE id = %s", (post_id,))
    event: dict[str, Any] = {"type": "post_deleted", "id": post_id, "parent_id": p["parent_id"]}
    if p["parent_id"]:
        event["post"] = _one_post(db, p["parent_id"])
    c.publish(circle_id, event)


# ── Library ──────────────────────────────────────────────────────────────────


def _link(db: Db, r: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": r["id"],
        "title": r["title"],
        "url": r["url"],
        "kind": r["kind"],
        "note": r["note"],
        "topic": c.label(db, r["topic"]) if r["topic"] else None,
        "author": None if r["author_id"] is None else {"id": r["author_id"], "name": r["author_name"], "avatar": r["avatar"]},
        "created_at": _ms(r["created_at"]),
    }


LINK_SQL = f"SELECT l.*, users.name AS author_name, {AVATAR_SQL} FROM circle_links l LEFT JOIN users ON users.id = l.author_id"


@router.get("/{circle_id}/links")
def links(circle_id: int, user: CurrentStudent, db: Db) -> list[dict[str, Any]]:
    _member(db, circle_id, user["id"])
    rows = db.execute(
        LINK_SQL + " WHERE l.circle_id = %s AND (l.author_id IS NULL OR l.author_id NOT IN (SELECT blocked_id FROM circle_blocks WHERE user_id = %s)) ORDER BY l.id DESC",
        (circle_id, user["id"]),
    ).fetchall()
    return [_link(db, r) for r in rows]


class LinkIn(BaseModel):
    title: Annotated[Text, Field(min_length=1, max_length=120)]
    url: Annotated[Text, Field(min_length=8, max_length=2000)]
    kind: LinkKind
    note: Annotated[Text, Field(max_length=280)] = ""
    topic: str | None = None

    @field_validator("url")
    @classmethod
    def web_link(cls, v: str) -> str:
        if not v.lower().startswith(("http://", "https://")) or " " in v:
            raise ValueError("Paste a full web link starting with https://")
        return v


@router.post("/{circle_id}/links", status_code=status.HTTP_201_CREATED)
def add_link(circle_id: int, body: LinkIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    _member(db, circle_id, user["id"])
    row = db.execute(
        "INSERT INTO circle_links (circle_id, author_id, title, url, kind, note, topic) VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (circle_id, user["id"], body.title, body.url, body.kind, body.note, _topic(db, body.topic)),
    ).fetchone()
    out = _link(db, db.execute(LINK_SQL + " WHERE l.id = %s", (row["id"],)).fetchone())
    c.publish(circle_id, {"type": "links"})
    return out


@router.delete("/{circle_id}/links/{link_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_link(circle_id: int, link_id: int, user: CurrentStudent, db: Db) -> None:
    role = _member(db, circle_id, user["id"])
    r = db.execute("SELECT author_id FROM circle_links WHERE id = %s AND circle_id = %s", (link_id, circle_id)).fetchone()
    if not r:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This link was already removed.")
    if r["author_id"] != user["id"] and role != "owner":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the person who added it, or the owner, can remove it.")
    db.execute("DELETE FROM circle_links WHERE id = %s", (link_id,))
    c.publish(circle_id, {"type": "links"})


# ── Skills, blocks and reports ───────────────────────────────────────────────


@router.post("/{circle_id}/members/{member_id}/block")
def block(circle_id: int, member_id: int, user: CurrentStudent, db: Db) -> dict[str, bool]:
    """Hide (or show again) a member's posts and links for you. They aren't told."""
    uid = user["id"]
    _member(db, circle_id, uid)
    if member_id == uid or not _role(db, circle_id, member_id) and not db.execute(
        "SELECT 1 FROM circle_blocks WHERE user_id = %s AND blocked_id = %s", (uid, member_id)
    ).fetchone():
        raise _bad("Choose a member of this circle.")
    gone = db.execute("DELETE FROM circle_blocks WHERE user_id = %s AND blocked_id = %s RETURNING 1", (uid, member_id)).fetchone()
    if not gone:
        db.execute("INSERT INTO circle_blocks (user_id, blocked_id) VALUES (%s, %s)", (uid, member_id))
    return {"blocked": not gone}


class ReportIn(BaseModel):
    member_id: int | None = None
    post_id: int | None = None
    note: Annotated[Text, Field(min_length=1, max_length=500)]


@router.post("/{circle_id}/reports", status_code=status.HTTP_204_NO_CONTENT)
def report(circle_id: int, body: ReportIn, user: CurrentStudent, db: Db) -> None:
    _member(db, circle_id, user["id"])
    subject = body.member_id
    if body.post_id:
        subject = _post_in(db, circle_id, body.post_id)["author_id"]
    db.execute(
        "INSERT INTO circle_reports (circle_id, reporter_id, subject_id, post_id, note) VALUES (%s, %s, %s, %s, %s)",
        (circle_id, user["id"], subject, body.post_id, body.note),
    )


# ── Live updates ─────────────────────────────────────────────────────────────


def _ws_user(ws: WebSocket) -> int | None:
    token = ws.cookies.get(COOKIE_NAME)
    if not token:
        return None
    uid = redis_client.hget(f"session:{session_id(token)}", "user_id")
    return int(uid) if uid else None


def _is_member(circle_id: int, uid: int) -> bool:
    with connect() as db:
        return db.execute("SELECT 1 FROM circle_members WHERE circle_id = %s AND user_id = %s", (circle_id, uid)).fetchone() is not None


@router.websocket("/{circle_id}/live")
async def live(ws: WebSocket, circle_id: int) -> None:
    """Pushes the circle's changes as JSON: post, reply, post_update, post_deleted, and members / requests /
    links / circle (refetch that part). Closes with 4403 when the student is not, or no longer, a member."""
    origin = ws.headers.get("origin")
    if origin and origin not in get_settings().cors_origins:
        await ws.close(code=4403)  # another site's page: refused at the handshake
        return
    uid = await run_in_threadpool(_ws_user, ws)
    await ws.accept()
    if uid is None or not await run_in_threadpool(_is_member, circle_id, uid):
        await ws.close(code=4403)  # after accepting, so the page sees 4403 and stops reconnecting
        return
    client = aioredis.from_url(get_settings().redis_url, decode_responses=True)
    pubsub = client.pubsub()
    await pubsub.subscribe(c.channel(circle_id))

    async def relay() -> None:
        async for msg in pubsub.listen():
            if msg["type"] != "message":
                continue
            event = json.loads(msg["data"])
            if event.get("type") == "members" and not await run_in_threadpool(_is_member, circle_id, uid):
                await ws.send_json({"type": "removed"})
                await ws.close(code=4403)
                return
            await ws.send_json(event)

    async def drain() -> None:
        while True:  # the page sends "ping" now and then; anything else is ignored
            await ws.receive_text()

    tasks = [asyncio.create_task(relay()), asyncio.create_task(drain())]
    try:
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    except WebSocketDisconnect:
        pass
    finally:
        for t in tasks:
            t.cancel()
        for t in tasks:
            with contextlib.suppress(BaseException):
                await t
        with contextlib.suppress(Exception):
            await pubsub.unsubscribe()
            await pubsub.aclose()
            await client.aclose()
