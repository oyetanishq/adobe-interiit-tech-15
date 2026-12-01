"""Chat tools outside the roadmap: the student's own calendar, the bell, and the buddy's memory.

Unlike the roadmap's write tools (api/tools.py), which only ever make a preview card, the two action tools here
act at once: add_calendar_item adds an event or task, and remember_this / forget_this change the buddy's memory.
They touch nothing the engine plans with, each is easy to see and undo (Calendar, Profile), and the chat's rules
let the model call them only when the student clearly asked for exactly that.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any

from pydantic import ValidationError

from api import engine
from api.engine import Conn
from api.memory.store import Note, slugify
from api.tools import ToolError, _fn

MAX_DAYS = 14
FACT_MAX = 300
DEFAULT_ROUTINE = {"bedtime": 23 * 60, "wake": 7 * 60}

SCHEMAS = [
    _fn(
        "get_my_calendar",
        "The student's own calendar: the events and tasks they added (with ids, times and whether a task is done), the roadmap "
        "work planned each day, and their sleep hours. Use it for 'am I free…', 'what's on…', and before add_calendar_item to "
        "find a free slot. For exams, recess and holidays use get_calendar.",
        {
            "from": {"type": "string", "description": "YYYY-MM-DD, default today"},
            "days": {"type": "integer", "minimum": 1, "maximum": MAX_DAYS, "description": "how many days, default 7"},
        },
        [],
    ),
    _fn(
        "add_calendar_item",
        "Add an event or a task to the student's calendar. This acts at once (no preview card). Call it only when the student "
        "clearly asked to add, block or schedule something and the date and time are known; otherwise ask first. "
        "A task is something to do and can be ticked done; an event is something that happens. Not for roadmap work.",
        {
            "kind": {"type": "string", "enum": ["event", "task"]},
            "title": {"type": "string", "maxLength": 100},
            "date": {"type": "string", "description": "YYYY-MM-DD"},
            "start": {"type": "string", "description": "HH:MM, 24-hour; leave out for an all-day event"},
            "minutes": {"type": "integer", "minimum": 5, "maximum": 720, "description": "length; required with start"},
            "notes": {"type": "string", "maxLength": 500},
        },
        ["kind", "title", "date"],
    ),
    _fn(
        "get_notifications",
        "What you (the buddy) said first in the bell: recent nudges, questions and suggestions, when, and how the student answered. "
        "Use it when the student refers to 'your message', 'the notification' or 'what you said earlier'.",
        {"limit": {"type": "integer", "minimum": 1, "maximum": 20}},
        [],
    ),
    _fn(
        "remember_this",
        "Save one thing to your long-term memory now. Call it only when the student explicitly asks you to remember something "
        "('remember that…', 'note that…', 'keep in mind…'). One short fact in the third person, e.g. 'Has lab every Wednesday 2-5 pm.'",
        {
            "fact": {"type": "string", "maxLength": FACT_MAX},
            "kind": {"type": "string", "enum": ["preference", "fact", "decision"], "description": "preference: how they like things; decision: something they chose; fact: anything else"},
        },
        ["fact"],
    ),
    _fn(
        "forget_this",
        "Delete one note from your long-term memory. Call it only when the student asks you to forget something. Find the note "
        "first with memory_search or memory_list; if more than one note could be meant, ask which before deleting.",
        {"note_id": {"type": "string"}},
        ["note_id"],
    ),
]
NAMES = {s["function"]["name"] for s in SCHEMAS}


def _clock(m: int | None) -> str | None:
    return None if m is None else f"{m // 60:02d}:{m % 60:02d}"


def _minutes(clock: str) -> int:
    m = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*", clock or "")
    if not m or int(m[1]) > 23 or int(m[2]) > 59:
        raise ToolError("start must be HH:MM, 24-hour (e.g. 18:30)")
    return int(m[1]) * 60 + int(m[2])


def _date(value: str | None, default: date) -> date:
    if not value:
        return default
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ToolError("dates are YYYY-MM-DD") from None


def _routine(db: Conn, uid: int) -> dict[str, int]:
    saved = engine.settings_row(db, uid).get("routine") or {}
    return {**DEFAULT_ROUTINE, **{k: int(v) for k, v in saved.items() if k in DEFAULT_ROUTINE}}


def _when(r: dict[str, Any]) -> str:
    if r["all_day"]:
        return "all day"
    return f"{_clock(r['start_min'])}–{_clock(r['start_min'] + r['minutes'])}"


# ---------------------------------------------------------------- readers


def get_my_calendar(db: Conn, uid: int, store: Any = None, days: int = 7, **args: Any) -> dict[str, Any]:
    today = engine.today_for(db, uid)
    start = _date(args.get("from"), today)
    days = max(1, min(MAX_DAYS, int(days or 7)))
    end = start + timedelta(days=days - 1)
    rows = db.execute(
        "SELECT * FROM calendar_items WHERE user_id = %s AND day BETWEEN %s AND %s ORDER BY day, all_day DESC, start_min",
        (uid, start, end),
    ).fetchall()
    cur = engine.current_plan(db, uid)
    planned = {d["date"]: d["entries"] for d in cur["plan"]["days"]} if cur else {}
    out = []
    for i in range(days):
        d = start + timedelta(days=i)
        mine = [r for r in rows if r["day"] == d]
        work = [e for e in planned.get(d.isoformat(), []) if e["kind"] != "semester"]
        out.append(
            {
                "date": d.isoformat(),
                "weekday": d.strftime("%a"),
                "my_items": [
                    {"id": r["id"], "kind": r["kind"], "title": r["title"], "when": _when(r), **({"done": r["done"]} if r["kind"] == "task" else {}), **({"notes": r["notes"]} if r["notes"] else {})}
                    for r in mine
                ],
                "roadmap_work": {"items": [e["title"] for e in work], "minutes": sum(e.get("minutes") or 0 for e in work)} if work else None,
            }
        )
    r = _routine(db, uid)
    return {
        "today": today.isoformat(),
        "sleep": f"{_clock(r['bedtime'])} to {_clock(r['wake'])}",
        "days": out,
        "note": "Roadmap work is planned by day, not at clock times. College classes are on the Calendar page; exams and holidays come from get_calendar.",
    }


def get_notifications(db: Conn, uid: int, store: Any = None, limit: int = 8) -> dict[str, Any]:
    rows = db.execute(
        "SELECT body, kind, family, status, answer, created_at FROM buddy_notifications WHERE user_id = %s ORDER BY created_at DESC, id DESC LIMIT %s",
        (uid, max(1, min(20, int(limit or 8)))),
    ).fetchall()
    return {
        "notifications": [
            {
                "said": r["body"],
                "about": r["family"],
                "kind": r["kind"],
                "when": r["created_at"].isoformat(timespec="minutes"),
                "student": "dismissed it" if r["status"] == "dismissed" else f"answered: {r['answer']}" if r["answer"] else "has seen it" if r["status"] == "read" else "not opened yet",
            }
            for r in rows
        ]
        or "You haven't sent any notifications yet."
    }


# ---------------------------------------------------------------- actions


def add_calendar_item(db: Conn, uid: int, store: Any = None, **args: Any) -> dict[str, Any]:
    from api.routes.calendar import ItemIn  # the Calendar page's own rules for an item

    today = engine.today_for(db, uid)
    day = _date(args.get("date"), today)
    if day < today:
        raise ToolError(f"{day.isoformat()} is in the past (today is {today.isoformat()})")
    start = _minutes(args["start"]) if args.get("start") else None
    try:
        item = ItemIn(
            kind=args.get("kind", "event"),
            title=str(args.get("title", "")).strip()[:100],
            date=day,
            all_day=start is None,
            start=start,
            minutes=args.get("minutes"),
            notes=str(args.get("notes") or "")[:500],
        )
    except ValidationError as exc:
        raise ToolError("; ".join(e["msg"] for e in exc.errors())) from None
    clashes = []
    if not item.all_day:
        assert item.start is not None and item.minutes is not None
        a, b = item.start, item.start + item.minutes
        for r in db.execute("SELECT * FROM calendar_items WHERE user_id = %s AND day = %s AND NOT all_day", (uid, day)).fetchall():
            if r["start_min"] < b and a < r["start_min"] + r["minutes"]:
                clashes.append(f"{r['title']} ({_when(r)})")
        sleep = _routine(db, uid)
        bed, wake = sleep["bedtime"], sleep["wake"]
        if (bed > wake and (b > bed or a < wake)) or (bed < wake and a < wake and b > bed):
            clashes.append(f"your sleep hours ({_clock(bed)} to {_clock(wake)})")
    r = db.execute(
        "INSERT INTO calendar_items (user_id, kind, title, day, all_day, start_min, minutes, notes) VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING *",
        (uid, item.kind, item.title, item.date, item.all_day, item.start, None if item.all_day else item.minutes, item.notes),
    ).fetchone()
    return {
        "added": {"id": r["id"], "kind": r["kind"], "title": r["title"], "date": r["day"].isoformat(), "when": _when(r)},
        "overlaps": clashes or None,
        "instruction": "It is on the calendar now. Say so in one line, mention any overlaps, and that they can edit or delete it on the Calendar page.",
    }


def remember_this(db: Conn, uid: int, store: Any, fact: str = "", kind: str = "fact") -> dict[str, Any]:
    from api import consent

    if not consent.allowed(db, uid, "memory"):  # F-082: the student turned long-term memory off
        raise ToolError("long-term memory is off in What Kibo knows > Privacy & data, so nothing can be saved; tell the student how to turn it on if they want this kept")
    fact = " ".join(str(fact).split())[:FACT_MAX]
    if not fact:
        raise ToolError("nothing to remember")
    kind = kind if kind in ("preference", "fact", "decision") else "fact"
    for note in store.all_notes():
        if any(f.strip().lower() == fact.lower() for f in note.facts):
            return {"status": "already remembered", "note_id": note.id}
    base = " ".join(slugify(fact).split("-")[:6]) or "note"
    note = Note(id=store.unique_id(base), type=kind, facts=[fact])
    note.aliases = [note.id]
    store.save_note(note, op="create", actor="chat")
    return {"status": "saved", "note_id": note.id, "fact": fact, "instruction": "Confirm in one line. They can ask you to forget it any time."}


def forget_this(db: Conn, uid: int, store: Any, note_id: str = "") -> dict[str, Any]:
    note = store.get_note(note_id)
    if note is None:
        raise ToolError(f"no memory note {note_id!r}; find it with memory_search or memory_list")
    store.delete_note(note.id, actor="chat")
    return {
        "status": "forgotten",
        "note_id": note.id,
        "was": note.facts[:5],
        "instruction": "Confirm in one line what you forgot. Your summary profile catches up when this conversation ends.",
    }


HANDLERS = {
    "get_my_calendar": get_my_calendar,
    "get_notifications": get_notifications,
    "add_calendar_item": add_calendar_item,
    "remember_this": remember_this,
    "forget_this": forget_this,
}
