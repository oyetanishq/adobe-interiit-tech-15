"""Which course teaches each module: the owner rule (docs/roadmap/semester-and-roadmap.md).

A module a course teaches belongs to that course. A course teaches the modules of its topics
(data/knowledge_base/course_topics.csv) up to the level it lists, in study order, and splits them at the mid-sem:
the first share before it, the rest after, where the share is the fraction of the term's teaching days
that come before the mid-sem. Each module is due the day before its half's exams.

The courses looked at are this term's and every later one: the terms in the calendar, then the programme's
later semesters, with dates carried over from the last calendar term of the same season (a semester-6
course still teaches its topics when the calendar has no dates for it yet). An elective slot not chosen yet
teaches nothing: no course is known. A past course is not an owner; the grade decides about it (state.py).

For one goal, a module is booked to the earliest course that has it due on or before the goal's date. A goal
date before that leaves it to the goal side, which teaches it now; the course then revises it.

Pure: the KB, the profile and today in. No model call and no clock read.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from .enrol import courses_in, semester_by_term
from .kb import KB, Module, Term

HALVES = ("before", "after")  # the mid-sem


@dataclass(frozen=True)
class Window:
    """A term's dates, as the calendar gives them or carried over from an earlier year (`in_calendar` False)."""

    term_id: str
    semester: int
    starts: date
    midsem: tuple[date, date]
    teaching_end: date
    endsem: tuple[date, date]
    end: date
    share: float  # of the teaching days that come before the mid-sem
    in_calendar: bool


@dataclass(frozen=True)
class Booking:
    """One module a course teaches in one term."""

    module_id: str
    topic_id: str
    course_id: str
    course: str  # the course's name
    term_id: str
    semester: int
    half: str  # before | after (the mid-sem)
    due: date  # the day before that half's exams
    release: date  # the first day it is studied, so a course's modules spread evenly over their half
    in_calendar: bool
    moved: bool = False  # the student moved it to the other half
    catch_up: bool = False  # due before the mid-sem but not done by then: now due before the end-sems
    pos: int = 0  # its place in the course's study order

    def view(self) -> dict:
        out = {
            "course_id": self.course_id,
            "course": self.course,
            "term_id": self.term_id,
            "semester": self.semester,
            "half": self.half,
            "due": self.due.isoformat(),
            "release": self.release.isoformat(),
        }
        if not self.in_calendar:
            out["in_calendar"] = False
        if self.catch_up:
            out["catch_up"] = True
        return out


def _teaching_days(kb: KB, term: Term, start: date, end: date) -> int:
    n, d = 0, start
    while d <= end:
        if d.weekday() < 5 and d not in kb.holidays and d not in term.no_class_days and not any(a <= d <= b for a, b in term.recess):
            n += 1
        d += timedelta(days=1)
    return n


def teaching_share(kb: KB, term: Term) -> float:
    """The fraction of the term's teaching days before the mid-sem (2026-even: 35 of 75, about 47%)."""
    one = timedelta(days=1)
    before = _teaching_days(kb, term, term.teaching_start, term.midsem[0] - one)
    after = _teaching_days(kb, term, term.midsem[1] + one, term.teaching_end)
    return before / (before + after) if before + after else 0.5


def _shift(d: date, years: int) -> date:
    try:
        return d.replace(year=d.year + years)
    except ValueError:  # 29 February
        return d.replace(year=d.year + years, day=28)


def windows(kb: KB, profile: dict, today: date) -> list[Window]:
    """This term (or the next, between terms) and every later one, up to the programme's last semester."""
    semesters = semester_by_term(kb, profile, today)
    if not semesters:
        return []
    out: list[Window] = []
    for t in kb.terms:
        if t.term_id in semesters and t.end >= today:
            out.append(Window(t.term_id, semesters[t.term_id], t.teaching_start, t.midsem, t.teaching_end, t.endsem, t.end, teaching_share(kb, t), True))
    last_sem = max(semesters.values())
    top = max((c.semester for c in kb.courses.values() if c.programme == profile.get("programme")), default=0)
    for s in range(last_sem + 1, top + 1):
        season = "odd" if s % 2 else "even"
        base = next((t for t in reversed(kb.terms) if t.season == season and t.term_id in semesters), None)
        if base is None:
            continue
        years = (s - semesters[base.term_id]) // 2
        head = base.term_id.split("-")[0]
        term_id = f"{int(head) + years}-{season}" if head.isdigit() else f"{base.term_id}+{years}"
        w = Window(
            term_id, s, _shift(base.teaching_start, years), (_shift(base.midsem[0], years), _shift(base.midsem[1], years)),
            _shift(base.teaching_end, years), (_shift(base.endsem[0], years), _shift(base.endsem[1], years)),
            _shift(base.end, years), teaching_share(kb, base), False,
        )
        if w.end >= today:
            out.append(w)
    return out


