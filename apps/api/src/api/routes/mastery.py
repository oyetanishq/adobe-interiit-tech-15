"""What the student has mastered, against what their goal needs."""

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
