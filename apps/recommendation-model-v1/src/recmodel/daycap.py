"""How many self-study minutes a day has, and how they split between semester and goal work."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from .kb import KB, Term
from .policy import r5


@dataclass(frozen=True)
class Day:
    date: date
    kind: str  # teaching | weekend | holiday | recess | exam_prep | exam | break
    term_id: str | None
    base: int
    semester: int
    goal: int


def term_for(kb: KB, d: date) -> Term | None:
    for t in kb.terms:
        if t.teaching_start <= d <= t.end:
            return t
    return None


def day_info(kb: KB, profile: dict, d: date, extra: int = 0, enrolment: dict | None = None) -> Day:
    """`enrolment` is the courses per term (see enrol.py). A term with no courses takes no semester share."""
    hours = profile["hours"]
    teach, free = int(hours["teaching_day_minutes"]), int(hours["free_day_minutes"])
    term = term_for(kb, d)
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
