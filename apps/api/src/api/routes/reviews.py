"""Course reviews (Profile → Review your courses): a student reviews a course they passed, and the review counts at once
in that course's details on Semester Planning (api/course_insights.py). One review per course; saving again replaces it.

GET lists the courses on the student's record they passed, each with their review or null. PUT saves one, DELETE
takes it back. A course not passed (failed, still running, or never taken) can't be reviewed.
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field, field_validator

from api import engine
from api.course_insights import ATTENDANCE, QUIZZES, REASONS
from api.db import Db
from api.security import CurrentStudent

router = APIRouter(prefix="/api/me/reviews", tags=["reviews"])

FIELDS = "rating, hours, reasons, attendance, quizzes, comment, updated_at"


def _passed(db: Db, uid: int) -> list[dict[str, Any]]:
    """Each course the student passed, its last passing attempt first: course, name, semester and grade."""
    return db.execute(
        """
        SELECT DISTINCT ON (sc.course_id) sc.course_id, c.name, sc.semester, sc.grade
        FROM student_courses sc JOIN grade_scale g ON g.grade = sc.grade JOIN courses c ON c.id = sc.course_id
        WHERE sc.student_id = %s AND g.passes
        ORDER BY sc.course_id, sc.attempt DESC
        """,
        (uid,),
    ).fetchall()


@router.get("")
def my_reviews(user: CurrentStudent, db: Db) -> dict[str, Any]:
    uid = user["id"]
    mine = {r["course_id"]: r for r in db.execute(f"SELECT course_id, {FIELDS} FROM course_reviews WHERE user_id = %s", (uid,)).fetchall()}
    courses = sorted(_passed(db, uid), key=lambda r: (-r["semester"], r["course_id"]))
    out = [{**c, "review": {k: v for k, v in mine[c["course_id"]].items() if k != "course_id"} if c["course_id"] in mine else None} for c in courses]
    return engine.to_json({
        "courses": out,
        "options": {"reasons": REASONS, "attendance": ATTENDANCE, "quizzes": QUIZZES},
    })


class ReviewIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    hours: int = Field(ge=0, le=40)
    reasons: list[Literal["interest", "career", "requirement", "grading", "schedule"]] = Field(default_factory=list, max_length=5)
    attendance: Literal["none", "relaxed", "strict"]
    quizzes: Literal["none", "announced", "surprise"]
    comment: str = Field(default="", max_length=600)

    @field_validator("reasons")
    @classmethod
    def _unique(cls, v: list[str]) -> list[str]:
        return list(dict.fromkeys(v))


@router.put("/{course_id}")
def save_review(course_id: str, body: ReviewIn, user: CurrentStudent, db: Db) -> dict[str, Any]:
    uid = user["id"]
    if course_id not in {r["course_id"] for r in _passed(db, uid)}:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You can review a course once you've passed it.")
    row = db.execute(
        f"""
        INSERT INTO course_reviews (user_id, course_id, rating, hours, reasons, attendance, quizzes, comment)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (user_id, course_id) DO UPDATE SET rating = EXCLUDED.rating, hours = EXCLUDED.hours, reasons = EXCLUDED.reasons,
            attendance = EXCLUDED.attendance, quizzes = EXCLUDED.quizzes, comment = EXCLUDED.comment, updated_at = now()
        RETURNING {FIELDS}
        """,
        (uid, course_id, body.rating, body.hours, body.reasons, body.attendance, body.quizzes, body.comment.strip()),
    ).fetchone()
    return engine.to_json({"course_id": course_id, "review": row})


@router.delete("/{course_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_review(course_id: str, user: CurrentStudent, db: Db) -> None:
    db.execute("DELETE FROM course_reviews WHERE user_id = %s AND course_id = %s", (user["id"], course_id))