def course_modules(kb: KB, course_id: str) -> list[Module]:
    """The modules a course teaches, in study order: topic by topic, each topic's modules up to the course's
    level, a module never before its prerequisites within the course."""
    topics = kb.course_topics.get(course_id, {})
    mods = [m for t, level in topics.items() if t in kb.topics for m in kb.chain.get(t, []) if m.level <= level]
    ids = {m.module_id for m in mods}

    def key(m: Module):
        t = kb.topics[m.topic_id]
        return (t.skill_id, t.order, t.topic_id, m.level, m.order, m.module_id)

    order: list[Module] = []
    done: set[str] = set()
    rest = sorted(mods, key=key)
    while rest:
        # the first module (in topic order) whose prerequisites inside the course are already in the order
        m = next((m for m in rest if all(p in done or p not in ids for p in kb.prereqs[m.module_id])), rest[0])
        order.append(m)
        done.add(m.module_id)
        rest.remove(m)
    return order


def split(kb: KB, course_id: str, share: float, moved: dict[str, str] | None = None) -> dict[str, str]:
    """Each module's half: the first `share` of the course's minutes before the mid-sem (a module goes before when
    its middle falls inside that share), the rest after. `moved` are the student's own choices, which win."""
    mods = course_modules(kb, course_id)
    total = sum(m.minutes for m in mods)
    out: dict[str, str] = {}
    done = 0
    for m in mods:
        out[m.module_id] = "before" if done + m.minutes / 2 <= share * total else "after"
        done += m.minutes
    for mid, half in (moved or {}).items():
        if mid in out and half in HALVES:
            out[mid] = half
    return out


def bookings(kb: KB, profile: dict, today: date) -> dict[str, list[Booking]]:
    """Every module a course of this term or a later one teaches -> the courses that teach it, earliest due first."""
    one = timedelta(days=1)
    moves = profile.get("course_halves") or {}
    out: dict[str, list[Booking]] = {}
    for w in windows(kb, profile, today):
        for cid, name, _ in courses_in(kb, profile, w.semester) or []:
            course = kb.courses.get(cid)
            if course is None or course.kind == "slot" or not kb.course_topics.get(cid):
                continue  # an elective not chosen yet teaches nothing
            mods = course_modules(kb, cid)
            pos = {m.module_id: i for i, m in enumerate(mods)}
            moved = moves.get(cid) or {}
            halves = split(kb, cid, w.share, moved)
            for half in HALVES:
                group = [m for m in mods if halves[m.module_id] == half]
                start, stop, due = (
                    (w.starts, w.midsem[0] - one, w.midsem[0] - one) if half == "before" else (w.midsem[1] + one, w.teaching_end, w.endsem[0] - one)
                )
                span = max(1, (stop - start).days + 1)
                for k, m in enumerate(group):
                    release, d, catch_up = start + timedelta(days=(k * span) // len(group)), due, False
                    if half == "before" and due < today:
                        # the mid-sem has passed: what is left of the first half is due before the end-sems
                        release, d, catch_up = w.midsem[1] + one, w.endsem[0] - one, True
                    b = Booking(
                        m.module_id, m.topic_id, cid, name, w.term_id, w.semester, half, d, release, w.in_calendar, m.module_id in moved, catch_up, pos[m.module_id]
                    )
                    out.setdefault(m.module_id, []).append(b)
    for bs in out.values():
        bs.sort(key=lambda b: (b.due, b.release, b.course_id))
    return out


def move_to(b: Booking, w: Window, today: date) -> str | None:
    """The half a course's module can move to (the student's choice, `course_halves`), or None: to after the mid-sem
    while it is in the first half and not yet carried over, to before it while the mid-sem hasn't begun."""
    if b.half == "before":
        return None if b.catch_up else "after"
    return "before" if w.midsem[0] > today else None


def owned(booked: dict[str, list[Booking]], hard: date) -> dict[str, Booking]:
    """For a goal due on `hard`: each module a course has due by then -> the earliest such course."""
    out: dict[str, Booking] = {}
    for mid, bs in booked.items():
        b = next((b for b in bs if b.due <= hard), None)
        if b is not None:
            out[mid] = b
    return out


def owned_modules(kb: KB, profile: dict, today: date, hard: date) -> dict[str, Booking]:
    """owned(bookings(...)): the modules the courses teach before a goal's date."""
    return owned(bookings(kb, profile, today), hard)
