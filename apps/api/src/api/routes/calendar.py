"""The Calendar (docs/fork-redesign, Phase 5): for each day of a range, the student's classes, the academic
calendar's exams and recess, the roadmap's work for the day, and the student's own events and tasks; plus their
sleep routine.

- Classes come from the timetable (seed timetable.json, placeholder for now) for the courses of the term the
  day falls in, with the electives chosen in the record or for the roadmap. There are none outside teaching days,
  in recess, on no-class days or holidays, or in an exam week.
- Roadmap work is planned by day, not at clock times, so it is listed per day (the page shows it above the hours).
- The routine (sleep) is shown as protected time; it doesn't change the roadmap yet.
- Study Together calls of the student's circles (docs/community/circle-video-calls.md) are read straight from the
  circles' sessions, not copied into calendar_items, so edits, cancels and leaving a circle show at once. Their times
  are in the student's own timezone (the browser reports it; the server's when unknown).
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, Field, model_validator

from api import calls, engine, proactive, semester
from api.db import Db
from api.engine import kb
from api.roadmap.kb import Term
from api.routes.dashboard import _category, _days, _entry_id, _goal_skills, _needs_check, _route
from api.security import CurrentStudent

router = APIRouter(prefix="/api/me/calendar", tags=["calendar"])

DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
DEFAULT_ROUTINE = {"bedtime": 23 * 60, "wake": 7 * 60}
MAX_DAYS = 45


def _minutes(clock: str) -> int:
    h, m = clock.split(":")
    return int(h) * 60 + int(m)


def _within(d: date, span: tuple[date, date]) -> bool:
    return span[0] <= d <= span[1]


def _teaching(term: Term, d: date) -> bool:
    """A day with classes: in the teaching period, not in recess or the mid-semester exams, not a day off."""
    return (
        term.teaching_start <= d <= term.teaching_end
        and not _within(d, term.midsem)
        and not any(_within(d, r) for r in term.recess)
        and d not in term.no_class_days
        and d not in kb().holidays
    )


def holiday_title(h: dict[str, Any] | None) -> str:
    """"Holiday: Holi"; "Holiday: Id-ul-Fitr, date may move" when the date turns on moon sighting or isn't settled;
    "Holiday" for one the calendar gives without a name."""
    if not h:
        return "Holiday"
    return f"Holiday: {h['name']}, date may move" if h["tentative"] else f"Holiday: {h['name']}"


def _academic(d: date) -> list[dict[str, Any]]:
    """The academic calendar's all-day markers for a day."""
    out = []
    for t in kb().terms:
        if d == t.teaching_start:
            out.append({"title": "Classes begin", "kind": "term"})
        if d == t.teaching_end:
            out.append({"title": "Last day of classes", "kind": "term"})
        if _within(d, t.midsem):
            out.append({"title": "Mid-semester exams", "kind": "exam"})
        if _within(d, t.endsem):
            out.append({"title": "End-semester exams", "kind": "exam"})
        if any(_within(d, r) for r in t.recess):
            out.append({"title": "Recess", "kind": "break"})
        if d in t.no_class_days:
            out.append({"title": "No classes", "kind": "break"})
    if d in kb().holidays:
        for h in kb().holiday_names.get(d) or [None]:
            out.append({"title": holiday_title(h), "kind": "break"})
    return out


def _routine(db: Db, uid: int) -> dict[str, int]:
    saved = engine.settings_row(db, uid).get("routine") or {}
    return {**DEFAULT_ROUTINE, **{k: int(v) for k, v in saved.items() if k in DEFAULT_ROUTINE}}


def _item(r: dict[str, Any]) -> dict[str, Any]:
    return {"id": r["id"], "kind": r["kind"], "title": r["title"], "date": r["day"].isoformat(), "all_day": r["all_day"],
            "start": r["start_min"], "minutes": r["minutes"], "done": r["done"], "notes": r["notes"]}


