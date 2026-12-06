"""The FORK dashboard (template/fork-react dashboard-model.js, on our data).

GET /dashboard puts together what the page shows: today's activities and their state, the next best step
and why, the learning and reflection streaks, this week's learning check, the evening check-in, and a
pattern worth asking about ("What got in the way?"). The other routes are the dashboard's actions.

Our roadmap is planned in days, not clock times, so "when" is a day here: rescheduling moves unfinished
work to the coming days with the replanner (keep everything and finish later, or keep the finish date and
trim optional work), and a plan adjustment adds a first step to an activity (a worked example, a
five-minute start) instead of moving it to another time of day.
"""

from __future__ import annotations

import secrets
from urllib.parse import quote
from datetime import date, datetime, timedelta
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, status
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from api import answers as evidence
from api import consent
from api import bank, comeback, diagnostic, engine, next_action, question_levels, resources, semester, stuck, tools
from api.db import Db
from api.engine import kb
from api.roadmap import coverage
from api.roadmap.daycap import pause
from api.roadmap.replan import replan
from api.roadmap.state import build_state, clamp_minutes
from api.routes.plan import ProposalIn, _decorate, _done_ids, apply_preview, needs_check, option_view, verified
from api.routes.practice import _attempted, _score_event
from api.security import CurrentStudent

router = APIRouter(prefix="/api/me/dashboard", tags=["dashboard"])

# The template's lists (dashboard-model.js)
REASONS = ["time", "difficulty", "planning", "energy", "external", "other"]
FRICTIONS = ["time", "difficulty", "resource", "planning", "initiation", "goal"]
MILESTONES = [3, 7, 14, 30, 60, 100]
WEEKLY_TOPICS = 4  # topics in a week's learning check
WEEKLY_QUESTIONS = 2  # questions per topic, "about 6 minutes" in all
WEEKLY_RECHECKS = 3  # mastered topics whose re-check is due, one question each, added to the week's check
OPENS_ON = 5  # Saturday (Monday is 0)


def _state(db: Db, uid: int) -> dict[str, Any]:
    row = db.execute("SELECT data FROM dashboard_state WHERE user_id = %s", (uid,)).fetchone()
    data = row["data"] if row else {}
    return {"grace": {}, "repairs": {}, "marks": {}, "ratings": {}, "adjustments": [], "dismissal": "", "celebrated": [], "shields": {}, **data}


def _save_state(db: Db, uid: int, data: dict[str, Any]) -> None:
    db.execute(
        "INSERT INTO dashboard_state (user_id, data) VALUES (%s, %s) ON CONFLICT (user_id) DO UPDATE SET data = EXCLUDED.data",
        (uid, Jsonb(data)),
    )


def _now(db: Db, uid: int) -> datetime:
    return datetime.fromisoformat(engine.engine_now(db, uid))


def _monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def _entry_id(e: dict[str, Any]) -> str:
    return e.get("block_id") or e.get("module_id") or e.get("task_id") or e.get("unit_id") or (e.get("modules") or [""])[0]


def _category(e: dict[str, Any]) -> str:
    return {"semester": "Course", "extra": "Practice test"}.get(e["kind"], "Learning")


def _goal_skills(plan: dict[str, Any]) -> set[str]:
    """The skills My Journey draws: the goal's own (routes/plan.py plan_map)."""
    variant = kb().variants.get(plan.get("variant_id", ""))
    return set(variant.skills) if variant else set()


def _route(e: dict[str, Any], goal_skills: set[str] | None = None) -> str:
    """Where the activity's work happens: a test's quiz, or a module's details on My Journey (its short check,
    the topic's quiz and hands-on tasks). A module from outside the goal (a review a course-topic score added)
    isn't drawn on My Journey, so it opens the map without picking a stop."""
    topic = e.get("topic_id")
    if e["kind"] == "extra" and topic and e.get("task_id"):
        return f"/practice/quiz/{topic}?task={quote(e['task_id'])}"
    if e["kind"] in ("goal", "one_shot") or (e["kind"] == "semester" and e.get("module_id")):
        module = (e.get("modules") or [e.get("module_id")])[0]
        if module and goal_skills is not None and topic in kb().topics and kb().topics[topic].skill_id not in goal_skills:
            return "/journey"
        if module:
            return f"/journey?module={quote(module)}"
    return ""


def _days(db: Db, uid: int, plan: dict[str, Any]) -> list[dict[str, Any]]:
    done = _done_ids(db, uid)
    blocks = semester.blocks_done(db, uid)
    return [_decorate(d, done, blocks) for d in plan["days"]]


def _needs_check(e: dict[str, Any]) -> bool:
    """A learning module (the goal's, or a course's own) is completed by passing its short check, when it has one."""
    module = e["kind"] in ("goal", "one_shot") or (e["kind"] == "semester" and bool(e.get("module_id")))
    return module and needs_check(_entry_id(e))


def _activities(day: dict[str, Any] | None, marks: dict[str, Any], today: str, checked: dict[str, Any] | None = None, goal_skills: set[str] | None = None) -> list[dict[str, Any]]:
    out = []
    for e in (day or {}).get("entries", []):
        ident = _entry_id(e)
        mark = marks.get(ident)
        mark = mark["outcome"] if mark and mark.get("day") == today else None
        done = ("verified" if ident in (checked or {}) else "done") if e["done"] else None
        out.append({
            "id": ident,
            "title": e["title"] + (f" · part {e['part']}" if e.get("part") else ""),
            "minutes": e["minutes"],
            "kind": e["kind"],
            "category": _category(e),
            "class": e.get("class"),
            "topic_id": e.get("topic_id"),
            "route": _route(e, goal_skills),
            # learning modules are completed by passing a short check (routes/plan.py), tests by taking them
            "check": _needs_check(e),
            "status": done or mark or "upcoming",
            # a course's study block with no module behind it: ticked done here, and can be reopened
            **({"block": True} if e.get("block_id") else {}),
            # a course's own module: done like a goal module (docs/roadmap/semester-and-roadmap.md)
            **({"course": e.get("course"), "course_id": e["course_id"]} if e["kind"] == "semester" and e.get("module_id") else {}),
        })
    return out


def _with_course(profile: dict[str, Any], today: date, *lists: list[dict[str, Any]]) -> None:
    """A course's module on Today: the exams it is due before, the date, and the half of the term it can move to
    (tools.move_course_module), from the same bookings the roadmap was built with (roadmap/coverage.py)."""
    acts = [a for acts in lists for a in acts if a.get("course_id")]
    if not acts:
        return
    booked = coverage.bookings(kb(), profile, today)
    terms = {w.term_id: w for w in coverage.windows(kb(), profile, today)}
    for a in acts:
        b = next((x for x in booked.get(a["id"], []) if x.course_id == a["course_id"]), None)
        if b is None:
            continue
        w = terms[b.term_id]
        a["due"] = b.due.isoformat()
        a["exams"] = "mid-sem" if b.due < w.midsem[0] else "end-sem"
        a["move_to"] = coverage.move_to(b, w, today)


def _with_resources(acts: list[dict[str, Any]], settings: dict[str, Any]) -> list[dict[str, Any]]:
    """Each learning module's resources, the student's formats first (api/resources.py). Nothing is left out."""
    picks = settings.get("learning_formats") or []
    avoid = (settings.get("preference_notes") or {}).get("avoid") or []
    for a in acts:
        if a["id"] in kb().modules:
            a["resources"] = resources.for_module(a["id"], picks, avoid, resources.domain_of(settings))
    return acts


