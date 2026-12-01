"""What the student has mastered, against what their goal needs."""

from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from api import engine
from api import mastery as m
from api.db import Db
from api.security import CurrentStudent

router = APIRouter(prefix="/api/me", tags=["mastery"])


@router.get("/mastery")
def get_mastery(user: CurrentStudent, db: Db) -> dict[str, Any]:
    try:
        return m.mastery(db, user["id"])
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None


@router.get("/mastery/compare")
def compare_mastery(user: CurrentStudent, db: Db, start: date | None = None, end: date | None = None) -> dict[str, Any]:
    """Each goal skill's share shown on two days (the Mastery page's "My skills"): by default onboarding and today.
    Days outside onboarding..today are moved inside it."""
    try:
        return m.compare(db, user["id"], start, end)
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None


@router.get("/mastery/goals")
def mastery_goals(user: CurrentStudent, db: Db) -> dict[str, Any]:
    """Readiness, roadmap status and interest strength for each of the student's goals (strategy B15)."""
    try:
        return engine.to_json(m.goals_view(db, user["id"]))
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None


class ExploreIn(BaseModel):
    what: Literal["comparison", "opportunities"]


@router.post("/goals/{variant_id}/explore")
def explore_goal(variant_id: str, body: ExploreIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    """The student chose to look at a goal's comparison or its opportunities: a small interest signal (F-064,
    weight 0.2), counted at most once a day per goal. It never changes the goal or the roadmap."""
    from api import interest

    try:
        counted = interest.record_explore(db, user["id"], variant_id, body.what)
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    return {"counted": counted}
