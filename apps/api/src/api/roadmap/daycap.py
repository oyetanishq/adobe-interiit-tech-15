"""How many self-study minutes a day has, and how they split between semester and goal work."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from .kb import KB, Term
from .policy import r5


@dataclass(frozen=True)
class Day:
    date: date
    kind: str  # teaching | weekend | holiday | recess | exam_prep | exam | exam_rest | ramp | break | off
    term_id: str | None
    base: int
    semester: int
    goal: int


def term_for(kb: KB, d: date) -> Term | None:
    for t in kb.terms:
        if t.teaching_start <= d <= t.end:
            return t
    return None


def on_break(profile: dict, d: date) -> bool:
    """A day inside one of the student's own breaks (`profile["breaks"]`)."""
    iso = d.isoformat()
    return any(b["from"] <= iso <= b["to"] for b in profile.get("breaks") or [])


# A break this long or longer (a vacation) is followed by the ramp too; shorter ones are not
RAMP_AFTER_BREAK_DAYS = 3


def exam_spans(kb: KB, profile: dict) -> list[tuple[date, date]]:
    """Every exam period: the institute's mid-sem and end-sem exams, and the student's own (breaks of kind exam)."""
    spans = [span for t in kb.terms for span in (t.midsem, t.endsem)]
    for b in profile.get("breaks") or []:
        if b.get("kind") == "exam":
            spans.append((date.fromisoformat(b["from"]), date.fromisoformat(b["to"])))
    return spans


# The exam pause's limits and default (B9): Profile, this engine and the web form each had their own, and a missing
# setting meant "off" while the database's default is on. The default matches migration 0033's column default.
PAUSE_MAX = {"before": 30, "rest": 14, "ramp": 21}
PAUSE_DEFAULT = {"on": True, "before": 7, "rest": 2, "ramp": 5}


def pause(kb: KB, profile: dict, d: date) -> tuple[str, float, date] | None:
    """How the exam pause (`profile["exam_pause"]`, docs/roadmap/exam-pause.md) changes day d, if it does:
    ("exam_prep" | "exam", 0, exam end) no roadmap tasks in the days before an exam and during it;
    ("exam_rest", 0, rest end) no study at all for a few days after it;
    ("ramp", share, ramp end) a part of the usual time, growing from a third to full, after an exam or a vacation.
    None when the pause is off or d is an ordinary day. The third value is when the pause stage ends."""
    p = profile.get("exam_pause") or {}
    if not p.get("on"):
        return None
    before, rest, ramp = (int(p.get(k, PAUSE_DEFAULT[k])) for k in ("before", "rest", "ramp"))
    found: list[tuple[int, str, float, date]] = []  # (strength, kind, share, until): the strongest wins
    for a, b in exam_spans(kb, profile):
        if a <= d <= b:
            found.append((3, "exam", 0.0, b))
        elif 0 < (a - d).days <= before:
            found.append((3, "exam_prep", 0.0, b))
        elif 0 < (d - b).days <= rest:
            found.append((2, "exam_rest", 0.0, b + timedelta(days=rest)))
        elif ramp and 0 < (d - b).days - rest <= ramp:
            k = (d - b).days - rest
            found.append((1, "ramp", 1 / 3 + (2 / 3) * (k - 1) / ramp, b + timedelta(days=rest + ramp)))
    for brk in profile.get("breaks") or []:
        a, b = date.fromisoformat(brk["from"]), date.fromisoformat(brk["to"])
        if brk.get("kind") != "exam" and (b - a).days + 1 >= RAMP_AFTER_BREAK_DAYS and ramp and 0 < (d - b).days <= ramp:
            k = (d - b).days
            found.append((1, "ramp", 1 / 3 + (2 / 3) * (k - 1) / ramp, b + timedelta(days=ramp)))
    if not found:
        return None
    _, kind, share, until = max(found, key=lambda f: (f[0], -f[2]))
    return kind, share, until


def day_info(kb: KB, profile: dict, d: date, extra: int = 0, enrolment: dict | None = None) -> Day:
    day = _day_info(kb, profile, d, extra, enrolment)
    if day.kind == "off":
        return day
    paused = pause(kb, profile, d)
    if paused is None:
        return day
    kind, share, _ = paused
    if kind in ("exam", "exam_prep"):  # semester study (if planned) goes on; roadmap tasks stop
        return Day(d, kind, day.term_id, day.semester, day.semester, 0)
    if kind == "exam_rest":
        return Day(d, kind, day.term_id, 0, 0, 0)
    base = r5(day.base * share)
    semester = min(base, r5(day.semester * share))
    return Day(d, "ramp", day.term_id, base, semester, base - semester)


def _day_info(kb: KB, profile: dict, d: date, extra: int = 0, enrolment: dict | None = None) -> Day:
    """`enrolment` is the courses per term (see enrol.py). A term with no courses takes no semester share.

    `hours.weekday_minutes` (Monday first) replaces the teaching-day and free-day minutes when given.
    A day in `breaks` has no minutes at all. `include_semester: false` gives every minute to the goal."""
    term = term_for(kb, d)
    if on_break(profile, d):
        return Day(d, "off", term.term_id if term else None, 0, 0, 0)
    hours = profile["hours"]
    weekday = hours.get("weekday_minutes")
    if weekday is not None:
        teach = free = int(weekday[d.weekday()])
    else:
        teach, free = int(hours["teaching_day_minutes"]), int(hours["free_day_minutes"])
    if term is None:
        return Day(d, "break", None, free + extra, 0, free + extra)

    policy = kb.policy
    prep = policy["exam_prep_days"]
    weekend = d.weekday() >= 5
    no_class = weekend or d in kb.holidays or d in term.no_class_days or d > term.teaching_end

    def within(span) -> bool:
        return span[0] <= d <= span[1]

    def just_before(start: date) -> bool:
        return 0 < (start - d).days <= prep

    if within(term.midsem) or within(term.endsem):
        kind, base, share = "exam", free, 1.0
    elif any(within(r) for r in term.recess):
        kind, base, share = "recess", free, 0.0
    elif just_before(term.midsem[0]) or just_before(term.endsem[0]) or d > term.teaching_end:
        kind, base, share = "exam_prep", (free if no_class else teach), 1.0
    elif no_class:
        kind, base, share = ("weekend" if weekend else "holiday"), free, policy["semester_share_teaching"]
    else:
        kind, base, share = "teaching", teach, policy["semester_share_teaching"]

    if enrolment is not None and enrolment.get(term.term_id) == []:
        share = 0.0
    if not profile.get("include_semester", True):
        share = 0.0
    base += extra
    semester = min(base, r5(base * share))
    return Day(d, kind, term.term_id, base, semester, base - semester)


def days_between(kb: KB, profile: dict, start: date, end: date, extra: int = 0, enrolment: dict | None = None) -> list[Day]:
    out = []
    d = start
    while d <= end:
        out.append(day_info(kb, profile, d, extra, enrolment))
        d += timedelta(days=1)
    return out