@router.get("")
def calendar(user: CurrentStudent, db: Db, start: date | None = Query(None), end: date | None = Query(None)) -> dict[str, Any]:
    """Days `start` to `end` (at most 45); without them, the week (Monday to Sunday) of the student's today."""
    uid = user["id"]
    today = engine.today_for(db, uid)
    if start is None or end is None:
        start = today - timedelta(days=today.weekday())
        end = start + timedelta(days=6)
    if end < start or (end - start).days >= MAX_DAYS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"Ask for 1 to {MAX_DAYS} days")

    # each term's courses (with the chosen electives) and when each meets, worked out once per term
    profile = engine.engine_profile(db, uid)
    slot_of = {course: slot for slot, course in profile.get("electives", {}).items()}
    timed: dict[str, list[dict[str, Any]]] = {}

    def term_classes(term: Term) -> list[dict[str, Any]]:
        if term.term_id not in timed:
            _, courses = semester.courses_in(db, uid, term)
            rows = []
            for c in courses:
                cid = c["course_id"]
                sessions = kb().timetable.get(cid) or kb().timetable.get(slot_of.get(cid, "")) or []
                for s in sessions:
                    rows.append({"course_id": cid, "title": c["name"], "day": s["day"], "start": _minutes(s["start"]), "end": _minutes(s["end"]) + 5, "kind": s.get("kind", "lecture")})
            timed[term.term_id] = rows
        return timed[term.term_id]

    # the roadmap's work per day
    cur = engine.current_plan(db, uid)
    roadmap: dict[str, list[dict[str, Any]]] = {}
    if cur is not None:
        goal = _goal_skills(cur["plan"])
        for d in _days(db, uid, cur["plan"]):
            if start.isoformat() <= d["date"] <= end.isoformat():
                roadmap[d["date"]] = [
                    {"id": _entry_id(e), "title": e["title"] + (f" · part {e['part']}" if e.get("part") else ""), "minutes": e["minutes"], "kind": e["kind"],
                     "category": _category(e), "done": bool(e["done"]), "route": _route(e, goal), "check": _needs_check(e)}
                    for e in d["entries"]
                ]

    items: dict[str, list[dict[str, Any]]] = {}
    for r in db.execute("SELECT * FROM calendar_items WHERE user_id = %s AND day BETWEEN %s AND %s ORDER BY day, all_day DESC, start_min, id", (uid, start, end)).fetchall():
        items.setdefault(r["day"].isoformat(), []).append(_item(r))

    sessions = _circle_sessions(db, uid, start, end)

    days = []
    d = start
    while d <= end:
        term = next((t for t in kb().terms if _teaching(t, d)), None)
        classes = [c for c in term_classes(term) if c["day"] == DAYS[d.weekday()]] if term else []
        key = d.isoformat()
        days.append({"date": key, "classes": sorted(classes, key=lambda c: c["start"]), "academic": _academic(d), "roadmap": roadmap.get(key, []), "items": items.get(key, []), "circle_sessions": sessions.get(key, [])})
        d += timedelta(days=1)

    # "Protected time": how many classes a week this term (or the next one, between terms)
    now = semester.terms_now_and_next(today)
    weekly = len(term_classes(now[0][0])) if now else 0
    return engine.to_json({"today": today, "routine": _routine(db, uid), "weekly_classes": weekly, "timetable_placeholder": bool(kb().timetable), "days": days})


