"""Guidance-only goals (docs/guidance-goals/README.md): the catalogue, the student's goal page, and setting the goal.

A guidance goal changes no roadmap, so setting it is direct, with no preview card. Choosing a tracked goal stays the
roadmap's own flow (onboarding's goal step builds the first roadmap when there is none).
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from api import engine, guidance
from api.db import Db
from api.security import CurrentStudent

router = APIRouter(prefix="/api/me/guidance", tags=["guidance"])


class GoalIn(BaseModel):
    goal_id: str | None = None  # None clears it


@router.get("/catalogue")
def catalogue(user: CurrentStudent) -> list[dict[str, Any]]:
    return guidance.catalogue()


@router.get("")
def mine(user: CurrentStudent, db: Db) -> dict[str, Any]:
    try:
        return guidance.view(db, user["id"])
    except guidance.GuidanceError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None


@router.get("/goals/{goal_id}")
def preview(goal_id: str, user: CurrentStudent, db: Db) -> dict[str, Any]:
    """Any guidance goal as this student would see it, to look before choosing."""
    try:
        return guidance.view(db, user["id"], goal_id)
    except guidance.GuidanceError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None


@router.put("")
def choose(body: GoalIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    uid = user["id"]
    s = engine.settings_row(db, uid)
    onboarded = bool(user.get("onboarded"))
    if body.goal_id is None and onboarded and not s.get("goal_variant_id"):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "This is your only goal. Choose a tracked goal first, or pick another guided goal instead of removing it.",
        )
    try:
        goal = guidance.set_goal(db, uid, body.goal_id)
    except guidance.GuidanceError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    return {"goal_id": goal.goal_id if goal else None, "name": goal.name if goal else None}
