"""Study Circles (docs/community/study-circles.md): what a student can help with and needs help with, how Discover ranks
open circles, and the live events a circle's open pages receive.

A skill item is a key, "topic:<topic_id>" or "course:<course_id>":
- can help (offer): topics mastered (or mastered and due a re-check), and courses graded A*, A or A-;
  (courses: only core and option courses, not activities, slots or projects)
- needs help (need): topics being learned or stuck, and courses failed and not passed since.
The student's own changes (circle_skill_overrides) add items or hide them. The computed part is cached for a few
minutes, because mastery reads every answer the student gave.
"""

from __future__ import annotations

import json
from typing import Any

from api import mastery as m
from api.db import redis_client
from api.engine import Conn, kb

OFFER_GRADES = ("A*", "A", "A-")
CACHE_SECONDS = 600
SIDES = ("offer", "need")


def channel(circle_id: int) -> str:
    return f"circle:{circle_id}"


def publish(circle_id: int, event: dict[str, Any]) -> None:
    """Tell every open page of the circle about a change (routes/circles.py relays it over the websocket)."""
    redis_client.publish(channel(circle_id), json.dumps(event, default=str))


# ── Skill items ──────────────────────────────────────────────────────────────


def _course_names(db: Conn, ids: set[str]) -> dict[str, str]:
    if not ids:
        return {}
    rows = db.execute("SELECT id, name FROM courses WHERE id = ANY(%s)", (list(ids),)).fetchall()
    return {r["id"]: r["name"] for r in rows}


def label(db: Conn, key: str) -> dict[str, str] | None:
    """A key's name and group, or None when it names nothing we know."""
    kind, _, ident = key.partition(":")
    if kind == "topic":
        t = kb().topics.get(ident)
        return {"key": key, "label": t.name, "group": kb().skills.get(t.skill_id, t.skill_id)} if t else None
    if kind == "course":
        name = _course_names(db, {ident}).get(ident)
        return {"key": key, "label": name, "group": "Courses"} if name else None
    return None


def _computed(db: Conn, user_id: int) -> dict[str, list[dict[str, str]]]:
    """The items worked out from mastery and grades, before the student's own changes."""
    cached = redis_client.get(f"circles:skills:{user_id}")
    if cached:
        return json.loads(cached)
    out: dict[str, list[dict[str, str]]] = {"offer": [], "need": []}
    try:
        report = m.mastery(db, user_id)
    except LookupError:  # no goal yet: no topics
        report = {"skills": []}
    topics = [(t, skill["name"]) for skill in report["skills"] for t in skill["topics"]]
    topics += [(t, t["skill_name"]) for t in report.get("other_goal_topics") or []]  # the student's other goals too
    for t, group in topics:
        item = {"key": f"topic:{t['topic_id']}", "label": t["name"], "group": group}
        if t["state"] in ("mastered", "refresh"):
            out["offer"].append({**item, "source": "mastery", "detail": t["state_label"]})
        elif t["state"] in ("learning", "stuck"):
            out["need"].append({**item, "source": "mastery", "detail": t["state_label"]})
    # The latest attempt of each course decides: a later pass clears an F
    rows = db.execute(
        """
        SELECT DISTINCT ON (sc.course_id) sc.course_id, c.name, sc.grade
        FROM student_courses sc JOIN courses c ON c.id = sc.course_id
        WHERE sc.student_id = %s AND sc.grade IS NOT NULL AND c.kind IN ('core', 'option')
        ORDER BY sc.course_id, sc.attempt DESC
        """,
        (user_id,),
    ).fetchall()
    for r in rows:
        item = {"key": f"course:{r['course_id']}", "label": r["name"], "group": "Courses", "detail": f"Grade {r['grade']}"}
        if r["grade"] in OFFER_GRADES:
            out["offer"].append({**item, "source": "grade"})
        elif r["grade"] == "F":
            out["need"].append({**item, "source": "grade", "detail": "Not cleared yet"})
    redis_client.set(f"circles:skills:{user_id}", json.dumps(out), ex=CACHE_SECONDS)
    return out


def skills(db: Conn, user_id: int) -> dict[str, list[dict[str, Any]]]:
    """A student's "can help with" and "needs help with" lists: computed items, minus hidden ones, plus added ones.
    Hidden computed items are returned too (hidden: true), so the page can offer to show them again."""
    base = _computed(db, user_id)
    overrides = db.execute("SELECT item, side, action FROM circle_skill_overrides WHERE user_id = %s", (user_id,)).fetchall()
    hidden = {(o["item"], o["side"]) for o in overrides if o["action"] == "hide"}
    added = [(o["item"], o["side"]) for o in overrides if o["action"] == "add"]
    out: dict[str, list[dict[str, Any]]] = {}
    for side in SIDES:
        items = [{**i, "hidden": (i["key"], side) in hidden} for i in base[side]]
        have = {i["key"] for i in items}
        for key, s in added:
            if s == side and key not in have:
                found = label(db, key)
                if found:
                    items.append({**found, "source": "you", "detail": "Added by you", "hidden": False})
                    have.add(key)
        out[side] = items
    return out


