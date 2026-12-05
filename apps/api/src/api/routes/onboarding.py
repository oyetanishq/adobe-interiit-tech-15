"""First-login onboarding for students (the FORK flow, docs/fork-redesign Phase 1): learner card and buddy,
a goal, how confident they feel per skill, a short skill check, learning and practice preferences, their week
and target date, then roadmap version 1. Every answer is saved as it is given, so a refresh resumes."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field, StringConstraints
from api.roadmap.daycap import term_for
from api.roadmap.enrol import enrolment
from api.roadmap.kb import KBError

from api import bank, diagnostic, domain_goal, engine, guidance
from api.hours import week_problem
from api.mastery import needed_topics
from api.bank import public
from api.db import Db
from api.engine import kb
from api.profiles import load_profile
from api.security import CurrentStudent

router = APIRouter(prefix="/api/me/onboarding", tags=["onboarding"])


# The onboarding screens, in order (the web app's routes). Saved so a refresh comes back to the same one.
SCREENS = (
    "identity", "goals", "domain-detail", "career-compare", "guidance-detail", "diagnostic-intro", "skills-setup", "check-intro",
    "diagnostic", "check-done", "results", "preferences", "practice-setup", "week-setup", "plan-build",
    "first-week", "first-action",
)
SLUG = r"^[a-z][a-z0-9_]{0,39}$"
# practice_style: the template's practice settings (feedback, difficulty, session length, on a mistake) and the starter
STYLE_KEYS = {"fb", "dif", "len", "mis", "start"}


def first_experiment(variant_id: str) -> dict[str, Any] | None:
    """A first small step for a goal: the earliest module of its most necessary skill."""
    v = kb().variants[variant_id]
    if v.stages is not None:  # a domain goal: the first module the roadmap teaches
        mods = [m for m in kb().modules.values() if m.topic_id in v.stages]
        if not mods:
            return None
        m = min(mods, key=lambda m: (v.stages[m.topic_id], kb().topics[m.topic_id].order, m.level, m.order))
        t = kb().topics[m.topic_id]
        return {"title": m.title, "minutes": m.minutes, "topic": t.name, "skill": kb().skills.get(t.skill_id, t.skill_id)}
    for gs in sorted(v.skills.values(), key=lambda g: (-g.necessity, g.skill_id)):
        topics = sorted((t for t in kb().topics.values() if t.skill_id == gs.skill_id), key=lambda t: t.order)
        for t in topics:
            mods = sorted((m for m in kb().modules.values() if m.topic_id == t.topic_id), key=lambda m: (m.level, m.order))
            if mods:
                return {"title": mods[0].title, "minutes": mods[0].minutes, "topic": t.name, "skill": kb().skills.get(gs.skill_id, gs.skill_id)}
    return None


def goals_catalogue() -> list[dict[str, Any]]:
    out = []
    for v in kb().variants.values():
        skills = sorted(v.skills.values(), key=lambda g: (-g.necessity, g.skill_id))
        out.append(
            {
                "variant_id": v.variant_id,
                "name": v.name,
                "skills": [
                    {"skill_id": g.skill_id, "name": kb().skills.get(g.skill_id, g.skill_id), "importance": g.importance, "required_level": g.required_level}
                    for g in skills
                ],
                "first_experiment": first_experiment(v.variant_id),
                # a domain goal (docs/roadmap/domain-roadmaps.md): the domain, the tracks to pick from, and whether the bank
                # has questions for a skill check (with none, onboarding skips the check)
                **_domain_fields(v.variant_id),
                "has_check": any(bank.topic_questions(t, "mcq") for t in needed_topics(v.variant_id)),
            }
        )
    return out


def _domain_fields(variant_id: str) -> dict[str, Any]:
    """A domain goal's card (docs/roadmap/career-goals.md): its domain, whether it is a career goal or Just the basics, its
    hours, and the tracks a student can add on top later (career goals: the suggested ones first)."""
    info = domain_goal.summary(variant_id)
    if info is None:
        return {}
    goal = info["goal"]
    return {
        "domain": info["domain"],
        "domain_name": info["domain_name"],
        "hours": info["hours"],
        "kind": info["kind"],
        "goal_id": goal["goal_id"] if goal else None,
        "goal_name": goal["name"] if goal else "Just the basics",
        "description": goal["description"] if goal else next(t["description"] for t in info["tracks"] if t["locked"]),
        "suggested_tracks": [t["name"] for t in info["tracks"] if t["suggested"]],
        "tracks": [{k: t[k] for k in ("track_id", "name", "description", "always_on", "hours", "topics")} for t in info["tracks"]],
    }


def term_courses(db: Db, user_id: int, today: date) -> dict[str, Any] | None:
    prof = engine.academic_profile(db, user_id)
    if prof is None:
        return None
    term = term_for(kb(), today)
    if term is None:  # between terms: the next one
        later = [t for t in kb().terms if t.teaching_start > today]
        term = later[0] if later else None
    if term is None:
        return None
    courses = enrolment(kb(), prof, today).get(term.term_id) or []
    return {
        "term_id": term.term_id,
        "teaching_start": term.teaching_start.isoformat(),
        "endsem_end": term.end.isoformat(),
        "courses": [{"course_id": c, "name": n, "credits": cr} for c, n, cr in courses],
    }


def presets(today: date) -> list[dict[str, str]]:
    """Target-date shortcuts: the end of this term's exams, of the next term, and a year out."""
    ends = [t.end for t in kb().terms if t.end >= today]
    out = []
    if ends:
        out.append({"label": "End of this semester", "date": ends[0].isoformat()})
    if len(ends) > 1:
        out.append({"label": "End of next semester", "date": ends[1].isoformat()})
    out.append({"label": "In a year", "date": today.replace(year=today.year + 1).isoformat()})
    return out