def _circle_sessions(db: Db, uid: int, start: date, end: date) -> dict[str, list[dict[str, Any]]]:
    """The student's circles' calls on each day, in the student's timezone (a call past midnight is cut there)."""
    zone = proactive.zone_of(engine.settings_row(db, uid).get("routine"))
    lo = datetime.combine(start, time.min, zone)
    hi = datetime.combine(end + timedelta(days=1), time.min, zone)
    rows = db.execute(
        """
        SELECT s.*, ci.name AS circle_name, ci.color
        FROM circle_sessions s
        JOIN circle_members m ON m.circle_id = s.circle_id AND m.user_id = %s
        JOIN circles ci ON ci.id = s.circle_id
        WHERE s.status <> 'cancelled' AND s.starts_at < %s AND s.starts_at + make_interval(mins => s.minutes) > %s
        ORDER BY s.starts_at
        """,
        (uid, hi, lo),
    ).fetchall()
    out: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        local = r["starts_at"].astimezone(zone)
        begin = local.hour * 60 + local.minute
        out.setdefault(local.date().isoformat(), []).append(
            {
                "id": r["id"],
                "circle_id": r["circle_id"],
                "circle": r["circle_name"],
                "color": r["color"],
                "title": r["title"],
                "start": begin,
                "minutes": min(r["minutes"], 24 * 60 - begin),
                "status": calls.phase(r),
            }
        )
    return out


class ItemIn(BaseModel):
    kind: Literal["event", "task"]
    title: str = Field(min_length=1, max_length=100)
    date: date
    all_day: bool = False
    start: int | None = Field(default=None, ge=0, le=1439)
    minutes: int | None = Field(default=None, ge=5, le=720)
    notes: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def timed(self) -> ItemIn:
        if self.kind == "task":
            self.all_day = False
        if not self.all_day and (self.start is None or self.minutes is None):
            raise ValueError("a timed item needs a start and a length")
        if self.start is not None and self.minutes is not None and self.start + self.minutes > 24 * 60:
            raise ValueError("it has to end by midnight")
        return self


@router.post("/items", status_code=status.HTTP_201_CREATED)
def add_item(body: ItemIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    r = db.execute(
        "INSERT INTO calendar_items (user_id, kind, title, day, all_day, start_min, minutes, notes) VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING *",
        (user["id"], body.kind, body.title.strip(), body.date, body.all_day, None if body.all_day else body.start, None if body.all_day else body.minutes, body.notes),
    ).fetchone()
    return _item(r)


@router.put("/items/{item_id}")
def edit_item(item_id: int, body: ItemIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    r = db.execute(
        "UPDATE calendar_items SET kind = %s, title = %s, day = %s, all_day = %s, start_min = %s, minutes = %s, notes = %s WHERE id = %s AND user_id = %s RETURNING *",
        (body.kind, body.title.strip(), body.date, body.all_day, None if body.all_day else body.start, None if body.all_day else body.minutes, body.notes, item_id, user["id"]),
    ).fetchone()
    if r is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such item")
    return _item(r)


class DoneIn(BaseModel):
    done: bool


@router.post("/items/{item_id}/done")
def tick(item_id: int, body: DoneIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    r = db.execute("UPDATE calendar_items SET done = %s WHERE id = %s AND user_id = %s AND kind = 'task' RETURNING *", (body.done, item_id, user["id"])).fetchone()
    if r is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such task")
    return _item(r)


@router.delete("/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_item(item_id: int, user: CurrentStudent, db: Db) -> None:
    db.execute("DELETE FROM calendar_items WHERE id = %s AND user_id = %s", (item_id, user["id"]))


class RoutineIn(BaseModel):
    bedtime: int = Field(ge=0, le=1439)
    wake: int = Field(ge=0, le=1439)
    tz: str | None = Field(default=None, max_length=64)  # the browser's IANA timezone, for the buddy's quiet hours


@router.put("/routine")
def set_routine(body: RoutineIn, user: CurrentStudent, db: Db) -> dict[str, int]:
    """Sleep hours: shown as protected time (the roadmap doesn't use them yet)."""
    if body.bedtime == body.wake:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Bedtime and wake time can't be the same")
    from api.proactive import student_zone

    # the timezone the bell saved (routes/notifications.py) is kept unless a valid new one comes with the routine
    tz = body.tz if student_zone({"tz": body.tz}) else (engine.settings_row(db, user["id"]).get("routine") or {}).get("tz")
    engine.update_settings(db, user["id"], routine={"bedtime": body.bedtime, "wake": body.wake, **({"tz": tz} if tz else {})})
    return {"bedtime": body.bedtime, "wake": body.wake}
