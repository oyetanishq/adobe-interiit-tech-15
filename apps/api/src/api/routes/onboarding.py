"""First-login onboarding for students: goal, college courses, weekly time, target date, self-rating,
the gap assessment, then roadmap version 1."""

from __future__ import annotations

from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from api.roadmap.daycap import term_for
from api.roadmap.enrol import enrolment
from api.roadmap.kb import KBError

from api import diagnostic, engine
from api.bank import public
from api.db import Db
from api.engine import kb
from api.profiles import load_profile
from api.security import CurrentStudent

router = APIRouter(prefix="/api/me/onboarding", tags=["onboarding"])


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
            }
        )
    return out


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
        "settings": engine.to_json({k: s[k] for k in ("goal_variant_id", "hard_date", "mode", "include_semester", "weekday_minutes", "self_rating")}),
        "step": (s["onboarding_draft"] or {}).get("step", 0),
        "has_profile": profile is not None and profile.get("profile") is not None,
        "record": engine.to_json(profile.get("record")) if profile else None,
        "programme": engine.to_json(profile.get("profile")) if profile else None,
        "goals": goals_catalogue(),
        "term": term_courses(db, uid, today),
        "date_presets": presets(today),
    }


class SettingsIn(BaseModel):
    goal_variant_id: str | None = None
    include_semester: bool | None = None
    weekday_minutes: list[int] | None = Field(default=None, min_length=7, max_length=7)
    hard_date: date | None = None
    mode: Literal["full", "compress"] | None = None
    self_rating: dict[str, Literal["new", "some", "confident"]] | None = None
    step: int | None = None


@router.put("/settings")
def save_settings(body: SettingsIn, user: CurrentStudent, db: Db) -> dict[str, str]:
    uid = user["id"]
    fields = body.model_dump(exclude_none=True)
    step = fields.pop("step", None)
    if "goal_variant_id" in fields and fields["goal_variant_id"] not in kb().variants:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown goal")
    if "weekday_minutes" in fields and any(m < 0 or m > 16 * 60 for m in fields["weekday_minutes"]):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Minutes per day must be between 0 and 16 hours")
    if "hard_date" in fields and fields["hard_date"] <= engine.today_for(db, uid):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "The target date must be after today")
    if fields:
        engine.update_settings(db, uid, **fields)
    if step is not None:
        draft = dict(engine.settings_row(db, uid)["onboarding_draft"] or {})
        draft["step"] = step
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
    q = diagnostic.next_question(diag)
    if q is None and not diag.get("finished"):
        diagnostic.finish(db, uid, diag)
    diagnostic._save(db, uid, diag)
    return {"progress": diagnostic.progress(diag), "question": public(q) if q is not None and not diag.get("finished") else None}


@router.post("/diagnostic/start")
def diag_start(user: CurrentStudent, db: Db) -> dict[str, Any]:
    uid = user["id"]
    if not engine.settings_row(db, uid)["goal_variant_id"]:
        raise HTTPException(status.HTTP_409_CONFLICT, "Choose a goal first")
    diag = diagnostic.load(db, uid)
    if diag is None or not diag.get("finished"):
        diag = diag or diagnostic.start(db, uid)
    return _diag_view(db, uid, diag)


@router.get("/diagnostic")
def diag_get(user: CurrentStudent, db: Db) -> dict[str, Any]:
    diag = diagnostic.load(db, user["id"])
    if diag is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not started")
    return _diag_view(db, user["id"], diag)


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
    """Only before onboarding is finished: the scores it already sent stay in the event log."""
    if user["onboarded"]:
        raise HTTPException(status.HTTP_409_CONFLICT, "Onboarding is finished")
    return _diag_view(db, user["id"], diagnostic.start(db, user["id"]))


# ---------------------------------------------------------------- finish


@router.post("/finish")
def finish(user: CurrentStudent, db: Db) -> dict[str, Any]:
    uid = user["id"]
    s = engine.settings_row(db, uid)
    if not s["goal_variant_id"] or not s["hard_date"]:
        raise HTTPException(status.HTTP_409_CONFLICT, "Choose a goal and a target date first")
    diag = diagnostic.load(db, uid)
    if diag is not None and not diag.get("finished"):
        diagnostic.finish(db, uid, diag)
        diagnostic._save(db, uid, diag)
    with db.transaction():
        engine.lock_student(db, uid)
        if engine.current_plan(db, uid) is None:
            plan = engine.build(db, uid)
            engine.save_plan(db, uid, plan, "First roadmap, from onboarding and the gap assessment")
        else:
            plan = engine.current_plan(db, uid)["plan"]
        db.execute("UPDATE users SET onboarded_at = now() WHERE id = %s AND onboarded_at IS NULL", (uid,))
    return {"summary": engine.plan_summary(plan)}