def visible_keys(items: dict[str, list[dict[str, Any]]]) -> dict[str, set[str]]:
    return {side: {i["key"] for i in items[side] if not i.get("hidden")} for side in SIDES}


def forget(user_id: int) -> None:
    """Drop the cached computed items, e.g. after the student changes their own list."""
    redis_client.delete(f"circles:skills:{user_id}")


def catalogue(db: Conn) -> list[dict[str, str]]:
    """Every item a student can add or tag a post with: the goal topics, then the courses."""
    topics = [
        {"key": f"topic:{t.topic_id}", "label": t.name, "group": kb().skills.get(t.skill_id, t.skill_id)}
        for t in sorted(kb().topics.values(), key=lambda t: (t.skill_id, t.order))
    ]
    courses = [{"key": f"course:{r['id']}", "label": r["name"], "group": "Courses"} for r in db.execute("SELECT id, name FROM courses WHERE kind IN ('core', 'option') ORDER BY name").fetchall()]
    return topics + courses


# ── Matching ─────────────────────────────────────────────────────────────────


def first_name(name: str) -> str:
    return name.split()[0] if name.strip() else name


def near(key: str) -> set[str]:
    """Skill items close to this one: the topics kb.related lists for a topic key (docs/roadmap/shared-skills.md).
    A course key has none."""
    kind, _, ident = key.partition(":")
    if kind != "topic":
        return set()
    return {f"topic:{t}" for t in kb().related.get(ident, ())}


def _close(wanted: set[str], have: set[str]) -> dict[str, str]:
    """For each wanted item with no exact match in `have`: an item of `have` close to it, if there is one."""
    out = {}
    for key in sorted(wanted - have):
        found = sorted(near(key) & have)
        if found:
            out[key] = found[0]
    return out


def match(me: dict[str, Any], members: list[dict[str, Any]], labels: dict[str, str]) -> dict[str, Any]:
    """How well a circle fits a student, and why, in a few short lines.

    me: {"offer": set, "need": set, "semester": int | None}; each member: {"name", "offer", "need", "semester"}.
    Someone who can help with what you need counts most, then what you can help them with, then being in the same
    semester. A member who knows a topic *close* to what you need (kb.related) counts too, for less. The score only
    orders Discover; the reasons are what the page shows.
    """
    helps_me: dict[str, str] = {}  # item -> the first member who can help with it
    i_help: dict[str, str] = {}
    close_help: dict[str, tuple[str, str]] = {}  # item I need -> (the close item they know, who)
    for p in members:
        for key in sorted(me["need"] & p["offer"]):
            helps_me.setdefault(key, p["name"])
        for key in sorted(me["offer"] & p["need"]):
            i_help.setdefault(key, p["name"])
        for key, theirs in _close(me["need"], p["offer"]).items():
            close_help.setdefault(key, (theirs, p["name"]))
    close_help = {k: v for k, v in close_help.items() if k not in helps_me}
    same_sem = [p for p in members if me.get("semester") and p.get("semester") == me["semester"]]
    reasons = []
    for key, who in list(helps_me.items())[:2]:
        reasons.append({"kind": "helps_you", "text": f"{first_name(who)} can help you with {labels.get(key, key)}"})
    for key, who in list(i_help.items())[:1]:
        reasons.append({"kind": "you_help", "text": f"You can help {first_name(who)} with {labels.get(key, key)}"})
    if not helps_me:
        for key, (theirs, who) in list(close_help.items())[:1]:
            reasons.append({"kind": "close", "text": f"{first_name(who)} knows {labels.get(theirs, theirs)}, close to {labels.get(key, key)}"})
    if same_sem:
        reasons.append({"kind": "semester", "text": f"{len(same_sem)} in your semester" if len(same_sem) > 1 else f"{first_name(same_sem[0]['name'])} is in your semester"})
    score = 3 * len(helps_me) + 2 * len(i_help) + len(close_help) + (1 if same_sem else 0)
    return {"score": score, "reasons": reasons, "helps_you": len(helps_me), "you_help": len(i_help), "close": len(close_help)}


def pairs(me_id: int, members: list[dict[str, Any]], labels: dict[str, str]) -> list[dict[str, Any]]:
    """Skill Exchange inside a circle: for each other member, what they can help you with and you with them."""
    me = next((p for p in members if p["id"] == me_id), None)
    if me is None:
        return []
    out = []
    for p in members:
        if p["id"] == me_id:
            continue
        gets = sorted(me["need"] & p["offer"], key=lambda k: labels.get(k, k))
        gives = sorted(me["offer"] & p["need"], key=lambda k: labels.get(k, k))
        close = _close(me["need"], p["offer"])
        out.append(
            {
                "user_id": p["id"],
                "they_help": [{"key": k, "label": labels.get(k, k)} for k in gets],
                "you_help": [{"key": k, "label": labels.get(k, k)} for k in gives],
                # what you need that they know something close to (kb.related): a weaker match, listed apart
                "they_know_close": [{"key": k, "label": labels.get(k, k), "via": v, "via_label": labels.get(v, v)} for k, v in close.items()],
            }
        )
    out.sort(key=lambda x: -(len(x["they_help"]) * 2 + len(x["you_help"])))
    return out