@router.get("")
def state(user: CurrentStudent, db: Db) -> dict[str, Any]:
    uid = user["id"]
    s = engine.settings_row(db, uid)
    today = engine.today_for(db, uid)
    profile = load_profile(db, uid)
    return {
        "onboarded": user["onboarded"],
        "today": today.isoformat(),
        "settings": engine.to_json(
            {
                k: s[k]
                for k in (
                    "goal_variant_id", "hard_date", "mode", "include_semester", "weekday_minutes", "self_rating",
                    "overall_level", "skill_confidence", "learning_formats", "practice_types", "practice_style", "preference_notes",
                    "exam_pause", "breaks", "guidance_goal",
                )
            }
        ),
        "screen": (s["onboarding_draft"] or {}).get("screen"),
        "has_profile": profile is not None and profile.get("profile") is not None,
        "record": engine.to_json(profile.get("record")) if profile else None,
        "programme": engine.to_json(profile.get("profile")) if profile else None,
        "goals": goals_catalogue(),
        # goals we guide but don't track (docs/guidance-goals/README.md): a student may pick one alone or beside a goal
        "guidance_goals": guidance.catalogue(),
        "term": term_courses(db, uid, today),
        "date_presets": presets(today),
    }


class PreferenceNotes(BaseModel):
    """What the student told their buddy: how they like to learn and practise, and what to avoid."""

    learning: str = Field(default="", max_length=320)
    practice: str = Field(default="", max_length=320)
    avoid: list[Annotated[str, StringConstraints(max_length=40)]] = Field(default_factory=list, max_length=10)


class SettingsIn(BaseModel):
    goal_variant_id: str | None = None
    # a guidance-only goal id ("guide:upsc_cse"); "" clears it. "" for goal_variant_id clears the tracked goal, so a
    # student who picks only a guidance goal leaves the roadmap goal empty
    guidance_goal: str | None = None
    include_semester: bool | None = None
    weekday_minutes: list[int] | None = Field(default=None, min_length=7, max_length=7)
    hard_date: date | None = None
    mode: Literal["full", "compress"] | None = None
    self_rating: dict[str, Literal["new", "some", "confident"]] | None = None
    overall_level: Literal["beginner", "intermediate", "advanced"] | None = None
    # 0 not explored · 1 just starting · 2 with a guide · 3 on my own · 4 can teach others · -1 not sure; a skill left out isn't rated yet
    skill_confidence: dict[str, int] | None = None
    learning_formats: list[Annotated[str, StringConstraints(pattern=SLUG)]] | None = Field(default=None, max_length=12)
    practice_types: list[Annotated[str, StringConstraints(pattern=SLUG)]] | None = Field(default=None, max_length=12)
    practice_style: dict[str, Annotated[str, StringConstraints(max_length=60)]] | None = None
    preference_notes: PreferenceNotes | None = None
    screen: str | None = None