def _learning_days(db: Db, uid: int, today: date) -> set[str]:
    """Days with learning on record: finished work, a scored quiz or check, a weekly check topic."""
    rows = db.execute(
        "SELECT DISTINCT at::date AS d FROM learner_events WHERE user_id = %s AND type IN ('finished', 'score') "
        "UNION SELECT DISTINCT at::date FROM weekly_checks WHERE user_id = %s "
        "UNION SELECT DISTINCT finished_at::date FROM assessment_sets WHERE user_id = %s AND finished_at IS NOT NULL",
        (uid, uid, uid),
    ).fetchall()
    return {r["d"].isoformat() for r in rows if r["d"] <= today}


def _streak(db: Db, uid: int, today: date, data: dict[str, Any], reflected: set[str]) -> dict[str, Any]:
    """dashboard-model.js streak(): learning and reflection runs, this week's days, grace day and repair."""
    t = today.isoformat()
    learning = _learning_days(db, uid, today)
    # a Streak Shield (api/rewards.py, bought with EXP) covers a missed day the way a repair does
    protected = {**{d: "shield" for d in data.get("shields") or {}}, **{d: "grace" for d in data["grace"].values()}, **{d: "repair" for d in data["repairs"].values()}}
    active = lambda k: k in learning or k in protected  # noqa: E731
    day = lambda k, n: (date.fromisoformat(k) + timedelta(days=n)).isoformat()  # noqa: E731

    def count(days: set[str], covered=lambda k: False) -> int:
        # a grace day or a repaired day keeps the run going and counts as one of its days: saving a
        # streak should show the day it saved (the template's count skipped it, so a repair looked unused)
        k = t if t in days else day(t, -1)
        n = 0
        while k in days or covered(k):
            n += 1
            k = day(k, -1)
        return n

    week = [(_monday(today) + timedelta(days=i)).isoformat() for i in range(7)]
    missed = [
        k
        for k in (day(t, -i - 1) for i in range(7))
        if not active(k) and active(day(k, -1)) and (k == day(t, -1) or any(day(k, i + 1) in learning for i in range(7)))
    ]
    month = t[:7]
    return {
        "learning": count(learning, lambda k: k in protected),
        "reflection": count(reflected),
        "days": [
            {"key": k, "state": "learned" if k in learning else protected.get(k) or ("today" if k == t else "future" if k > t else "empty"), "reflected": k in reflected}
            for k in week
        ],
        "grace": {"period": week[0], "used": data["grace"].get(week[0]), "eligible": next((k for k in missed if k in week), None)},
        "repair": {"period": month, "used": data["repairs"].get(month), "eligible": missed[0] if missed else None},
        "learned_today": t in learning,
    }


def _week_topics(days: list[dict[str, Any]], monday: date) -> list[str]:
    """This week's goal topics that have quiz questions: what the weekly check asks about. When the week
    has none (a break, a course-only week), the next goal topics on the roadmap."""
    end = (monday + timedelta(days=6)).isoformat()
    picked: list[str] = []
    for d in days:
        if d["date"] < monday.isoformat():
            continue
        if d["date"] > end and len(picked) >= 2:
            break
        for e in d["entries"]:
            topic = e.get("topic_id")
            if e["kind"] != "semester" and topic and topic not in picked and bank.topic_questions(topic, "mcq"):
                picked.append(topic)
        if len(picked) >= WEEKLY_TOPICS:
            break
    return picked[:WEEKLY_TOPICS]


def _rechecks_due(db: Db, uid: int, today: date) -> list[str]:
    """Mastered topics whose re-check has fallen due (7, 14 or 28 days after the last successful check) and
    that still have a question the student has not met. Longest overdue first."""
    try:
        state = build_state(kb(), engine.engine_profile(db, uid), engine.events(db, uid))
    except LookupError:
        return []
    met = evidence.met(db, uid)
    due = [ts for ts in state.topics.values() if ts.needs_refresh(today) and any(q.id not in met for q in bank.topic_questions(ts.topic_id, "mcq"))]
    return [ts.topic_id for ts in sorted(due, key=lambda ts: (ts.due, ts.topic_id))]


def _assessment(db: Db, uid: int, days: list[dict[str, Any]], today: date, data: dict[str, Any], goal: str) -> dict[str, Any]:
    monday = _monday(today)
    rows = db.execute("SELECT * FROM weekly_checks WHERE user_id = %s AND monday >= %s ORDER BY at", (uid, monday - timedelta(days=7))).fetchall()
    this = {r["topic_id"]: r for r in rows if r["monday"] == monday}
    last = {r["topic_id"]: r for r in rows if r["monday"] < monday}
    # re-checks ride along with the week's check, beside its own topics: one question on each mastered topic
    # that is due. The ones already answered this week stay in the list.
    rechecked = [t for t, r in this.items() if any(a.get("recheck") for a in r["answers"])]
    checked = [t for t in this if t not in rechecked]
    ids = list(dict.fromkeys([*checked, *_week_topics(days, monday)]))[: max(WEEKLY_TOPICS, len(checked))]
    due = [t for t in _rechecks_due(db, uid, today) if t not in ids and t not in rechecked]
    rechecks = [*rechecked, *due[: max(0, WEEKLY_RECHECKS - len(rechecked))]]
    topics = []
    for tid in [*ids, *rechecks]:
        r = this.get(tid)
        p = last.get(tid)
        topics.append({
            "id": tid,
            "name": kb().topics[tid].name if tid in kb().topics else tid,
            "route": f"/practice/quiz/{quote(tid)}?purpose=weekly",
            "recheck": tid in rechecks,
            "result": {"correct": r["correct"], "total": r["total"], "answers": r["answers"], "at": r["at"].isoformat()} if r else None,
            "previous": {"correct": p["correct"], "total": p["total"]} if p else None,
        })
    open_ = next((t["id"] for t in topics if not t["result"]), None)
    return {
        "monday": monday.isoformat(),
        "track": goal,
        "topics": topics,
        "open": open_,
        "done": sum(1 for t in topics if t["result"]),
        # the week's check is a test of the week: it opens on Saturday (the demo clock's date)
        "opens": (monday + timedelta(days=OPENS_ON)).isoformat(),
        "unlocked": today.weekday() >= OPENS_ON,
        "last_week": {"checked": len(last), "total": len(last) and max(len(last), WEEKLY_TOPICS)},
    }


def _evidence(a: dict[str, Any], module: dict[str, Any], gap: dict[str, Any] | None, note: str | None, state: Any, goal: str) -> list[dict[str, str]]:
    """The two strongest pieces of evidence behind a recommendation, each with where it came from and where the
    student can see or correct it (strategy B4, handoff F-010 and UX-11). Fresh evidence first, then the topic's
    counted answers or course grade, then the goal profile."""
    out: list[dict[str, str]] = []
    if gap:
        r = gap["result"]
        out.append({"text": f"{r['correct']} of {r['total']} right on {gap['name']} in this week's check", "source": "Weekly learning check", "href": "/mastery"})
    if note == "difficulty":
        out.append({"text": "You said this activity felt difficult", "source": "Your evening check-in", "href": "/"})
    topic = a.get("topic_id")
    if state is not None and topic:
        ts = state.topics.get(topic)
        grade = ts is not None and ts.status == "provisional" and ts.basis == "grade"
        if ts is None:
            out.append({"text": "Not tested yet: the plan starts from the beginning of this topic", "source": "Skill check", "href": "/skill-check"})
        else:
            # "See or correct" opens the fact on What Kibo knows, where its answers and their sources are listed
            out.append({"text": state.why(topic), "source": "Your course record" if grade else "Your counted answers", "href": f"/profile/knows#topic-{topic}"})
    if a.get("class") in ("MUST", "SHOULD") and a.get("kind") != "semester":
        w = module.get("weight")
        weight = f", weight {w:.2f}" if isinstance(w, (int, float)) else ""
        out.append({"text": f"{a['class']} for {goal}{weight}", "source": "Your goal's skill profile", "href": "/profile/knows#goal-goal"})
    return out[:2]


