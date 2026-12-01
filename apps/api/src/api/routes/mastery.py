"""What the student has mastered, against what their goal needs."""

from datetime import date
from typing import Any

from fastapi import APIRouter, HTTPException, status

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