@router.put("/settings")
def save_settings(body: SettingsIn, user: CurrentStudent, db: Db) -> dict[str, str]:
    uid = user["id"]
    fields = body.model_dump(exclude_none=True)
    screen = fields.pop("screen", None)
    if screen is not None and screen not in SCREENS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown onboarding screen")
    if "skill_confidence" in fields:
        conf = fields["skill_confidence"]
        if any(k not in kb().skills or not -1 <= v <= 4 for k, v in conf.items()):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Confidence is 0 to 4 (or -1, not sure) for a known skill")
        # The older 3-step rating is kept in step with the 5-step scale. The skill check reads the 5-step scale
        # itself (api/diagnostic.py): it decides the topic each skill starts at. No rating skips a skill.
        fields["self_rating"] = {k: "new" if v <= 1 else "some" if v == 2 else "confident" for k, v in conf.items() if v >= 0}
    if "practice_style" in fields and (set(fields["practice_style"]) - STYLE_KEYS):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"practice_style takes {', '.join(sorted(STYLE_KEYS))}")
    if fields.get("goal_variant_id") == "":
        if engine.current_plan(db, uid) is not None:
            raise HTTPException(status.HTTP_409_CONFLICT, "You have a roadmap: change its goal from the roadmap instead")
        fields["goal_variant_id"] = None
    elif "goal_variant_id" in fields and fields["goal_variant_id"] not in kb().variants:
        if guidance.is_guidance(fields["goal_variant_id"]):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "That goal is guided, not tracked: send it as guidance_goal")
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown goal")
    if "guidance_goal" in fields:
        if fields["guidance_goal"] == "":
            fields["guidance_goal"] = None
        elif fields["guidance_goal"] not in kb().guidance:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown guided goal")
    if "weekday_minutes" in fields and (problem := week_problem(fields["weekday_minutes"])):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, problem)
    if "hard_date" in fields and fields["hard_date"] <= engine.today_for(db, uid):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "The target date must be after today")
    if fields:
        engine.update_settings(db, uid, **fields)
    if "skill_confidence" in fields or "overall_level" in fields:
        diagnostic.apply_ratings(db, uid)  # a check in progress follows the new rating for skills not asked yet
    if screen is not None:
        draft = dict(engine.settings_row(db, uid)["onboarding_draft"] or {})
        draft["screen"] = screen
        engine.update_settings(db, uid, onboarding_draft=draft)
    return {"status": "saved"}


class PreviewIn(BaseModel):
    hard_date: date
    mode: Literal["full", "compress"] = "full"


def preview_for(db: Db, uid: int, overrides: dict[str, Any]) -> dict[str, Any]:
    """Would the goal fit by this date? If not, what would make it fit, and what compress would cut."""
    try:
        full = engine.build(db, uid, overrides=overrides, mode="full")
    except (LookupError, KBError, ValueError) as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    out: dict[str, Any] = {"full": engine.plan_summary(full), "fit_options": None, "compress": None}
    if full["status"] != "fits":
        out["fit_options"] = engine.fit_choices(db, uid, overrides)
        comp = engine.build(db, uid, overrides=overrides, mode="compress")
        cuts = comp.get("cuts", [])
        out["compress"] = {
            **engine.plan_summary(comp),
            "note": comp.get("note"),
            "shortened": sum(1 for c in cuts if c["action"] == "shortened"),
            "dropped": sum(1 for c in cuts if c["action"] == "dropped"),
            "cut_titles": [c["title"] for c in cuts][:12],
        }
    return out