def _days_to_exam(today: date) -> int | None:
    """Days until the next mid- or end-semester exam starts (the academic calendar), or None."""
    ahead = [(span[0] - today).days for term in kb().terms for span in (term.midsem, term.endsem) if span[0] >= today]
    return min(ahead) if ahead else None


def _topic_gain(state: Any, topic: str | None) -> float:
    """m for a topic: what is left to learn there (api/next_action.py)."""
    if state is None or not topic:
        return next_action.NEUTRAL
    ts = state.topics.get(topic)
    return next_action.gain(ts.estimate if ts is not None else None, ts is not None and ts.status == "stuck")


def _topic_weight(plan: dict[str, Any], topic: str | None) -> float | None:
    ws = [m.get("weight") for mid, m in plan.get("modules", {}).items() if mid in kb().modules and kb().modules[mid].topic_id == topic]
    ws = [w for w in ws if isinstance(w, (int, float))]
    return max(ws) if ws else None


def _activity_view(a: dict[str, Any], plan: dict[str, Any], gaps: list[dict[str, Any]], data: dict[str, Any], state: Any, goal: str, escalations: dict[str, Any]) -> dict[str, Any]:
    """The recommendation card for one of today's activities: the why lines and the evidence (B4)."""
    module = plan.get("modules", {}).get(a["id"]) or {}
    gap = next((g for g in gaps if g["id"] == a["topic_id"]), None)
    note = next((r["reasons"].get(a["id"]) for r in data.get("_recent_checkins", []) if a["id"] in r["reasons"]), None)
    reason = (
        "You already started this activity. Picking up here preserves your progress." if a["status"] == "partial"
        else f"Your weekly check showed that {gap['name']} could use another example." if gap
        else f"It’s a must-have for your goal{': ' + module['reason'] if module.get('reason') else ''}." if a["class"] == "MUST"
        else module.get("reason") and f"It’s on your roadmap because of {module['reason']}."
        or "This activity is on today’s plan."
    )
    why = [reason, f"It fits in the {a['minutes']} minutes your plan sets aside for it today."]
    esc = escalations.get(a.get("topic_id") or "")
    if esc:
        # a method that measurably did not help is never offered again (B12)
        why.append(esc["text"])
    elif note == "difficulty":
        why.append("You said this activity felt difficult. Try the worked example first.")
    return {"title": a["title"], "minutes": a["minutes"], "task": a["id"], "why": why, "evidence": _evidence(a, module, gap, note, state, goal), "timing": "Planned for today", "description": "", "route": a["route"]}


def _recommendation(
    activities: list[dict[str, Any]],
    days: list[dict[str, Any]],
    today: date,
    assessment: dict[str, Any],
    plan: dict[str, Any],
    data: dict[str, Any],
    state: Any = None,
    goal: str = "your goal",
    escalations: dict[str, Any] | None = None,
    skill_check_done: bool = True,
) -> dict[str, Any] | None:
    """The next best step (strategy B9): every open candidate scored with one utility (api/next_action.py), the
    best shown with its band. MEDIUM adds the runner-up to compare; LOW offers a short diagnostic instead.
    Candidates: today's open activities (of the goal work not yet started, only the first in the plan's order), a
    review of each gap in this week's check, and the next roadmap step after
    today. `_log` carries the scored candidate set for dashboard_state (the route stores it)."""
    escalations = escalations or {}
    gaps = [t for t in assessment["topics"] if t["result"] and t["result"]["correct"] < t["result"]["total"]]
    to_exam = _days_to_exam(today)
    cands: list[next_action.Candidate] = []
    first_goal = True
    for a in activities:
        if a["status"] not in ("upcoming", "partial"):
            continue  # gate: only open work
        partial = a["status"] == "partial"
        semester = a["kind"] == "semester"
        if not semester and not partial:
            # gate: the plan's order. Today's goal work is in study order (a later step may build on an earlier one),
            # so only the first open step competes; the score must not skip ahead because a later one is shorter
            if not first_goal:
                continue
            first_goal = False
        module = plan.get("modules", {}).get(a["id"]) or {}
        weight = module.get("weight") if module else _topic_weight(plan, a.get("topic_id"))
        d = next_action.D_PARTIAL if partial else next_action.exam_deadline(to_exam) if semester else next_action.D_TODAY
        when = "you already started it" if partial else (f"your exams start in {to_exam} days" if semester and to_exam is not None and to_exam <= next_action.EXAM_DAYS else "planned for today")
        cands.append(next_action.Candidate(
            a["id"], a["title"], a["minutes"],
            m=next_action.NEUTRAL if semester else _topic_gain(state, a.get("topic_id")),
            g=next_action.relevance(weight, a.get("class"), a["kind"]),
            d=d, partial=partial, when=when, data={"activity": a},
        ))
    today_topics = {a.get("topic_id") for a in activities if a["status"] in ("upcoming", "partial")}
    for g in gaps:
        if g["id"] in today_topics:
            continue  # today's activity on that topic already carries the gap in its why
        r = g["result"]
        cands.append(next_action.Candidate(
            f"review:{g['id']}", f"Review {g['name'].lower()}", 5,
            m=round(1 - (1 + r["correct"]) / (2 + r["total"]), 4),
            g=next_action.relevance(_topic_weight(plan, g["id"]), None),
            d=next_action.D_GAP, when="from this week’s check", data={"gap": g},
        ))
    t = today.isoformat()
    later = next(((d, e) for d in days if d["date"] > t for e in d["entries"] if e["kind"] != "semester" and not e["done"]), None)
    if later:
        d, e = later
        module = plan.get("modules", {}).get(_entry_id(e)) or {}
        cands.append(next_action.Candidate(
            f"later:{_entry_id(e)}", e["title"], e["minutes"],
            m=_topic_gain(state, e.get("topic_id")),
            g=next_action.relevance(module.get("weight"), e.get("class"), e["kind"]),
            d=next_action.D_LATER, when=f"planned for {date.fromisoformat(d['date']).strftime('%A %-d %b')}", data={"day": d, "entry": e},
        ))
    picked = next_action.decide(cands)
    if picked is None:
        return None

    def view(c: next_action.Candidate) -> dict[str, Any]:
        if "activity" in c.data:
            return _activity_view(c.data["activity"], plan, gaps, data, state, goal, escalations)
        if "gap" in c.data:
            g = c.data["gap"]
            return {"title": c.title, "minutes": 5, "review_topic": g["id"], "timing": "Learn when you have a moment",
                    "why": [f"Your weekly answers showed that {g['name']} could use another example."], "description": "Work through one example from your weekly learning check."}
        d, e = c.data["day"], c.data["entry"]
        when = date.fromisoformat(d["date"]).strftime("%A %-d %b")
        return {"title": e["title"], "minutes": e["minutes"], "route": _route(e, _goal_skills(plan)), "timing": "Learn when you have a moment",
                "why": [f"It’s the next step on your roadmap, planned for {when}.", "Starting early leaves room later in the week."], "description": ""}

    top: next_action.Candidate = picked["top"]
    out = view(top)
    out |= {"utility": top.u, "band": picked["band"], "factors": picked["factors"]}
    if picked["second"] is not None:
        s = picked["second"]
        out["alternative"] = {**{k: v for k, v in view(s).items() if k in ("title", "minutes", "task", "review_topic", "route", "timing")}, "utility": s.u, "why": view(s)["why"][0]}
    if picked["diagnostic"]:
        topic = (top.data.get("activity") or {}).get("topic_id") or (top.data.get("gap") or {}).get("id") or (top.data.get("entry") or {}).get("topic_id")
        if not skill_check_done:
            out["diagnostic"] = {"title": "Take the skill check", "route": "/skill-check", "text": "None of today’s options stands out. A short skill check shows Kibo where to start."}
        elif topic and bank.topic_questions(topic, "mcq"):
            name = kb().topics[topic].name if topic in kb().topics else topic
            out["diagnostic"] = {"title": f"A 3-question check on {name}", "route": f"/practice/quiz/{quote(topic)}?purpose=daily&count=3", "text": "None of today’s options stands out. Three quick questions show whether this is worth your time now."}
        else:
            out["diagnostic"] = {"title": "Take the skill check", "route": "/skill-check", "text": "None of today’s options stands out. A short skill check shows Kibo where to focus."}
    out["_log"] = {"chosen": top.id, "band": picked["band"], "u": top.u, "candidates": picked["candidates"]}
    return out


