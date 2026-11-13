from fastapi import APIRouter, Depends, HTTPException, status
from psycopg.errors import UniqueViolation

from api.db import Db
from api.schemas import NewAccount, StudentOut
from api.security import password_hash, require_admin, revoke_user_sessions

# Every route on this router needs an admin session (403 for students, 401 when logged out)
router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])


@router.get("/students")
def list_students(db: Db) -> list[StudentOut]:
    rows = db.execute("SELECT id, name, email FROM users WHERE role = 'student' ORDER BY id DESC").fetchall()
    return [StudentOut.model_validate(row) for row in rows]


@router.post("/students", status_code=status.HTTP_201_CREATED)
def create_student(body: NewAccount, db: Db) -> StudentOut:
    try:
        student = db.execute(
            "INSERT INTO users (email, password_hash, role, name) VALUES (%s, %s, 'student', %s) RETURNING id, name, email",
            (body.email, password_hash.hash(body.password), body.name),
        ).fetchone()
    except UniqueViolation:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered") from None
    return StudentOut.model_validate(student)


@router.delete("/students/{student_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_student(student_id: int, db: Db) -> None:
    # `role = 'student'` keeps admins out of reach
    deleted = db.execute("DELETE FROM users WHERE id = %s AND role = 'student'", (student_id,)).rowcount
    if deleted == 0:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")
    revoke_user_sessions(student_id)
