"""What Kibo knows: the open learner model the student can see and correct (strategy B8, handoff F-081, UX-11).

Four groups, plus the academic record, the official rules Kibo uses, and Privacy & data. Every fact carries its
value, its source, a date and a state:

- CURRENT: a valid fact.
- UNKNOWN: nothing recorded yet (no goal, a skill with no evidence, a preference never given).
- STALE: something with an expiry we can justify. A preference or a buddy-memory fact the student gave more than
  180 days ago ("may be out of date, still used"); a target date that has passed; a mastered topic whose re-check
  fell due (mastery.py's "refresh").
- CONFLICT: two sources disagree, and both are shown; nothing settles it silently. Today one rule: the student's
  own rating of a skill against its scored evidence. A rating of "on my own" or "can teach others" (3-4) on a
  skill with evidence where a topic is still learning or stuck, or the gap is 50% or more; or a rating of "not
  explored" or "just starting" (0-1) on a skill the evidence says is mastered.

Who wins (F-081): the student's explicit correction wins for preferences and memory, so those are edited here.
Scored evidence owns competence, so evidence is never edited: the student can test it again, or dispute a topic
through "I already know this" (a verification quiz proposal). The institute record wins for official facts
(grades, CGPA): read-only, an admin corrects it. The goal, target date and weekly time change the roadmap, so
editing them only makes a preview (a proposal) the student accepts or rejects on the usual card.

Official facts (strategy B16): the record and each rule set also carry their freshness (F-049: RECENT, REVIEW SOON,
REVIEW NOW or UNDATED), validity for the student's current term (VALID, BLOCK, UNKNOWN) and official status
(VERIFIED, ASSUMED, PLACEHOLDER, STALE; F-083), from api/official.py. A blocked or long-unchecked rule is STALE.

Privacy & data (strategy B17, F-082): the student's consent scopes (api/consent.py), changed only by the student's
own toggle here, and a download of everything Kibo keeps about them (GET /export).
"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel, Field

from api import answers, clock, consent, engine, lighter, mastery, official, tools
from api.db import Db
from api.engine import kb
from api.memory import review
from api.memory.base import create_store
from api.profiles import load_profile
from api.routes import onboarding
from api.security import CurrentStudent

router = APIRouter(prefix="/api/me/knows", tags=["learner model"])

STALE_AFTER_DAYS = 180
CONFIDENCE = ["Not explored", "Just starting", "With a guide", "On my own", "Can teach others"]
PREFERENCE_FIELDS = ("overall_level", "skill_confidence", "learning_formats", "practice_types", "practice_style", "preference_notes")
PLAN_FIELDS = ("goal_variant_id", "hard_date", "mode", "weekday_minutes", "include_semester", "self_rating", "screen")
# Where each answer came from, as the page names it
SOURCE_LABEL = {
    "diagnostic": "Skill check",
    "practice": "Practice",
    "weekly": "Weekly check",
    "set": "Timed set",
    "task": "Hands-on task",
    "checkpoint": "Roadmap check",
    "verify": "Verification quiz",
}


def fact(key: str, label: str, value: Any, source: str, when: str | None, state: str = "CURRENT", note: str | None = None, **extra: Any) -> dict[str, Any]:
    if value in (None, "", [], {}) and state == "CURRENT":
        state = "UNKNOWN"
    return {"key": key, "label": label, "value": value, "source": source, "date": when, "state": state, "note": note, **extra}


def stale(when: str | None, today: date) -> bool:
    """Something the student told us more than 180 days ago may be out of date (it is still used)."""
    return bool(when) and date.fromisoformat(str(when)[:10]) < today - timedelta(days=STALE_AFTER_DAYS)


def _day(value: Any) -> str | None:
    return str(value)[:10] if value else None


def _last_change(db: Db, uid: int, setting: str) -> str | None:
    """When an accepted proposal last wrote this setting (the goal, the date or the weekly time)."""
    row = db.execute(
        "SELECT max(decided_at) AS at FROM proposals WHERE user_id = %s AND status = 'accepted' AND change->'overrides' ? %s", (uid, setting)
    ).fetchone()
    return _day(row["at"]) if row else None


def _stated(settings: dict[str, Any]) -> dict[str, str]:
    """The day each preference was last saved on this page (kept beside the onboarding draft; no migration)."""
    return dict((settings["onboarding_draft"] or {}).get("stated") or {})


# ---------------------------------------------------------------- the groups


def goal_group(db: Db, uid: int, s: dict[str, Any], onboarded: str | None, today: date) -> list[dict[str, Any]]:
    variant = kb().variants.get(s["goal_variant_id"]) if s["goal_variant_id"] else None
    changed = _last_change(db, uid, "goal_variant_id")
    out = [
        fact(
            "goal", "Goal", variant.name if variant else None, "you" if not changed else "you_accepted", changed or onboarded,
            variant_id=s["goal_variant_id"], options=[{"id": v.variant_id, "name": v.name} for v in kb().variants.values()],
        )
    ]
    hard = s["hard_date"]
    changed = _last_change(db, uid, "hard_date")
    passed = hard is not None and hard <= today
    out.append(
        fact(
            "hard_date", "Target date", hard.isoformat() if hard else None, "you" if not changed else "you_accepted", changed or onboarded,
            "STALE" if passed else "CURRENT", "This date has passed. Pick a new one." if passed else None, mode=s["mode"],
        )
    )
    mins = list(s["weekday_minutes"])
    changed = _last_change(db, uid, "weekday_minutes")
    out.append(fact("weekday_minutes", "Time each week", mins if any(mins) else None, "you" if not changed else "you_accepted", changed or onboarded))
    out.append(_other_goals(db, uid, s, out[0]))
    return out


def _other_goals(db: Db, uid: int, s: dict[str, Any], primary: dict[str, Any]) -> dict[str, Any]:
    """Several goals (strategy B15): the other goals, ranked, each with its share and date, and every goal's interest
    strength (F-064). An empty list is a fact too (one goal), so it is CURRENT, not UNKNOWN."""
    from api import interest

    strength = interest.for_user(db, uid) if s["goal_variant_id"] else {"goals": [], "leader": None}
    by_goal = {g["variant_id"]: {"pi": g["pi"], "band": g["band"]} for g in strength["goals"]}
    primary["interest"] = by_goal.get(s["goal_variant_id"])
    others = [
        {**g, "name": kb().variants[g["variant_id"]].name, "interest": by_goal.get(g["variant_id"])}
        for g in sorted(s.get("goals") or [], key=lambda g: g["rank"])
        if g.get("variant_id") in kb().variants
    ]
    changed = _last_change(db, uid, "goals")
    return {
        **fact("goals", "Other goals", others, "you_accepted" if changed else "you", changed),
        "state": "CURRENT",
        "leader": strength.get("leader"),
    }


def _answer_sources(db: Db, uid: int, every: list[dict[str, Any]]) -> dict[int, str]:
    """Each answer's source. Most come from `attempts.context`; a weekly check and a timed set save theirs as
    practice or a check, so they are found by their questions and their time."""
    from api import sets  # read-only use of its window rule

    out: dict[int, str] = {}
    for row in db.execute("SELECT * FROM assessment_sets WHERE user_id = %s", (uid,)).fetchall():
        for rows in sets._in_window(db, row).values():
            for r in rows:
                out[r["id"]] = "set"
    weekly: dict[str, list[date]] = {}
    for w in db.execute("SELECT monday, answers FROM weekly_checks WHERE user_id = %s", (uid,)).fetchall():
        for a in w["answers"] or []:
            if isinstance(a, dict) and a.get("question_id"):
                weekly.setdefault(a["question_id"], []).append(w["monday"])
    for a in every:
        if a["id"] in out:
            continue
        if a["kind"] in ("practical", "written"):
            out[a["id"]] = "task"
        elif a["context"] == "practice" and any(m <= a["at"].date() < m + timedelta(days=7) for m in weekly.get(a["question_id"], [])):
            out[a["id"]] = "weekly"
        else:
            out[a["id"]] = a["context"]
    return out


def _conflict(conf: int | None, skill: dict[str, Any]) -> str | None:
    """The one CONFLICT rule (module docstring): the student's rating against the skill's scored evidence."""
    if conf is None or conf < 0 or skill["status"] == "unknown":
        return None
    states = {t["state"] for t in skill["topics"]}
    if conf >= 3 and (states & {"learning", "stuck"} or (skill["gap"] is not None and skill["gap"] >= 0.5)):
        return f"You rated yourself “{CONFIDENCE[conf].lower()}”, but your answers so far say you are still learning parts of it."
    if conf <= 1 and skill["status"] in ("mastered", "refresh"):
        return f"You rated yourself “{CONFIDENCE[conf].lower()}”, but your answers say you have mastered it."
    return None


def evidence_group(db: Db, uid: int, s: dict[str, Any]) -> list[dict[str, Any]]:
    try:
        m = mastery.mastery(db, uid)
    except LookupError:
        return []
    every = answers.all_answers(db, uid)
    sources = _answer_sources(db, uid, every)
    by_topic: dict[str, list[dict[str, Any]]] = {}
    for a in every:
        if a["counted"]:
            by_topic.setdefault(a["topic_id"], []).append(a)
    confidence = s["skill_confidence"] or {}
    out = []
    for sk in m["skills"]:
        conf = confidence.get(sk["skill_id"])
        clash = _conflict(conf, sk)
        topics = []
        for t in sk["topics"]:
            mine = by_topic.get(t["topic_id"], [])
            state = "UNKNOWN" if t["state"] == "unknown" else "STALE" if t["state"] == "refresh" else "CURRENT"
            topics.append(
                {
                    "topic_id": t["topic_id"],
                    "name": t["name"],
                    "state": state,
                    "status": t["state"],
                    "status_label": t["state_label"],
                    "reason": t["reason"],
                    "estimate": t["p"],
                    "counted": len(mine),
                    "practice": t["practice"],
                    "answers": [
                        {"source": sources.get(a["id"], a["context"]), "source_label": SOURCE_LABEL.get(sources.get(a["id"], a["context"]), "Answer"), "correct": a["correct"], "date": a["at"].date().isoformat()}
                        for a in mine[-8:]
                    ][::-1],
                    "can_practise": t["state"] not in ("mastered",),
                    "can_claim": t["state"] in ("unknown", "provisional", "learning"),
                }
            )
        out.append(
            {
                "skill_id": sk["skill_id"],
                "name": sk["name"],
                "importance": sk["importance"],
                "status": sk["status"],
                "state": "CONFLICT" if clash else "UNKNOWN" if sk["status"] == "unknown" else "STALE" if sk["status"] == "refresh" else "CURRENT",
                "self_rating": None if conf is None or conf < 0 else {"value": conf, "label": CONFIDENCE[conf]},
                "conflict": clash,
                "topics": topics,
            }
        )
    return out


def preference_group(s: dict[str, Any], onboarded: str | None, today: date) -> list[dict[str, Any]]:
    stated = _stated(s)
    out = []
    labels = {
        "overall_level": "Your level overall",
        "learning_formats": "How you like to learn",
        "practice_types": "How you like to practise",
        "practice_style": "Practice settings",
        "preference_notes": "Notes for your buddy",
        "skill_confidence": "How sure you feel, per skill",
    }
    for key in PREFERENCE_FIELDS:
        value = s[key]
        if key == "preference_notes":
            value = {k: v for k, v in (value or {}).items() if v}
        when = stated.get(key) or onboarded
        old = stale(when, today) and value not in (None, "", [], {})
        out.append(fact(key, labels[key], value, "you", when, "STALE" if old else "CURRENT", "Given more than 6 months ago. It may be out of date, and it is still used." if old else None))
    out.append(fact("buddy_voice", "How often My Buddy checks in", s.get("buddy_voice") or "normal", "you", None, link="/profile"))
    # the browser's timezone is stored with the routine for quiet hours; it is not something the student told us
    routine = {k: v for k, v in (s.get("routine") or {}).items() if k != "tz"}
    out.append(fact("routine", "Sleep hours (quiet time)", routine or None, "you" if routine else "default", None, link="/calendar"))
    return out


def memory_group(db: Db, uid: int, today: date) -> dict[str, Any]:
    store = create_store(db, uid)
    notes = review.facts(store)
    for n in notes:
        for f in n["facts"]:
            f["state"] = "STALE" if stale(f["date"], today) else "CURRENT"
    sections = review.profile(store)
    for sec in sections:
        sec["state"] = "UNKNOWN" if sec["is_default"] and sec["key"] != "autonomy" else "STALE" if stale(sec["date"], today) else "CURRENT"
    return {"notes": notes, "profile": sections}


def record_group(db: Db, uid: int) -> dict[str, Any] | None:
    p = load_profile(db, uid)
    if not p or not p.get("record"):
        return None
    rec = p["record"]
    row = db.execute("SELECT max(updated_at) AS at, bool_or(source <> 'institute') AS edited FROM student_courses WHERE student_id = %s", (uid,)).fetchone()
    when = _day(row["at"]) if row else None
    source = "admin" if row and row["edited"] else "institute"
    src = official.record_source(db, uid)
    # official facts: freshness from the last update (F-049); a record not updated for months may be missing a grade
    state = src["state"] if src["state"] == "STALE" else "CURRENT"
    note = "Not updated for over three months. If a newer grade is missing, ask your department office." if state == "STALE" else None
    extra = {"official_status": src["official_status"], "freshness": src["freshness"]}
    graded = [
        {"course_id": c["course_id"], "name": c["name"], "semester": sem["semester"], "grade": c["grade"], "status": c["status"], "source": "admin" if c["source"] == "admin" else "institute"}
        for sem in rec["semesters"]
        for c in sem["courses"]
        if c["grade"]
    ]
    return {
        "facts": [
            fact("cgpa", "CGPA", rec["cgpa"], source, when, state, note, **extra),
            fact("credits", "Credits earned", rec["credits_earned"], source, when, state, note, **extra),
            {**fact("backlogs", "Active backlogs", [b["name"] for b in rec["active_backlogs"]], source, when, state, note, **extra), "state": state},  # none is a fact
        ],
        "courses": graded,
    }


def _rule_value(key: str, prog: str | None, prof: dict[str, Any] | None) -> str:
    """A short plain-English summary of what the rule on file says."""
    k = kb()
    if key == "calendar":
        return f"{len(k.terms)} terms, {k.terms[0].teaching_start.isoformat()} to {k.terms[-1].end.isoformat()}" if k.terms else "None on file"
    if key == "credit_limit":
        row = official.credit_row(prog, prof)
        return f"At most {row['max']} credits" if row.get("max") is not None else "None on file"
    if key == "grades":
        return f"{len((k.rules.get('grades') or {}).get('points') or {})} grades with points" if (k.rules.get("grades") or {}).get("points") else "None on file"
    if key == "overload":
        return "On file" if k.rules.get("programmes", {}).get(prog or "", {}).get("overload") else "None on file"
    if key == "catalogue":
        return f"{sum(1 for c in k.courses.values() if c.kind != 'option' or not (k.course_meta.get(c.course_id) or {}).get('placeholder'))} courses"
    if key == "open_electives":
        return f"{sum(1 for m in k.course_meta.values() if m.get('placeholder'))} courses"
    if key == "timetable":
        return f"Times for {len(k.timetable)} courses and slots"
    return f"{len(k.minors)} programmes"


def rules_group(db: Db, uid: int, target: date) -> list[dict[str, Any]]:
    """The institute rules Kibo uses for this student, each with where it comes from, how fresh it is, whether it
    holds for the current term, and whether Kibo may state it as official (strategy B16)."""
    prof = engine.academic_profile(db, uid)
    prog = (prof or {}).get("programme")
    out = []
    for key, label in official.RULES.items():
        p = official.source(key, programme_id=prog, profile=prof, target=target)
        out.append(
            {
                "key": key,
                "label": label,
                "value": _rule_value(key, prog, prof),
                "note": p["note"],
                "state": p["state"],
                "official_status": p["official_status"],
                "can_assert": p["can_assert"],
                "freshness": p["freshness"],
                "validity": p["validity"],
                "version": p.get("version"),
            }
        )
    return out


@router.get("")
def what_kibo_knows(user: CurrentStudent, db: Db) -> dict[str, Any]:
    uid = user["id"]
    s = engine.settings_row(db, uid)
    onboarded = _day(db.execute("SELECT onboarded_at FROM users WHERE id = %s", (uid,)).fetchone()["onboarded_at"])
    real_today = clock.real_today()
    return engine.to_json(
        {
            "today": engine.today_for(db, uid).isoformat(),
            "stale_after_days": STALE_AFTER_DAYS,
            "goal": goal_group(db, uid, s, onboarded, engine.today_for(db, uid)),
            "evidence": evidence_group(db, uid, s),
            "preferences": preference_group(s, onboarded, real_today),
            "memory": memory_group(db, uid, real_today),
            "record": record_group(db, uid),
            "rules": rules_group(db, uid, engine.today_for(db, uid)),
            "privacy": consent.scopes(db, uid),
        }
    )


# ---------------------------------------------------------------- corrections


class ProposeIn(BaseModel):
    """A change that moves the roadmap: only ever a preview here, accepted on the card (POST /api/me/proposals/{id})."""

    tool: Literal["change_goal", "change_deadline", "set_hours", "claim_known", "set_goals", "add_break", "lighter_day", "focus_topic", "move_course_module"]
    args: dict[str, Any] = Field(default_factory=dict)


@router.post("/propose")
def propose(body: ProposeIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    try:
        # Home's "Lighter today" and "Day off" come here too: the same previews as the chat's and the bell's
        out = lighter.propose(db, user["id"]) if body.tool == lighter.TOOL else tools.propose(db, user["id"], body.tool, body.args)
    except tools.ToolError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    row = db.execute("SELECT * FROM proposals WHERE id = %s", (out["proposal_id"],)).fetchone()
    return tools.public_proposal(row)


@router.put("/preferences")
def save_preferences(body: onboarding.SettingsIn, user: CurrentStudent, db: Db) -> dict[str, str]:
    """Correct a preference. Validated and saved exactly as onboarding saves it; the goal, date and time are refused
    here because they change the roadmap (use /propose)."""
    given = body.model_dump(exclude_none=True)
    if any(k in given for k in PLAN_FIELDS):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "The goal, date and weekly time change your roadmap: preview the change instead")
    if not given:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Nothing to save")
    onboarding.save_settings(body, user, db)
    uid = user["id"]
    draft = dict(engine.settings_row(db, uid)["onboarding_draft"] or {})
    draft["stated"] = {**(draft.get("stated") or {}), **{k: clock.real_today().isoformat() for k in given}}
    engine.update_settings(db, uid, onboarding_draft=draft)
    return {"status": "saved"}


class FactIn(BaseModel):
    text: str = Field(min_length=1, max_length=review.FACT_MAX)


@router.put("/memory/facts/{fact_id}")
def edit_fact(fact_id: int, body: FactIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    try:
        return review.edit_fact(create_store(db, user["id"]), fact_id, body.text)
    except KeyError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such memory") from None
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None


@router.delete("/memory/facts/{fact_id}")
def delete_fact(fact_id: int, user: CurrentStudent, db: Db) -> dict[str, Any]:
    try:
        return review.delete_fact(create_store(db, user["id"]), fact_id)
    except KeyError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such memory") from None


class SectionIn(BaseModel):
    text: str | None = Field(default=None, max_length=review.SECTION_MAX)  # None puts back the default


@router.put("/memory/profile/{key}")
def edit_section(key: Literal["life_context", "communication_style", "autonomy"], body: SectionIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    try:
        changed = review.edit_profile(create_store(db, user["id"]), key, body.text)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    return {"status": "saved" if changed else "unchanged"}


# ---------------------------------------------------------------- privacy & data (strategy B17)


class ConsentIn(BaseModel):
    granted: bool


@router.put("/consents/{scope}")
def set_consent(scope: Literal["memory", "proactive", "mood"], body: ConsentIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    """The student's own toggle: the only way a consent changes (never inferred from engagement). Turning mood off
    blanks the moods and notes already kept at once. Turning memory off keeps what is already remembered: the page
    offers "Clear buddy memory" (DELETE /api/me/chat) for that."""
    uid = user["id"]
    consent.set_scope(db, uid, scope, body.granted)
    blanked = consent.apply_mood_retention(db, uid, engine.today_for(db, uid)) if scope == "mood" else 0
    return {"status": "saved", "scopes": consent.scopes(db, uid), "blanked": blanked}


def _rows(db: Db, sql: str, uid: int) -> list[dict[str, Any]]:
    return [dict(r) for r in db.execute(sql, (uid,)).fetchall()]


def export_data(db: Db, uid: int) -> dict[str, Any]:
    """Everything Kibo keeps about one student, theirs only: every query is filtered by this student's id."""
    consent.apply_mood_retention(db, uid, engine.today_for(db, uid))
    account = db.execute("SELECT id, email, name, role, onboarded_at, buddy FROM users WHERE id = %s", (uid,)).fetchone()
    settings = db.execute("SELECT * FROM learner_settings WHERE user_id = %s", (uid,)).fetchone()
    store = create_store(db, uid)
    attempts = _rows(
        db,
        "SELECT topic_id, context, count(*) AS answers, count(*) FILTER (WHERE correct) AS correct, min(created_at) AS first, max(created_at) AS last "
        "FROM live_attempts WHERE user_id = %s GROUP BY topic_id, context ORDER BY topic_id, context",
        uid,
    )
    return engine.to_json(
        {
            "exported_at": datetime.now(timezone.utc).isoformat(),
            "about": "Everything Kibo keeps about you. Your own data only.",
            "account": dict(account) if account else None,
            "consents": consent.scopes(db, uid),
            "settings": dict(settings) if settings else None,
            "record": (load_profile(db, uid) or {}).get("record"),
            "events": _rows(db, "SELECT type, payload, at, source, created_at FROM learner_events WHERE user_id = %s ORDER BY id", uid),
            "attempts_summary": attempts,
            "proposals": _rows(db, "SELECT * FROM proposals WHERE user_id = %s ORDER BY id", uid),
            "plans": _rows(db, "SELECT version, reason, created_at FROM plans WHERE user_id = %s ORDER BY version", uid),
            "memory": {"notes": review.facts(store), "profile": review.profile(store)},
            "check_ins": _rows(db, "SELECT * FROM check_ins WHERE user_id = %s ORDER BY day", uid),
            "notifications": _rows(db, "SELECT * FROM buddy_notifications WHERE user_id = %s ORDER BY id", uid),
            "calendar_items": _rows(db, "SELECT * FROM calendar_items WHERE user_id = %s ORDER BY day, id", uid),
            "saved_opportunities": _rows(db, "SELECT * FROM saved_opportunities WHERE user_id = %s ORDER BY saved_at", uid),
            "elective_preferences": _rows(db, "SELECT * FROM elective_preferences WHERE user_id = %s ORDER BY term_id, slot_id", uid),
        }
    )


@router.get("/export")
def export(user: CurrentStudent, db: Db) -> Response:
    """A JSON download of the student's own data (settings, record, events, attempts summary, proposals, memory notes,
    check-ins, notifications)."""
    body = json.dumps(export_data(db, user["id"]), indent=1, ensure_ascii=False)
    return Response(body, media_type="application/json", headers={"Content-Disposition": 'attachment; filename="kibo-my-data.json"'})