NEXT_LOG_CAP = 50  # recommendations kept in dashboard_state.next_action_log, newest last


def _log_recommendation(db: Db, uid: int, today: date, data: dict[str, Any], log: dict[str, Any] | None) -> None:
    """Keep the scored candidate set behind each recommendation, so the weights can be fitted later (EXPERIMENT-10).
    A page view that shows the same set as the last entry adds nothing. Written as one key, so it never overwrites
    another writer's part of dashboard_state."""
    if not log:
        return
    entries = list(data.get("next_action_log") or [])
    entry = {"day": today.isoformat(), "at": engine.engine_now(db, uid), "weights": [next_action.W_M, next_action.W_G, next_action.W_D, next_action.W_C], **log}
    if entries and {k: v for k, v in entries[-1].items() if k != "at"} == {k: v for k, v in entry.items() if k != "at"}:
        return
    _patch_state(db, uid, "next_action_log", [*entries, entry][-NEXT_LOG_CAP:])


def _patch_state(db: Db, uid: int, key: str, value: Any) -> None:
    """Set one top-level key of dashboard_state without rewriting the rest."""
    db.execute(
        "INSERT INTO dashboard_state (user_id, data) VALUES (%s, jsonb_build_object(%s::text, %s::jsonb)) "
        "ON CONFLICT (user_id) DO UPDATE SET data = dashboard_state.data || jsonb_build_object(%s::text, %s::jsonb)",
        (uid, key, Jsonb(value), key, Jsonb(value)),
    )


def _pattern(db: Db, uid: int, today: date, data: dict[str, Any], assessment: dict[str, Any], days: list[dict[str, Any]], checkins: list[dict[str, Any]]) -> dict[str, Any] | None:
    """dashboard-model.js detected(): two or more recent signals of one kind, an unfinished weekly check,
    or several planned activities left unfinished."""
    recent = (today - timedelta(days=14)).isoformat()
    signals: list[tuple[str, str, str]] = []  # kind, at, entry id
    for c in checkins:
        if c["day"].isoformat() >= recent:
            for ident, kind in c["reasons"].items():
                if kind in ("time", "energy", "difficulty", "planning"):
                    signals.append(("time" if kind == "energy" else kind, c["at"].isoformat(), ident))
    for ident, r in data["ratings"].items():
        if r.get("rating") == "improve" and r.get("reason") and r.get("at", "") >= recent:
            signals.append((r["reason"], r["at"], ident))
    for t in assessment["topics"]:
        r = t["result"]
        if r and r["correct"] < r["total"]:
            signals.append(("difficulty", r["at"], t["id"]))
    labels = {"time": "when time was tight", "difficulty": "where a concept needed more practice", "resource": "where the format didn’t work",
              "planning": "where activities took longer than planned", "initiation": "when getting started was difficult", "goal": "where activities felt unrelated to your goal"}
    best = max(FRICTIONS, key=lambda k: (sum(1 for s in signals if s[0] == k), max((s[1] for s in signals if s[0] == k), default="")))
    hits = sorted((s for s in signals if s[0] == best), key=lambda s: s[1], reverse=True)
    if len(hits) >= 2:
        return {"kind": best, "signature": f"{best}/{hits[0][1]}/{len(hits)}", "task": hits[0][2], "text": f"There were {len(hits)} recent signals {labels[best]}. Does that match your experience?"}
    lw = assessment["last_week"]
    if assessment["open"] and 0 < lw["checked"] < lw["total"]:
        return {"weekly": True, "kind": "time", "signature": f"weekly/{assessment['monday']}/{lw['checked']}",
                "text": f"You checked {lw['checked']} of {lw['total']} topics last week. What would make this week’s check easier to finish?"}
    t = today.isoformat()
    past = [e for d in days if recent <= d["date"] < t for e in d["entries"] if e["kind"] != "semester" and e["minutes"] >= 25]
    left = [e for e in past if not e["done"]]
    if len(past) >= 3 and len(left) >= 3:
        return {"kind": "time", "signature": f"missed/{len(left)}/{t}", "task": _entry_id(left[0]),
                "text": f"{len(left)} of your last {len(past)} longer sessions were left unfinished. What got in the way?"}
    return None


def _learned_topics(db: Db, uid: int, today: date, assessment: dict[str, Any]) -> list[dict[str, Any]]:
    """Topics with modules finished this week (Monday to today), with that topic's weekly check result."""
    monday = _monday(today)
    rows = db.execute(
        "SELECT payload FROM learner_events WHERE user_id = %s AND type = 'finished' AND payload ? 'module_id' AND at::date BETWEEN %s AND %s ORDER BY at",
        (uid, monday, today),
    ).fetchall()
    checks = {t["id"]: t["result"] for t in assessment["topics"] if t["result"]}
    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        m = kb().modules.get(r["payload"]["module_id"])
        if m is None:
            continue
        t = out.setdefault(m.topic_id, {"id": m.topic_id, "name": kb().topics[m.topic_id].name if m.topic_id in kb().topics else m.topic_id, "modules": [], "minutes": 0})
        if m.title not in t["modules"]:
            t["modules"].append(m.title)
            t["minutes"] += int(r["payload"].get("spent_minutes") or 0)  # only when the time was really measured
    for t in out.values():
        c = checks.get(t["id"])
        t["check"] = {"correct": c["correct"], "total": c["total"]} if c else None
    return list(out.values())


