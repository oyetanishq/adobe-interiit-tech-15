"""How well each catalogue opportunity fits one student: the "Why this fits you" on the Opportunities page.

Every number comes from the student's own data, and every sentence is built from those numbers, so nothing is
guessed or written by a model:

- Goal fit: the share of what is left for the student's goal that the opportunity works on. Each goal skill's
  remaining gap (1 - shown, from api/mastery.py) is weighted by its necessity; the opportunity's `exercises` say
  which skills it builds. A skill with no evidence yet still counts as left to do (its whole weight), and the
  reasons say so. Only opportunities in the goal's own domain get a fit; the rest are 0.
- Readiness: for each skill in `required` (level 1-3), the share of that level the student has shown across the
  skill's goal topics, averaged over the skills that can be measured. A skill outside the goal, or one never
  tested, is unknown, never zero, and the reasons name it.
- Time: free minutes from today to the end of the next window (the day's goal minutes less what the roadmap has
  already placed there) against the opportunity's `effort` (prep + weekly x weeks). A roadmap usually fills every
  goal minute until it finishes, so when that is short the opportunity may borrow the spare time the roadmap keeps
  later, before the goal date (less its safety buffer): the roadmap work it displaces moves there.
- Eligibility: year, branch and CGPA from the academic record. Age, team and the organiser's own check cannot be
  known here, so they are left for the student to confirm.

The mode is what the student should do now: act (ready, eligible, it fits the plan and opens within eight weeks),
prepare (readiness under 70%), or later (with the reason). Nothing here is stored.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any, Callable

from api.eligibility import all_of

ACT_READINESS = 0.7
ACT_WINDOW_DAYS = 56
STALE_DAYS = 365


@dataclass
class GoalSkill:
    skill_id: str
    name: str
    weight: float  # share of the goal (necessity, normalised)
    gap: float | None  # 1 - shown; None when nothing has been tested
    levels: list[int]  # the level shown in each of the skill's goal topics (0-3)
    minutes_left: int = 0  # roadmap modules of this skill not yet finished


@dataclass
class Student:
    today: date
    goal_name: str | None
    goal_domain: str | None
    skills: dict[str, GoalSkill] = field(default_factory=dict)
    names: dict[str, str] = field(default_factory=dict)  # every skill's display name
    year: int | None = None
    programme: str = ""
    cgpa: float | None = None
    active_backlogs: int = 0
    exams: list[dict[str, str]] = field(default_factory=list)
    free: Callable[[date, date], int] = lambda start, end: 0  # free minutes, both days included
    spare: Callable[[date], int] = lambda after: 0  # free minutes after a day, up to the goal date, less the buffer


# ---------------------------------------------------------------- windows


def _monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def _month_end(year: int, month: int) -> date:
    return (date(year + month // 12, month % 12 + 1, 1)) - timedelta(days=1)


def next_cycle(window: dict[str, Any], weeks: int, today: date) -> dict[str, Any] | None:
    """The next window still open or to come, with when the work would run (starts/ends), as the template has it:
    participation starts the Monday after applications close. None when the organiser has not announced one."""
    kind = window.get("kind")
    span = timedelta(days=max(1, weeks) * 7 - 1)
    if kind == "ongoing":
        starts = _monday(today) + timedelta(days=7)
        return {"opens": today, "closes": today + timedelta(days=55), "starts": starts, "ends": starts + span, "confidence": "ongoing"}
    if kind != "annual":
        return None
    confirmed = window.get("confirmed")
    if confirmed:
        c = {k: date.fromisoformat(confirmed[k]) for k in ("opens", "closes", "starts", "ends")}
        if c["closes"] >= today:
            return {**c, "confidence": "confirmed"}
    months = window.get("months")
    if not months:
        return None
    open_m, close_m = months
    for year in range(today.year - 1, today.year + 3):
        if confirmed and confirmed["opens"].startswith(f"{year}-"):
            continue  # that year's confirmed dates are already past
        opens = date(year, open_m, 1)
        closes = _month_end(year + (1 if close_m < open_m else 0), close_m)
        if closes >= today:
            starts = _monday(closes) + timedelta(days=7)
            return {"opens": opens, "closes": closes, "starts": starts, "ends": starts + span, "confidence": "estimated"}
    return None


# ---------------------------------------------------------------- the score


def _pct(x: float) -> int:
    return round(100 * x)


def _hours(minutes: int) -> str:
    if minutes < 60:
        return f"{minutes} min"
    h = minutes / 60
    return f"{h:.0f} h" if h >= 10 or h == int(h) else f"{h:.1f} h"


def _join(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def _when(d: date) -> str:
    return f"{d.day} {d.strftime('%b %Y')}"


def eligibility(item: dict[str, Any], s: Student) -> list[dict[str, Any]]:
    """One row per rule: pass is True, False, or None when the student has to confirm it themselves."""
    rules = item.get("eligibility") or {}
    rows = []
    if rules.get("year"):
        ok = None if s.year is None else s.year >= rules["year"]
        rows.append({"label": f"Year {rules['year']} or above", "detail": f"You are in year {s.year}" if s.year else "Year not on record", "pass": ok})
    if rules.get("branch"):
        ok = rules["branch"].lower() in s.programme.lower() if s.programme else None
        rows.append({"label": f"{rules['branch']} branch", "detail": s.programme or "Programme not on record", "pass": ok})
    if rules.get("cgpa"):
        ok = None if s.cgpa is None else s.cgpa >= rules["cgpa"]
        rows.append({"label": f"CGPA {rules['cgpa']} or above", "detail": f"Your CGPA is {s.cgpa:.2f}" if s.cgpa is not None else "No CGPA yet", "pass": ok})
    if rules.get("age"):
        rows.append({"label": f"{rules['age']} or older", "detail": "Confirm this yourself", "pass": None})
    if rules.get("team"):
        lo, hi = rules["team"]
        rows.append({"label": f"Team of {lo}" if lo == hi else f"Team of {lo}–{hi}", "detail": "You form the team", "pass": None})
    if rules.get("organizerCheck"):
        rows.append({"label": "The organiser confirms eligibility", "detail": "Checked when you apply", "pass": None})
    return rows


def score(item: dict[str, Any], s: Student) -> dict[str, Any]:
    """The fit of one opportunity for one student, with the numbers and the sentences behind them."""
    name = lambda sid: s.names.get(sid, sid.replace("_", " ").capitalize())  # noqa: E731
    in_goal = item.get("domain") == s.goal_domain and bool(s.skills)

    # Goal fit: the weighted share of what is left that this opportunity works on
    left = {sid: g.weight * (1.0 if g.gap is None else g.gap) for sid, g in s.skills.items()}
    total = sum(left.values())
    builds = sorted((sid for sid in item.get("exercises", []) if sid in s.skills and left[sid] > 0), key=lambda sid: -left[sid])
    fit = (sum(left[sid] for sid in builds) / total if total else 0.0) if in_goal else 0.0

    # Readiness: how much of each required level the student has shown
    skills, raw = [], []
    for sid, level in (item.get("required") or {}).items():
        g = s.skills.get(sid)
        if g is None or g.gap is None or not g.levels:
            ratio = None
        else:
            ratio = sum(min(shown, level) / level for shown in g.levels) / len(g.levels)
            raw.append(ratio)
        skills.append(
            {
                "skill_id": sid,
                "name": name(sid),
                "required": level,
                "ratio": None if ratio is None else round(ratio, 3),
                "tracked": g is not None,
                "minutes_left": g.minutes_left if g else 0,
            }
        )
    readiness = sum(raw) / len(raw) if raw else None
    untested = [x["name"] for x in skills if x["tracked"] and x["ratio"] is None]
    outside = [x["name"] for x in skills if not x["tracked"]]

    # Time: free minutes before the next window ends against the effort it takes
    effort = item.get("effort") or {}
    weeks = int(effort.get("weeks", 0))
    need = int(effort.get("prep", 0)) + int(effort.get("weekly", 0)) * weeks
    cycle = next_cycle(item.get("window") or {}, weeks, s.today)
    free = s.free(s.today, cycle["ends"]) if cycle else None
    borrowed, fits_time = 0, None
    if free is not None:
        spare = 0 if free >= need else s.spare(cycle["ends"])
        fits_time = free + spare >= need
        borrowed = max(0, need - free) if fits_time else 0
        free_total = free + spare

    rows = eligibility(item, s)
    blocked = [r for r in rows if r["pass"] is False]  # all_of(rows) is False exactly when this is non-empty
    stale = (s.today - date.fromisoformat(item["source"]["checked"])).days > STALE_DAYS if item.get("source", {}).get("checked") else False
    clash = None
    if cycle:
        clash = next(
            (
                e
                for e in s.exams
                if date.fromisoformat(e["end"]) >= s.today
                and date.fromisoformat(e["start"]) <= cycle["ends"]
                and date.fromisoformat(e["end"]) >= max(s.today, cycle["starts"] if cycle["confidence"] != "ongoing" else s.today)
            ),
            None,
        )
    near = cycle is not None and (cycle["confidence"] == "ongoing" or (cycle["opens"] - s.today).days <= ACT_WINDOW_DAYS)

    # What to do now
    if readiness is not None and readiness < ACT_READINESS:
        mode = "prepare"
    elif not blocked and near and fits_time and not clash and not s.active_backlogs and readiness is not None and cycle and cycle["confidence"] != "estimated":
        mode = "act"
    else:
        mode = "later"

    # The sentences, each from a number above
    if not in_goal:
        why = (
            f"This is outside your {s.goal_name} goal, so it doesn't count toward it."
            if s.goal_name
            else "Set a goal on your roadmap to see how this fits you."
        )
    elif builds:
        why = f"This builds {_join([name(b) for b in builds[:3]])}: {_pct(fit)}% of what's left for your {s.goal_name} goal."
    else:
        why = f"The skills this builds are already where your {s.goal_name} goal needs them."

    reasons: list[str] = []
    reasons += [f"Not eligible yet: {r['label'].lower()} ({r['detail'].lower()})." for r in blocked]
    if s.active_backlogs:
        reasons.append("You have an active backlog. Clear it before taking on extra work.")
    if readiness is not None:
        weakest = min((x for x in skills if x["ratio"] is not None), key=lambda x: x["ratio"])
        if readiness < ACT_READINESS:
            reasons.append(
                f"Your readiness is {_pct(readiness)}%. Act now needs {_pct(ACT_READINESS)}%. "
                f"{weakest['name']} is at {_pct(weakest['ratio'])}% of level {weakest['required']}."
            )
        else:
            reasons.append(f"You're {_pct(readiness)}% ready for the skills it asks for.")
    if untested:
        reasons.append(f"Not tested yet: {_join(untested)}. Readiness shows once you've answered a few questions.")
    if outside and in_goal:
        reasons.append(f"{_join(outside)} isn't part of your goal, so we can't measure it.")
    fresh = [name(b) for b in builds if s.skills[b].gap is None]
    if in_goal and fresh:
        reasons.append(f"{_join(fresh)} {'has' if len(fresh) == 1 else 'have'} no evidence yet, so all of it counts as left to do.")
    if clash:
        reasons.append(f"{clash['name']} run {_when(date.fromisoformat(clash['start']))} – {_when(date.fromisoformat(clash['end']))}, inside this window.")
    if cycle is None:
        reasons.append("The organiser hasn't announced the next window yet.")
    elif cycle["confidence"] == "estimated":
        reasons.append("The window is based on past years. This year's dates aren't confirmed.")
    elif not near:
        reasons.append(f"The next window opens {_when(cycle['opens'])}.")
    if fits_time is False:
        reasons.append(
            f"It takes about {_hours(need)}. Your plan has {_hours(free_total)} free before {_when(cycle['ends'])}, "
            "counting the spare time your roadmap keeps before your goal date."
        )
    elif borrowed:
        reasons.append(
            f"It takes about {_hours(need)}. Your roadmap fills your time before {_when(cycle['ends'])}, "
            f"so {_hours(borrowed)} of it comes from the spare time kept before your goal date."
        )
    elif fits_time:
        reasons.append(f"It takes about {_hours(need)}. Your plan has {_hours(free)} free before {_when(cycle['ends'])}.")
    if stale:
        reasons.append("The source was checked over a year ago and may be out of date.")

    next_steps = []
    gaps = [x for x in skills if x["ratio"] is not None and x["ratio"] < ACT_READINESS]
    if gaps:
        timed = [f"{x['name']} ({_hours(x['minutes_left'])} of modules left)" if x["minutes_left"] else x["name"] for x in gaps]
        next_steps.append(f"Build {_join(timed)} on your roadmap first.")
    if untested:
        next_steps.append(f"Answer a few questions on {_join(untested)} so readiness can be measured.")
    if mode == "act":
        next_steps.append("Apply on the organiser's page.")

    return {
        "mode": mode,
        "fit": round(fit, 3),
        "readiness": None if readiness is None else round(readiness, 3),
        "time": {"needed_minutes": need, "free_minutes": free, "borrowed_minutes": borrowed, "fits": fits_time},
        "cycle": None if cycle is None else {k: (v.isoformat() if isinstance(v, date) else v) for k, v in cycle.items()},
        "builds": [{"skill_id": b, "name": name(b), "share": round(left[b] / total, 3) if total else 0} for b in builds] if in_goal else [],
        "skills": skills,
        "eligibility": rows,
        # not ruled out: no rule fails (a rule the student confirms themselves stays open). `eligibility_status` is the
        # three-valued AND of the rows (api/eligibility.all_of): True only when every rule is verified
        "eligible": not blocked,
        "eligibility_status": all_of(r["pass"] for r in rows),
        "stale": stale,
        "why": why,
        "reasons": reasons,
        "next": next_steps,
    }


# ---------------------------------------------------------------- the student's data


def student(db: Any, user_id: int, goal_domain: str | None, exams: list[dict[str, str]]) -> Student | None:
    """Gather what the score reads. None when the student has no goal or no academic record yet."""
    from api import engine, mastery
    from api.engine import kb
    from api.profiles import load_profile
    from api.roadmap.daycap import day_info
    from api.roadmap.enrol import enrolment

    try:
        m = mastery.mastery(db, user_id)
        profile = engine.engine_profile(db, user_id)
    except LookupError:
        return None
    today = date.fromisoformat(m["today"])
    skills = {
        x["skill_id"]: GoalSkill(
            skill_id=x["skill_id"],
            name=x["name"],
            weight=x["weight"],
            gap=x["gap"],
            levels=[t["shown_level"] for t in x["topics"]],
            minutes_left=x["minutes_left"],
        )
        for x in m["skills"]
    }

    # Free minutes per day: the day's goal minutes less what the current roadmap already placed on it
    cur = engine.current_plan(db, user_id)
    planned: dict[date, int] = {}
    for d in (cur["plan"].get("days", []) if cur else []):
        used = sum(e["minutes"] for e in d.get("entries", []) if e.get("kind") != "semester")
        planned[date.fromisoformat(d["date"])] = max(0, d["minutes"]["goal"] - used)
    enrolled = enrolment(kb(), profile, today)
    cache: dict[date, int] = {}

    def free_on(d: date) -> int:
        if d not in cache:
            cache[d] = planned[d] if d in planned else day_info(kb(), profile, d, 0, enrolled).goal
        return cache[d]

    def free(start: date, end: date) -> int:
        return sum(free_on(start + timedelta(days=i)) for i in range((end - start).days + 1))

    goal_date = date.fromisoformat(profile["goal"]["hard_date"])
    buffer = int(((cur or {}).get("plan") or {}).get("summary", {}).get("buffer_minutes") or 0)

    def spare(after: date) -> int:
        return max(0, free(after + timedelta(days=1), goal_date) - buffer) if after < goal_date else 0

    prof = load_profile(db, user_id) or {}
    record = prof.get("record") or {}
    programme = (prof.get("profile") or {}).get("programme") or {}
    return Student(
        today=today,
        goal_name=m["goal"]["name"],
        goal_domain=goal_domain,
        skills=skills,
        names=dict(kb().skills),
        year=record.get("year"),
        programme=" · ".join(filter(None, [programme.get("name"), programme.get("department_name")])),
        cgpa=record.get("cgpa"),
        active_backlogs=len(record.get("active_backlogs") or []),
        exams=exams,
        free=free,
        spare=spare,
    )
