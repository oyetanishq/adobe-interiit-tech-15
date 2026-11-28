from typing import Literal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from api.db import Db
from api.profiles import load_profile
from api.schemas import StudentProfile
from api.security import CurrentUser

router = APIRouter(prefix="/api/me", tags=["profile"])


@router.get("/profile")
def my_profile(user: CurrentUser, db: Db) -> StudentProfile:
    """The logged-in student's own profile and academic record. Read-only: admins make the edits."""
    student = load_profile(db, user["id"]) if user["role"] == "student" else None
    if student is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Only students have a profile")
    return StudentProfile.model_validate(student)


class BuddyIn(BaseModel):
    buddy: Literal["penguin", "rabbit", "fox", "dragon", "owl", "cat"]


@router.put("/buddy")
def set_buddy(body: BuddyIn, user: CurrentUser, db: Db) -> dict[str, str]:
    """Pick the companion character (any role; only students see it today)."""
    db.execute("UPDATE users SET buddy = %s WHERE id = %s", (body.buddy, user["id"]))
    return {"buddy": body.buddy}