@router.get("")
def dashboard(user: CurrentStudent, db: Db) -> dict[str, Any]:
    uid = user["id"]
    cur = engine.current_plan(db, uid)
    if cur is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No roadmap yet: finish onboarding first")
    plan = cur["plan"]
    today = engine.today_for(db, uid)
    t = today.isoformat()
    tomorrow = (today + timedelta(days=1)).isoformat()
    data = _state(db, uid)
    days = _days(db, uid, plan)
    by_date = {d["date"]: d for d in days}
    consent.apply_mood_retention(db, uid, today)  # moods and notes past the retention window are blanked (B17)
    checkins = db.execute("SELECT * FROM check_ins WHERE user_id = %s AND day >= %s ORDER BY day", (uid, today - timedelta(days=60))).fetchall()
    data["_recent_checkins"] = [c for c in reversed(checkins) if c["day"].isoformat() >= (today - timedelta(days=14)).isoformat()]
    record = next((c for c in checkins if c["day"] == today), None)
    s = engine.settings_row(db, uid)
    goal = kb().variants[s["goal_variant_id"]].name if s["goal_variant_id"] in kb().variants else "your goal"
    assessment = _assessment(db, uid, days, today, data, goal)
    goal_skills = _goal_skills(plan)
    activities = _activities(by_date.get(t), data["marks"], t, verified(db, uid), goal_skills)
    # Work rescheduled today stays in today's list as "moved" (dashboard-model.js dayTasks)
    for adj in data["adjustments"]:
        if adj["kind"] == "move" and not adj.get("undone") and adj["at"][:10] == t:
            prev = db.execute("SELECT plan FROM plans WHERE user_id = %s AND version = %s", (uid, adj["from_version"])).fetchone()
            before = next((d for d in _days(db, uid, prev["plan"]) if d["date"] == t), None) if prev else None
            have = {a["id"] for a in activities}
            for a in _activities(before, data["marks"], t, verified(db, uid), goal_skills):
                if a["id"] not in have:
                    activities.append({**a, "status": a["status"] if a["status"] in ("done", "verified") else "moved"})
                    have.add(a["id"])
    pattern = _pattern(db, uid, today, data, assessment, days, checkins)
    if pattern and any(not a.get("undone") and a.get("signature") == pattern["signature"] for a in data["adjustments"]):
        pattern = None
    if pattern and pattern["signature"] != data["dismissal"] and (data.get("pattern_shown") or {}).get("day") != t:
        # the bell does not repeat a pattern the dashboard already asked about today (B13)
        _patch_state(db, uid, "pattern_shown", {"day": t, "signature": pattern["signature"], "kind": pattern["kind"]})
    try:
        escalations = stuck.escalations(db, uid, today)
    except Exception:  # noqa: BLE001 - a measurement must never take the dashboard down
        escalations = {}
    skill = _skill_check(db, uid)
    profile = engine.engine_profile(db, uid)
    rec = _recommendation(activities, days, today, assessment, plan, data, build_state(kb(), profile, engine.events(db, uid)), goal, escalations, skill["status"] == "done")
    paused = pause(kb(), profile, today)
    if rec is not None:
        _log_recommendation(db, uid, today, data, rec.pop("_log", None))
    missed = sum(1 for d in days if d["date"] < t for e in d["entries"] if e["kind"] != "semester" and not e["done"])
    upcoming = _activities(by_date.get(tomorrow), {}, tomorrow, None, goal_skills)
    _with_course(profile, today, activities, upcoming)
    adjustments = [a for a in data["adjustments"] if not a.get("undone")]
    return engine.to_json({
        "today": t,
        "tomorrow": tomorrow,
        "now": engine.engine_now(db, uid),
        "goal": goal,
        "version": cur["version"],
        "summary": engine.plan_summary(plan),
        "activities": _with_resources(activities, s),
        "tomorrow_tasks": _with_resources(upcoming, s),
        # the formats the student ranks resources by (the "prefer this" control on a task writes learning_formats)
        "resource_prefs": {"learning_formats": s.get("learning_formats") or [], "formats": resources.wanted(s.get("learning_formats"))},
        "recommendation": rec,
        "escalations": [{k: e[k] for k in ("topic_id", "name", "step", "kind", "text", "href", "evidence")} for e in escalations.values()],
        "streak": _streak(db, uid, today, data, {c["day"].isoformat() for c in checkins}),
        "assessment": assessment,
        "learned_topics": _learned_topics(db, uid, today, assessment),
        "record": {"mood": record["mood"], "note": record["note"], "reasons": record["reasons"]} if record else None,
        "pattern": pattern,
        "dismissal": data["dismissal"],
        "adjustment": adjustments[-1] if adjustments else None,
        "adjustments": adjustments,
        "ratings": data["ratings"],
        "celebrated": data["celebrated"],
        "missed_count": missed,
        "skill_check": skill,
        # the exam pause (docs/roadmap/exam-pause.md) when it changes today: why the plan is empty or light, and until when
        "pause": {"kind": paused[0], "share": round(paused[1], 2), "until": paused[2].isoformat()} if paused else None,
        # a break of the student's own (a day off from Home, a trip, an illness) that today falls in
        "break_today": next(
            ({"to": b["to"], "reason": b.get("reason")} for b in profile.get("breaks") or []
             if b.get("kind") != "exam" and b["from"] <= today.isoformat() <= b["to"]),
            None,
        ),
    })


def _skill_check(db: Db, uid: int) -> dict[str, Any]:
    """Whether the skill check was taken. Skipped at onboarding ("Do this later"), it stays on offer here,
    until the student takes it or says "Not now" (`hidden`). Mastery keeps a link to it either way."""
    diag = diagnostic.load(db, uid)
    hidden = bool(_state(db, uid).get("skill_check_hidden"))
    if not diagnostic.is_current(diag) or not diag["asked"]:
        return {"status": "in_progress" if diagnostic.is_current(diag) and not diag.get("finished") and diag.get("pending") else "none", "asked": 0, "hidden": hidden}
    return {"status": "done" if diag.get("finished") else "in_progress", "asked": len(diag["asked"]), "attempt": diag.get("attempt", 1), "at": diag.get("finished_at") or diag.get("started_at"), "hidden": hidden}


@router.post("/skill-check/hide")
def hide_skill_check(user: CurrentStudent, db: Db) -> dict[str, str]:
    """"Not now" on Home's skill check card: the card goes, the check stays available from Mastery."""
    uid = user["id"]
    data = _state(db, uid)
    data.pop("_recent_checkins", None)
    data["skill_check_hidden"] = True
    _save_state(db, uid, data)
    return {"status": "saved"}


# ---------------------------------------------------------------- coming back after a break (B19, api/comeback.py)


@router.get("/comeback")
def comeback_card(user: CurrentStudent, db: Db) -> dict[str, Any]:
    """Home's "welcome back" card after ABSENCE_DAYS without activity: an optional reason and one small start."""
    return {"comeback": comeback.view(db, user["id"])}


class ComebackIn(BaseModel):
    reason: Literal["busy", "content", "navigation", "other"] | None = None  # None: "skip"
    close: bool = False