@router.post("/preview")
def preview(body: PreviewIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    return preview_for(db, user["id"], {"hard_date": body.hard_date.isoformat(), "mode": body.mode})


# ---------------------------------------------------------------- diagnostic


def _diag_view(db: Db, uid: int, diag: dict[str, Any]) -> dict[str, Any]:
    q = diagnostic.next_question(db, uid, diag)
    if q is None and not diag.get("finished"):
        diagnostic.finish(db, uid, diag)
    diagnostic._save(db, uid, diag)
    return {"progress": diagnostic.progress(diag), "question": public(q) if q is not None and not diag.get("finished") else None}


def _require_goal(db: Db, uid: int) -> None:
    if not engine.settings_row(db, uid)["goal_variant_id"]:
        raise HTTPException(status.HTTP_409_CONFLICT, "Choose a goal first")


@router.post("/diagnostic/start")
def diag_start(user: CurrentStudent, db: Db) -> dict[str, Any]:
    """Start the skill check, or carry on with the one in progress. A finished one stays finished: use
    /diagnostic/restart for another round."""
    uid = user["id"]
    _require_goal(db, uid)
    diag = diagnostic.load(db, uid)
    if not diagnostic.is_current(diag) or diag.get("variant_id") != engine.settings_row(db, uid)["goal_variant_id"]:
        diag = diagnostic.start(db, uid)  # none yet, one from before the check adapted by topic, or another goal's
    return _diag_view(db, uid, diag)


@router.get("/diagnostic")
def diag_get(user: CurrentStudent, db: Db) -> dict[str, Any]:
    diag = diagnostic.load(db, user["id"])
    if not diagnostic.is_current(diag):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not started")
    return _diag_view(db, user["id"], diag)


@router.get("/diagnostic/summary")
def diag_summary(user: CurrentStudent, db: Db) -> dict[str, Any]:
    """Per goal skill: what the student said, what the check found, and what the roadmap does about it."""
    _require_goal(db, user["id"])
    return diagnostic.summary(db, user["id"], diagnostic.load(db, user["id"]))


class AnswerIn(BaseModel):
    question_id: str
    option_id: str
    response_ms: int | None = None


@router.post("/diagnostic/answer")
def diag_answer(body: AnswerIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    uid = user["id"]
    diag = diagnostic.load(db, uid)
    if diag is None or diag.get("finished"):
        raise HTTPException(status.HTTP_409_CONFLICT, "No diagnostic in progress")
    try:
        graded = diagnostic.answer(db, uid, diag, body.question_id, body.option_id, body.response_ms)
    except ValueError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    return {"graded": graded, **_diag_view(db, uid, diag)}


@router.post("/diagnostic/restart")
def diag_restart(user: CurrentStudent, db: Db) -> dict[str, Any]:
    """Another round of the check, at any time. It asks only questions the student has never met, and every
    earlier answer stays as evidence."""
    _require_goal(db, user["id"])
    return _diag_view(db, user["id"], diagnostic.start(db, user["id"]))


# ---------------------------------------------------------------- finish


@router.post("/finish")
def finish(user: CurrentStudent, db: Db) -> dict[str, Any]:
    uid = user["id"]
    s = engine.settings_row(db, uid)
    if not s["goal_variant_id"] and s.get("guidance_goal") in kb().guidance:
        # a guidance goal alone (docs/guidance-goals/README.md): no roadmap to build. The semester, the goal page and
        # the buddy still work; a tracked goal can be added later through the goal step, which builds the first roadmap
        db.execute("UPDATE users SET onboarded_at = now() WHERE id = %s AND onboarded_at IS NULL", (uid,))
        return {"summary": None, "guidance_only": True, "guidance_goal": s["guidance_goal"]}
    if not s["goal_variant_id"] or not s["hard_date"]:
        raise HTTPException(status.HTTP_409_CONFLICT, "Choose a goal and a target date first")
    diag = diagnostic.load(db, uid)
    if diagnostic.is_current(diag) and not diag.get("finished") and not diag["asked"]:
        # "Do this later": nothing was answered, so it is not a check. Home keeps offering it.
        draft = dict(s["onboarding_draft"] or {})
        draft.pop("diagnostic", None)
        engine.update_settings(db, uid, onboarding_draft=draft)
    # A check left halfway stays open: what was answered already counts, and Home offers to continue it.
    with db.transaction():
        engine.lock_student(db, uid)
        if engine.current_plan(db, uid) is None:
            plan = engine.build(db, uid)
            if plan["status"] != "fits":
                # B10: the week step offers only choices that fit, but this saved whatever came out
                short = engine.plan_summary(plan)["shortfall_hours"]
                raise HTTPException(
                    status.HTTP_409_CONFLICT,
                    f"Your goal doesn't fit by your date yet: about {short} hours short. Go back to your week and pick a later date, more time, or trimming optional work.",
                )
            engine.save_plan(db, uid, plan, "First roadmap, from onboarding and the gap assessment")
        else:
            plan = engine.current_plan(db, uid)["plan"]
        db.execute("UPDATE users SET onboarded_at = now() WHERE id = %s AND onboarded_at IS NULL", (uid,))
    return {"summary": engine.plan_summary(plan)}
