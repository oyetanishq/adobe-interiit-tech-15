"""Place work on days.

This is v1's day placer with one addition: an entry may carry a release date, the first day it
may start on. The solver sets release dates to the first day of the week it chose; with no release
dates the result is exactly v1's. Semester work is placed by v1's own code and is never moved.
"""

from __future__ import annotations

import math
from datetime import date

from recmodel.build import _semester, _take  # v1's semester placer and its splitting rule, used as they are
from recmodel.daycap import Day, days_between
from recmodel.enrol import enrolment
from recmodel.kb import KB
from recmodel.state import State


class Calendar:
    """The days from today to the hard date, with semester work already placed."""

    def __init__(self, kb: KB, profile: dict, state: State, today: date, hard_date: date, extra: int = 0):
        self.kb, self.today, self.hard_date, self.extra = kb, today, hard_date, extra
        enrolled = enrolment(kb, profile, today)
        self.days: list[Day] = days_between(kb, profile, today, hard_date, extra, enrolled)
        self.sem_entries, self.spill, self.sem_shortfall = _semester(kb, enrolled, state, self.days)
        self.free = {d.date: d.goal - self.spill[d.date] for d in self.days}
        self.index = {d.date: i for i, d in enumerate(self.days)}

    def week_of(self, day: date) -> int:
        return (day - self.today).days // 7

    def weeks(self) -> int:
        return (len(self.days) + 6) // 7

    def week_capacity(self) -> list[int]:
        caps = [0] * self.weeks()
        for d in self.days:
            caps[self.week_of(d.date)] += self.free[d.date]
        return caps

    def week_start(self, week: int) -> date:
        return self.days[min(week * 7, len(self.days) - 1)].date


def place(cal: Calendar, state: State, entries: list[dict], release: dict[int, date] | None = None) -> dict:
    """Fill the goal minutes with `entries` in the order given. Returns what v1's `schedule` returns,
    plus `first_day`: the day each entry starts on."""
    policy = cal.kb.policy
    min_part = policy["min_part_minutes"]
    days = cal.days
    free = dict(cal.free)
    capacity = sum(free.values())
    placed: dict[date, list[dict]] = {d.date: [] for d in days}
    unplaced: list[dict] = []
    first_day: dict[int, str] = {}
    finish: date | None = None
    di = 0
    for n, entry in enumerate(entries):
        if unplaced:  # keep the order: nothing is placed after something that did not fit
            unplaced.append(dict(entry))
            continue
        if release and n in release:
            di = max(di, cal.index.get(release[n], di))
        left = entry["minutes"]
        pieces: list[tuple[date, int]] = []
        j = di
        while left > 0 and j < len(days):
            take = _take(left, free[days[j].date], min_part)
            if take > 0:
                pieces.append((days[j].date, take))
                left -= take
            if left > 0:
                j += 1
        if left > 0:
            unplaced.append(dict(entry))
            continue
        for k, (day, minutes) in enumerate(pieces, 1):
            piece = dict(entry, minutes=minutes)
            if len(pieces) > 1:
                piece["part"] = f"{k}/{len(pieces)}"
            placed[day].append(piece)
            free[day] -= minutes
        first_day[n] = pieces[0][0].isoformat()
        di, finish = j, pieces[-1][0]

    needed = sum(e["minutes"] for e in entries)
    spread = state.spread / 1000
    variance = sum((spread * e["minutes"]) ** 2 for e in entries)
    buffer = max(policy["buffer_z"] * math.sqrt(variance), policy["buffer_min_share"] * needed)
    buffer = -(-int(math.ceil(buffer)) // 5) * 5 if needed else 0
    slack = sum(free[d.date] for d in days if finish is None or d.date >= finish)
    missing = sum(e["minutes"] for e in unplaced)
    fits = not unplaced and slack >= buffer

    out_days = []
    for d in days:
        day_entries = cal.sem_entries[d.date] + placed[d.date]
        if day_entries:
            out_days.append(
                {
                    "date": d.date.isoformat(),
                    "kind": d.kind,
                    "minutes": {"available": d.base, "semester": d.semester + cal.spill[d.date], "goal": d.goal - cal.spill[d.date]},
                    "entries": day_entries,
                }
            )
    return {
        "days": out_days,
        "unplaced": unplaced,
        "semester_shortfall": cal.sem_shortfall,
        "fits": fits,
        "first_day": first_day,
        "summary": {
            "goal_minutes": needed,
            "goal_capacity_minutes": capacity,
            "buffer_minutes": buffer,
            "slack_minutes": slack,
            "shortfall_minutes": 0 if fits else missing + max(0, buffer - slack),
            "finish_date": finish.isoformat() if finish else None,
        },
    }