@router.post("/comeback")
def comeback_answer(body: ComebackIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    if not comeback.answer(db, user["id"], body.reason, body.close):
        raise HTTPException(status.HTTP_409_CONFLICT, "Nothing to answer: you've been active recently")
    return {"comeback": comeback.view(db, user["id"])}


# ---------------------------------------------------------------- activities


class OutcomeIn(BaseModel):
    entry_id: str
    outcome: Literal["done", "partial", "skipped", "upcoming"]
    spent_minutes: float | None = Field(default=None, ge=0, le=24 * 60)  # active minutes the client measured (B7)


def _find(db: Db, uid: int, entry_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
    cur = engine.current_plan(db, uid)
    if cur is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No roadmap yet")
    for d in _days(db, uid, cur["plan"]):
        for e in d["entries"]:
            if _entry_id(e) == entry_id:
                return d, e
    raise HTTPException(status.HTTP_404_NOT_FOUND, "This activity is no longer on your plan")


def _finish(db: Db, uid: int, e: dict[str, Any], spent_minutes: float | None = None) -> None:
    if e.get("block_id"):
        semester.mark_block(db, uid, e["block_id"], True)
        return
    # only measured active minutes (capped 1-180) are recorded: planned minutes are not a measurement
    spent = clamp_minutes(spent_minutes)
    if e.get("task_id"):
        engine.add_event(db, uid, "finished", {"task_id": e["task_id"]} | ({"spent_minutes": spent} if spent else {}), "student")
        return
    for mid in e.get("modules") or [e["module_id"]]:
        payload: dict[str, Any] = {"module_id": mid}
        if e["kind"] == "one_shot":
            payload |= {"form": "one_shot", "base_minutes": e["minutes"]}
        if spent is not None:  # once: a merged one-shot's time goes on its first module
            payload["spent_minutes"], spent = spent, None
        engine.add_event(db, uid, "finished", payload, "student")


@router.post("/outcome")
def outcome(body: OutcomeIn, user: CurrentStudent, db: Db) -> dict[str, str]:
    """Mark an activity complete, partly done or skipped, or reopen it."""
    uid = user["id"]
    _, e = _find(db, uid, body.entry_id)
    data = _state(db, uid)
    t = engine.today_for(db, uid).isoformat()
    if e["kind"] == "extra" and body.outcome in ("done", "partial"):
        # a practice test is complete when its quiz is finished (routes/practice.py), not when it's ticked
        raise HTTPException(status.HTTP_409_CONFLICT, "Take the test to complete it: it’s marked done when you finish the questions")
    if body.outcome == "done" and not e["done"] and _needs_check(e):
        raise HTTPException(status.HTTP_409_CONFLICT, "Pass the short check to complete this module")
    if body.outcome == "done":
        if not e["done"]:
            _finish(db, uid, e, body.spent_minutes)
        data["marks"].pop(body.entry_id, None)
    elif body.outcome == "upcoming":
        if e["done"]:
            if not e.get("block_id"):
                raise HTTPException(status.HTTP_409_CONFLICT, "Finished roadmap work stays finished")
            semester.mark_block(db, uid, e["block_id"], False)
        data["marks"].pop(body.entry_id, None)
    else:
        if e["done"]:
            raise HTTPException(status.HTTP_409_CONFLICT, "This activity is already complete")
        data["marks"][body.entry_id] = {"outcome": body.outcome, "day": t}
    _save_state(db, uid, data)
    return {"status": "recorded"}


class RateIn(BaseModel):
    entry_id: str
    title: str = Field(max_length=200)
    rating: Literal["helpful", "improve"]
    reason: Literal["", "time", "difficulty", "resource", "planning", "initiation", "goal"] = ""
    note: str = Field(default="", max_length=600)


@router.post("/rate")
def rate(body: RateIn, user: CurrentStudent, db: Db) -> dict[str, str]:
    uid = user["id"]
    data = _state(db, uid)
    data["ratings"][body.entry_id] = {"title": body.title, "rating": body.rating, "reason": body.reason if body.rating == "improve" else "", "note": body.note.strip(), "at": engine.engine_now(db, uid)}
    _save_state(db, uid, data)
    return {"status": "saved"}


# ---------------------------------------------------------------- check-in and streak


class CheckInIn(BaseModel):
    mood: int | None = Field(default=None, ge=0, le=4)
    note: str = Field(default="", max_length=600)
    reasons: dict[str, Literal["time", "difficulty", "planning", "energy", "external", "other"]] = {}


@router.post("/checkin")
def check_in(body: CheckInIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    """The evening check-in. "Did it elsewhere" counts the activity as complete."""
    uid = user["id"]
    today = engine.today_for(db, uid)
    if db.execute("SELECT 1 FROM check_ins WHERE user_id = %s AND day = %s", (uid, today)).fetchone():
        raise HTTPException(status.HTTP_409_CONFLICT, "Today’s check-in is already saved")
    cur = engine.current_plan(db, uid)
    day = next((d for d in _days(db, uid, cur["plan"]) if d["date"] == today.isoformat()), None) if cur else None
    entries = {_entry_id(e): e for e in (day or {}).get("entries", [])}
    reasons = {k: v for k, v in body.reasons.items() if k in entries and not entries[k]["done"]}
    # "Did it elsewhere" completes an activity, except a practice test: that needs its questions answered
    elsewhere = [k for k, why in reasons.items() if why == "external" and entries[k]["kind"] != "extra" and not _needs_check(entries[k])]
    for ident in elsewhere:
        _finish(db, uid, entries[ident])
    done = sum(1 for e in entries.values() if e["done"]) + len(elsewhere)
    # with the mood scope off, how the day felt is not taken in at all (F-082); what was done still is
    keep_mood = consent.allowed(db, uid, "mood")
    db.execute(
        "INSERT INTO check_ins (user_id, day, mood, note, reasons, done, total, at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
        (uid, today, body.mood if keep_mood else None, body.note.strip() if keep_mood else "", Jsonb(reasons), done, len(entries), engine.engine_now(db, uid)),
    )
    consent.apply_mood_retention(db, uid, today)
    return {"status": "saved", "completed_elsewhere": len(elsewhere)}


class StreakIn(BaseModel):
    kind: Literal["grace", "repair"]


@router.post("/streak")
def protect_streak(body: StreakIn, user: CurrentStudent, db: Db) -> dict[str, str]:
    """A grace day (one a calendar week) or a streak repair (one a month, within the last 7 days)."""
    uid = user["id"]
    today = engine.today_for(db, uid)
    data = _state(db, uid)
    reflected = {r["day"].isoformat() for r in db.execute("SELECT day FROM check_ins WHERE user_id = %s", (uid,)).fetchall()}
    item = _streak(db, uid, today, data, reflected)[body.kind]
    if not item["eligible"] or item["used"]:
        raise HTTPException(status.HTTP_409_CONFLICT, "Not available right now")
    field = "grace" if body.kind == "grace" else "repairs"
    data[field][item["period"]] = item["eligible"]
    _save_state(db, uid, data)
    return {"status": "saved"}


class CelebratedIn(BaseModel):
    count: int


@router.post("/celebrated")
def celebrated(body: CelebratedIn, user: CurrentStudent, db: Db) -> dict[str, str]:
    uid = user["id"]
    data = _state(db, uid)
    if body.count in MILESTONES and body.count not in data["celebrated"]:
        data["celebrated"].append(body.count)
        _save_state(db, uid, data)
    return {"status": "saved"}


# ---------------------------------------------------------------- weekly learning check


def _topic(topic_id: str) -> list[bank.Question]:
    pool = bank.topic_questions(topic_id, "mcq")
    if not pool:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No questions for this topic yet")
    return pool


def _weekly_open(db: Db, uid: int) -> None:
    if engine.today_for(db, uid).weekday() < OPENS_ON:
        raise HTTPException(status.HTTP_409_CONFLICT, "This week’s check opens on Saturday")


@router.get("/weekly/{topic_id}")
def weekly_questions(topic_id: str, user: CurrentStudent, db: Db) -> dict[str, Any]:
    """This topic's questions for the weekly check: ones never met first (only those count), then ones
    answered wrong. A topic that is only here for its re-check gets one question."""
    uid = user["id"]
    _weekly_open(db, uid)
    done = _attempted(db, uid)
    met = evidence.met(db, uid)
    recheck = _is_recheck(db, uid, topic_id)
    # a re-check asks the hardest new question the topic has; the week's topic, the level of the module the
    # student is on (api/question_levels.py)
    try:
        finished = build_state(kb(), engine.engine_profile(db, uid), engine.events(db, uid)).finished_at
    except LookupError:  # no goal yet
        finished = {}
    levels = (3, 3) if recheck else question_levels.topic_band(topic_id, finished)
    wrong = {qid for qid, a in done.items() if not a.get("correct")}
    count = 1 if recheck else WEEKLY_QUESTIONS
    picked = question_levels.pick(_topic(topic_id), count, levels=levels, met=met, wrong=wrong, seed=f"{uid}:{topic_id}:weekly:{_monday(engine.today_for(db, uid))}")
    return {"topic_id": topic_id, "recheck": recheck, "questions": [bank.public(q) for q in picked]}


def _is_recheck(db: Db, uid: int, topic_id: str) -> bool:
    """Is this topic in the week's check only because its re-check is due?"""
    cur = engine.current_plan(db, uid)
    today = engine.today_for(db, uid)
    week = _week_topics(_days(db, uid, cur["plan"]), _monday(today)) if cur else []
    return topic_id not in week and topic_id in _rechecks_due(db, uid, today)


class Answer(BaseModel):
    question_id: str
    option_id: str
    response_ms: int | None = Field(default=None, ge=0)  # from the question shown to this answer (B11)


class WeeklyIn(BaseModel):
    answers: list[Answer] = Field(min_length=1, max_length=5)


@router.post("/weekly/{topic_id}")
def weekly_answer(topic_id: str, body: WeeklyIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    """Grade one topic of this week's check. Each answer is practice evidence, and the topic's score
    reaches the roadmap like any quiz."""
    uid = user["id"]
    _weekly_open(db, uid)
    monday = _monday(engine.today_for(db, uid))
    if db.execute("SELECT 1 FROM weekly_checks WHERE user_id = %s AND monday = %s AND topic_id = %s", (uid, monday, topic_id)).fetchone():
        raise HTTPException(status.HTTP_409_CONFLICT, "This topic is already checked this week")
    pool = {q.id: q for q in _topic(topic_id)}
    recheck = _is_recheck(db, uid, topic_id)
    answers = []
    for a in body.answers:
        q = pool.get(a.question_id)
        if q is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Not a question of this topic")
        graded = evidence.save_mcq(db, uid, q, a.option_id, "practice", engine.engine_now(db, uid), a.response_ms)
        public = bank.public(q)
        answers.append({
            "question_id": q.id,
            "prompt": public["statement_md"] or q.title,
            "options": public["options"],
            "chosen": a.option_id,
            "answer": graded["correct_option_id"],
            "correct": graded["correct"],
            "why": graded["explanation"] or "",
            "counted": graded["counted"],
            **({"recheck": True} if recheck else {}),
        })
    correct = sum(1 for a in answers if a["correct"])
    _score_event(db, uid, topic_id, correct / len(answers), "re-check" if recheck else "weekly check")
    db.execute(
        "INSERT INTO weekly_checks (user_id, monday, topic_id, correct, total, answers, at) VALUES (%s, %s, %s, %s, %s, %s, %s)",
        (uid, monday, topic_id, correct, len(answers), Jsonb(answers), engine.engine_now(db, uid)),
    )
    return {"correct": correct, "total": len(answers), "answers": answers}



@router.get("/example/{topic_id}")
def worked_example(topic_id: str, user: CurrentStudent, db: Db) -> dict[str, Any]:
    """A worked example for a topic: a question with its answer and explanation. It prefers a question the
    student has already answered, so no fresh question is used up: one shown here with its answer never counts
    as evidence afterwards (it is remembered in dashboard_state.examples)."""
    uid = user["id"]
    shown = evidence.examples(db, uid)
    met = evidence.met(db, uid)
    pool = sorted(_topic(topic_id), key=lambda q: (q.id not in shown, q.id not in met, not q.explanation, q.id))
    q = pool[0]
    now = engine.engine_now(db, uid)
    evidence.note_example(db, uid, q.id, now)
    evidence.note_method(db, uid, topic_id, now)  # another way in: it is what moves a stuck topic on
    public = bank.public(q)
    name = kb().topics[topic_id].name if topic_id in kb().topics else topic_id
    return {"topic_id": topic_id, "name": name, "prompt": public["statement_md"] or q.title, "answer": next((o["text"] for o in public["options"] if o["id"] == q.answer), ""), "why": q.explanation or ""}



# ---------------------------------------------------------------- rescheduling and plan adjustments


def _load(plan: dict[str, Any], start: date, n: int = 7) -> dict[str, int]:
    """Minutes of planned roadmap work per day (course self-study included)."""
    keys = {(start + timedelta(days=i)).isoformat() for i in range(n)}
    return {d["date"]: sum(e["minutes"] for e in d["entries"]) for d in plan["days"] if d["date"] in keys}


RESCHEDULE_LABEL = {"shift": "Rescheduled unfinished work: kept everything", "compress": "Rescheduled unfinished work: kept the finish date"}


def _changes(plan: dict[str, Any]) -> list[dict[str, Any]]:
    return [{"title": ch["title"], "change": ch["change"], "reason": ch["reason"]} for ch in plan.get("changes", [])[:12]]


@router.post("/reschedule/preview")
def reschedule_preview(user: CurrentStudent, db: Db) -> dict[str, Any]:
    """Move unfinished work (today's and anything missed) into the coming days: keep everything and finish
    later, or keep the finish date and trim optional work. Each option is stored as a proposal (checked by the
    verifier, bound to this roadmap version); nothing changes until the student confirms one with POST /reschedule."""
    uid = user["id"]
    cur = engine.current_plan(db, uid)
    if cur is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No roadmap yet")
    tomorrow = engine.today_for(db, uid) + timedelta(days=1)
    opts = replan(kb(), engine.engine_profile(db, uid), engine.events(db, uid), tomorrow, cur["plan"])
    today = tomorrow - timedelta(days=1)
    before = _load(cur["plan"], today)
    tools.supersede(db, uid, ["reschedule"])
    out: dict[str, Any] = {"first": tomorrow.isoformat(), "options": []}
    for key in ("shift", "compress"):
        c = opts[key]
        extra = {"option": key, "finish_date": c["finish_date"], "shortened": c.get("shortened", 0), "dropped": c.get("dropped", 0)}
        stored = tools.store_proposal(db, uid, cur, {"tool": "reschedule", "args": {"option": key}, "overrides": {"mode": "compress"} if key == "compress" else {}}, RESCHEDULE_LABEL[key], c["plan"], extra)
        rejected = c["offered"] and stored["status"] != "pending"  # the verifier said no
        after = _load(c["plan"], today)
        out["options"].append({
            "id": key,
            **option_view(stored),
            "offered": c["offered"] and not rejected,
            "why_not": stored["note"] if rejected else c["why_not"],
            "finish_date": c["finish_date"],
            "keeps_previous_finish_date": c.get("keeps_previous_finish_date", False),
            "shortened": c.get("shortened", 0),
            "dropped": c.get("dropped", 0),
            "load": [{"date": (today + timedelta(days=i)).isoformat(), "before": before.get((today + timedelta(days=i)).isoformat(), 0), "after": after.get((today + timedelta(days=i)).isoformat(), 0)} for i in range(7)],
            "changes": _changes(c["plan"]),
        })
    offered = {o["id"] for o in out["options"] if o["offered"]}
    out["recommended"] = "shift" if "shift" in offered else "compress" if "compress" in offered else None
    out["previous_finish"] = cur["plan"]["summary"].get("finish_date")
    return engine.to_json(out)


@router.post("/reschedule")
def reschedule(body: ProposalIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    """Apply the option the student saw (its proposal id). Recorded as an adjustment, so it can be undone."""
    uid = user["id"]
    mode_before = engine.settings_row(db, uid)["mode"]
    applied = apply_preview(db, uid, body.proposal_id, {"reschedule"})
    extra = applied["preview"].get("extra") or {}
    option, finish = extra.get("option"), extra.get("finish_date")
    summary = ("Moved unfinished work to the coming days" + (f" · finish on {date.fromisoformat(finish).strftime('%-d %b')}" if finish else "") + ".") if option == "shift" else (
        f"Kept the finish date: {extra.get('shortened', 0)} optional modules shortened, {extra.get('dropped', 0)} dropped.")
    record = {
        "id": secrets.token_hex(6),
        "kind": "move",
        "summary": summary,
        "at": engine.engine_now(db, uid),
        "from_version": applied["base_version"],
        "to_version": applied["version"],
        "changes": _changes(applied["preview"]["plan"]),
        **({"settings_before": {"mode": mode_before}} if applied["change"]["overrides"].get("mode", mode_before) != mode_before else {}),
    }
    data = _state(db, uid)
    data["adjustments"].append(record)
    _save_state(db, uid, data)
    return record


class FitIn(BaseModel):
    cause: Literal["time", "difficulty", "resource", "planning", "initiation", "goal"]
    entry_id: str | None = None
    signature: str = ""


APPROACH = {"time": "short-start", "planning": "estimate", "difficulty": "difficulty", "resource": "resource", "initiation": "initiation", "goal": "goal"}
FIT_SUMMARY = {
    "estimate": "Added a time estimate check to {t}.",
    "short-start": "Added a five-minute starting step to {t}.",
    "difficulty": "Added a worked-example step to {t}.",
    "resource": "Added a written walkthrough to {t}.",
    "initiation": "Added a five-minute starting step to {t}.",
    "goal": "Added a goal review to {t}.",
}


def _fit_task(db: Db, uid: int, entry_id: str | None) -> dict[str, Any] | None:
    """The activity to adjust: the one asked about, else the next unfinished one from today on."""
    cur = engine.current_plan(db, uid)
    if cur is None:
        return None
    t = engine.today_for(db, uid).isoformat()
    data = _state(db, uid)
    adapted = {a.get("entry_id") for a in data["adjustments"] if not a.get("undone") and a.get("approach")}
    candidates = [(d, e) for d in _days(db, uid, cur["plan"]) if d["date"] >= t for e in d["entries"] if not e["done"] and _entry_id(e) not in adapted]
    pick = next(((d, e) for d, e in candidates if _entry_id(e) == entry_id), None) or next(((d, e) for d, e in candidates if e["kind"] != "semester"), None)
    if pick is None:
        return None
    d, e = pick
    return {"id": _entry_id(e), "title": e["title"], "minutes": e["minutes"], "date": d["date"], "category": _category(e)}


@router.post("/fit/preview")
def fit_preview(body: FitIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    task = _fit_task(db, user["id"], body.entry_id)
    if task is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There’s no upcoming activity to adjust")
    approach = APPROACH[body.cause]
    return {"kind": body.cause, "approach": approach, "task": task, "summary": FIT_SUMMARY[approach].format(t=task["title"])}


@router.post("/fit")
def fit_apply(body: FitIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    uid = user["id"]
    preview = fit_preview(body, user, db)
    record = {
        "id": secrets.token_hex(6),
        "kind": body.cause,
        "approach": preview["approach"],
        "entry_id": preview["task"]["id"],
        "task": preview["task"],
        "summary": preview["summary"],
        "signature": body.signature,
        "at": engine.engine_now(db, uid),
    }
    data = _state(db, uid)
    data["adjustments"].append(record)
    _save_state(db, uid, data)
    return record


@router.post("/adjustments/{adjustment_id}/undo")
def undo(adjustment_id: str, user: CurrentStudent, db: Db) -> dict[str, str]:
    """Undo a plan change. A reschedule restores the roadmap it replaced, if nothing changed it since."""
    uid = user["id"]
    data = _state(db, uid)
    rec = next((a for a in data["adjustments"] if a["id"] == adjustment_id and not a.get("undone")), None)
    if rec is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This change is already undone")
    with db.transaction():
        if rec["kind"] == "move":
            # A direct restore of the roadmap the student had, not a new preview: it is allowed only while the
            # roadmap is still the one this change saved (checked under the student's lock, so nothing can slip
            # in between). The verifier is not re-run here: it judges a roadmap against today's progress, and
            # the restored one predates the work done since, so it would refuse almost every undo.
            engine.lock_student(db, uid)
            cur = engine.current_plan(db, uid)
            if cur is None or cur["version"] != rec["to_version"]:
                raise HTTPException(status.HTTP_409_CONFLICT, "Your roadmap has changed since. Review it in My Journey.")
            prev = db.execute("SELECT plan FROM plans WHERE user_id = %s AND version = %s", (uid, rec["from_version"])).fetchone()
            engine.save_plan(db, uid, prev["plan"], "Undid a reschedule")
            if rec.get("settings_before"):  # a change of daily times (Profile) puts the old times back too
                engine.update_settings(db, uid, **rec["settings_before"])
            tools.supersede(db, uid, ["reschedule", "week", "replan_missed", "update"])
        rec["undone"] = engine.engine_now(db, uid)
        _save_state(db, uid, data)
    return {"status": "undone"}


class DismissIn(BaseModel):
    signature: str = Field(max_length=200)


@router.post("/dismiss")
def dismiss(body: DismissIn, user: CurrentStudent, db: Db) -> dict[str, str]:
    uid = user["id"]
    data = _state(db, uid)
    data["dismissal"] = body.signature
    _save_state(db, uid, data)
    return {"status": "saved"}


SOURCES = {
    "practice quiz": "Practice quiz",
    "checkpoint quiz": "Test",
    "weekly check": "Weekly check",
    "re-check": "Re-check",
    "module check": "Module check",
    "practical": "Practical",
    "diagnostic": "Skill check (onboarding)",
}


@router.get("/topic/{topic_id}/history")
def topic_history(topic_id: str, user: CurrentStudent, db: Db) -> list[dict[str, Any]]:
    """Every scored quiz, test, check or practical on a topic, newest first (its `score` events)."""
    rows = db.execute(
        "SELECT payload, at FROM learner_events WHERE user_id = %s AND type = 'score' AND payload->>'topic_id' = %s ORDER BY at DESC, id DESC LIMIT 20",
        (user["id"], topic_id),
    ).fetchall()
    return [
        {
            "at": r["at"].isoformat(),
            "kind": SOURCES.get(r["payload"].get("source", ""), "Written answer" if str(r["payload"].get("source", "")).startswith("written") else "Score"),
            "score": round(100 * float(r["payload"].get("score", 0))),
        }
        for r in rows
    ]
