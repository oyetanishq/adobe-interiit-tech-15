from fastapi import APIRouter, HTTPException, status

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
