"""The admin's data control (docs/data-control/README.md): students, their academic record, their scores, their plan
settings, the course catalogue, and the log of every change.

Every write here runs in one transaction with its re-processing (api/reprocess.py): the data_change trigger records
the edit, and `process(db, this_tx=True)` redoes what depends on it before the transaction commits, so the answer is
the student (or course) as the buddy now sees it. An edit made anywhere else (Adminer) is picked up by the listener.
A request may say why with an `X-Change-Reason` header (URL-encoded); it is stored with the change.
"""

import logging
from collections.abc import Callable
from typing import Annotated, Any, TypeVar
from urllib.parse import unquote

from fastapi import APIRouter, Depends, Header, HTTPException, status
from psycopg.errors import UniqueViolation
from psycopg.types.json import Jsonb

from api import reprocess
from api.db import Db
from api.engine import Conn
from api.profiles import grade_scale, list_students, load_catalogue, load_profile
from api.schemas import CatalogueOut, CourseRowUpdate, NewCourseRow, NewStudent, ProfileFields, StudentOut, StudentProfile, StudentUpdate
from api.security import password_hash, require_admin, revoke_user_sessions

log = logging.getLogger(__name__)
T = TypeVar("T")


def admin_session(admin: Annotated[dict[str, Any], Depends(require_admin)], db: Db, x_change_reason: Annotated[str | None, Header()] = None) -> dict[str, Any]:
    """An admin's request: its writes are recorded as theirs (kibo.* settings, read by the data_change trigger). The
    connection is this request's own (api.db.get_db), so the settings end with it."""
    reason = unquote(x_change_reason or "").strip()[:500]
    db.execute(
        "SELECT set_config('kibo.source', 'admin_api', false), set_config('kibo.actor_id', %s, false), set_config('kibo.reason', %s, false)",
        (str(admin["id"]), reason),
    )
    return admin


Admin = Annotated[dict[str, Any], Depends(admin_session)]

# Every route on this router needs an admin session (403 for students, 401 when logged out)
router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(admin_session)])


def apply(db: Conn, write: Callable[[], T], student_id: int | None = None) -> tuple[T, dict[str, Any]]:
    """Make an edit and re-process what depends on it, in one transaction. Returns the write's value and what was
    redone (api.reprocess.process). A student whose re-processing fails keeps the edit; the change is marked failed.
    `student_id`: the student the edit is about. A save that changed no row records no change, but the student is
    re-processed all the same (the admin pressed save: the buddy must show what is there now)."""
    with db.transaction():
        value = write()
        out = reprocess.process(db, this_tx=True)
        if student_id is not None and student_id not in out["students"] and not out["failed"]:
            try:
                with db.transaction():
                    db.execute("SELECT set_config('kibo.source', 'app', true)")
                    out["results"][student_id] = reprocess.student(db, student_id, {"students"})
                    out["students"].append(student_id)
            except Exception:  # a record edit must not fail because a plan cannot be built
                log.exception("re-processing student %s after an unchanged save failed", student_id)
    reprocess.after_commit(out)
    return value, out


def summary(out: dict[str, Any]) -> dict[str, Any]:
    """What re-processing did, for the admin page: one student's result, or a course change's reach."""
    results = list(out["results"].values())
    return {
        "changes": out["claimed"],
        "failed": out["failed"],
        "plan": results[0].get("plan") if len(results) == 1 else None,
        "proposal_id": results[0].get("proposal_id") if len(results) == 1 else None,
        "students_queued": out["fanout"],
        "generation": out["generation"],
    }


def _invalid(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=detail)


def _conflict(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)


def _not_found(detail: str = "Student not found") -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=detail)


def _taken(err: UniqueViolation) -> HTTPException:
    """Which of a student's two unique values is already in use."""
    return _conflict("Roll number already in use" if err.diag.constraint_name == "students_roll_no_key" else "Email already registered")


def _check_profile(db: Db, body: ProfileFields) -> None:
    """The checks a profile needs beyond its own fields: the programme exists and has that semester."""
    programme = db.execute("SELECT semesters FROM programmes WHERE id = %s", (body.programme_id,)).fetchone()
    if programme is None:
        raise _invalid(f"Unknown programme: {body.programme_id}")
    if body.current_semester > programme["semesters"]:
        raise _invalid(f"This programme has {programme['semesters']} semesters")


def _changed(db: Db, student_id: int, out: dict[str, Any]) -> StudentProfile:
    """After an edit to the record, re-processed (api/reprocess.py): the student's roadmap is not replaced behind
    their back (F-078). A rebuild with the new record is stored as a proposal and put in the student's bell, where
    they apply it or keep their plan. An older such proposal still waiting is replaced by this one."""
    return _profile(db, student_id, summary(out))


def _profile(db: Db, student_id: int, reprocessed: dict[str, Any] | None = None) -> StudentProfile:
    """The student as the profile page shows them, re-read so every worked-out number reflects the edit just made."""
    student = load_profile(db, student_id)
    if student is None:
        raise _not_found()
    return StudentProfile.model_validate({**student, "reprocessed": reprocessed})


@router.get("/catalogue")
def catalogue(db: Db) -> CatalogueOut:
    """Programmes, the grade scale and every course, for the forms on the admin pages."""
    return CatalogueOut.model_validate(load_catalogue(db))


@router.get("/students")
def students(db: Db) -> list[StudentOut]:
    return [StudentOut.model_validate(student) for student in list_students(db)]


@router.post("/students", status_code=status.HTTP_201_CREATED)
def create_student(body: NewStudent, db: Db) -> StudentProfile:
    """Create a student account together with its academic profile."""
    _check_profile(db, body)

    def write() -> int:
        user = db.execute(
            "INSERT INTO users (email, password_hash, role, name) VALUES (%s, %s, 'student', %s) RETURNING id",
            (body.email, password_hash.hash(body.password), body.name),
        ).fetchone()
        assert user is not None  # INSERT ... RETURNING always returns the row
        db.execute(
            "INSERT INTO students (user_id, roll_no, programme_id, admission_year, current_semester, honours) VALUES (%s, %s, %s, %s, %s, %s)",
            (user["id"], body.roll_no, body.programme_id, body.admission_year, body.current_semester, body.honours),
        )
        return int(user["id"])

    try:
        user_id, out = apply(db, write)
    except UniqueViolation as err:
        raise _taken(err) from None
    return _changed(db, user_id, out)


@router.get("/students/{student_id}")
def get_student(student_id: int, db: Db) -> StudentProfile:
    return _profile(db, student_id)


@router.put("/students/{student_id}")
def update_student(student_id: int, body: StudentUpdate, db: Db) -> StudentProfile:
    """Change a student's name and academic profile. Gives a profile to an account that has none."""
    if db.execute("SELECT 1 FROM users WHERE id = %s AND role = 'student'", (student_id,)).fetchone() is None:
        raise _not_found()
    _check_profile(db, body)

    # Course rows belong to a programme and a semester, so neither may move out from under them
    old = db.execute("SELECT programme_id FROM students WHERE user_id = %s", (student_id,)).fetchone()
    last = db.execute("SELECT max(semester) AS semester FROM student_courses WHERE student_id = %s", (student_id,)).fetchone()
    last_semester = last["semester"] if last else None
    if last_semester is not None:
        if old and old["programme_id"] != body.programme_id:
            raise _conflict("Remove the student's recorded courses before changing their programme")
        if body.current_semester < last_semester:
            raise _conflict(f"Courses are recorded in semester {last_semester}; remove them before moving the student to an earlier semester")

    def write() -> None:
        db.execute("UPDATE users SET name = %s WHERE id = %s", (body.name, student_id))
        db.execute(
            """
            INSERT INTO students (user_id, roll_no, programme_id, admission_year, current_semester, honours)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (user_id) DO UPDATE
            SET roll_no = EXCLUDED.roll_no, programme_id = EXCLUDED.programme_id, admission_year = EXCLUDED.admission_year,
                current_semester = EXCLUDED.current_semester, honours = EXCLUDED.honours, updated_at = now()
            """,
            (student_id, body.roll_no, body.programme_id, body.admission_year, body.current_semester, body.honours),
        )

    try:
        _, out = apply(db, write, student_id)
    except UniqueViolation as err:
        raise _taken(err) from None
    return _changed(db, student_id, out)


@router.delete("/students/{student_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_student(student_id: int, admin: Admin, db: Db) -> None:
    # `role = 'student'` keeps admins out of reach. The profile and course rows go with the account. It is logged as
    # one change, not one per row the delete cascades to (their answers, events, settings): nothing is left to redo.
    with db.transaction():
        gone = db.execute("SELECT id, name, email FROM users WHERE id = %s AND role = 'student'", (student_id,)).fetchone()
        if gone is None:
            raise _not_found()
        db.execute("SELECT set_config('kibo.source', 'app', true)")
        db.execute("DELETE FROM users WHERE id = %s", (student_id,))
        db.execute(
            "INSERT INTO data_changes (entity, entity_id, student_id, op, before, source, actor_id, reason, status, result, processed_at) "
            "VALUES ('users', %s, %s, 'delete', %s, 'admin_api', %s, nullif(current_setting('kibo.reason', true), ''), 'done', %s, now())",
            (str(student_id), student_id, Jsonb(gone), admin["id"], Jsonb({"note": "account deleted with everything it held"})),
        )
    revoke_user_sessions(student_id)


def _slot_for(db: Db, student_id: int, course: dict[str, Any], slot_id: str | None, earlier: dict[str, Any] | None) -> str | None:
    """The elective slot a new course row fills, checked. None for a course that is not an elective option."""
    course_id = course["id"]
    if course["kind"] != "option":
        if slot_id is not None:
            raise _invalid(f"{course_id} is not an elective option, so it fills no slot")
        if course["kind"] == "slot" and db.execute("SELECT 1 FROM courses WHERE %s = ANY(slots) LIMIT 1", (course_id,)).fetchone():
            # A slot with no options in the catalogue (an open elective) is graded as the slot itself
            raise _invalid(f"{course_id} is an elective slot: record one of its options instead")
        return None

    # An option: a retake keeps its slot, and an option that fits only one slot needs no slot named
    if earlier is not None:
        if slot_id not in (None, earlier["slot_id"]):
            raise _conflict(f"{course_id} is already recorded for {earlier['slot_id']}")
        return earlier["slot_id"]
    if slot_id is None:
        if len(course["slots"]) != 1:
            raise _invalid(f"{course_id} can fill {', '.join(course['slots'])}: say which slot it fills")
        slot_id = course["slots"][0]
    elif slot_id not in course["slots"]:
        raise _invalid(f"{course_id} cannot fill the elective slot {slot_id}")
    other = db.execute(
        "SELECT course_id FROM student_courses WHERE student_id = %s AND slot_id = %s AND course_id <> %s LIMIT 1", (student_id, slot_id, course_id)
    ).fetchone()
    if other:
        raise _conflict(f"{slot_id} is already filled by {other['course_id']}; remove that first")
    return slot_id


@router.post("/students/{student_id}/courses", status_code=status.HTTP_201_CREATED)
def add_course(student_id: int, body: NewCourseRow, db: Db) -> StudentProfile:
    """Record a course for a student: a grade, an elective choice, or the next attempt at a course already taken."""
    student = db.execute("SELECT programme_id, current_semester FROM students WHERE user_id = %s", (student_id,)).fetchone()
    if student is None:
        raise _not_found("Student not found, or they have no academic profile yet")
    course = db.execute("SELECT id, programme_id, kind, slots FROM courses WHERE id = %s", (body.course_id,)).fetchone()
    if course is None:
        raise _invalid(f"Unknown course: {body.course_id}")
    if course["programme_id"] != student["programme_id"]:
        raise _invalid(f"{body.course_id} is not a course of the student's programme")
    if body.semester > student["current_semester"]:
        raise _invalid(f"The student is in semester {student['current_semester']}")
    if body.grade is not None and body.grade not in grade_scale(db):
        raise _invalid(f"Unknown grade: {body.grade}")

    earlier = db.execute(
        "SELECT attempt, slot_id, grade FROM student_courses WHERE student_id = %s AND course_id = %s ORDER BY attempt DESC LIMIT 1", (student_id, body.course_id)
    ).fetchone()
    if earlier is not None and earlier["grade"] is None:
        raise _conflict(f"{body.course_id} has an attempt with no grade yet; grade it before adding another")
    slot_id = _slot_for(db, student_id, course, body.slot_id, earlier)

    try:
        _, out = apply(
            db,
            lambda: db.execute(
                "INSERT INTO student_courses (student_id, course_id, semester, attempt, slot_id, grade, source) VALUES (%s, %s, %s, %s, %s, %s, 'admin')",
                (student_id, body.course_id, body.semester, earlier["attempt"] + 1 if earlier else 1, slot_id, body.grade),
            ),
            student_id,
        )
    except UniqueViolation:  # two admins adding the same attempt at once
        raise _conflict(f"{body.course_id} was just recorded by someone else; reload the page") from None
    return _changed(db, student_id, out)


@router.patch("/students/{student_id}/courses/{row_id}")
def grade_course(student_id: int, row_id: int, body: CourseRowUpdate, db: Db) -> StudentProfile:
    """Set or clear the grade of one recorded attempt."""
    if body.grade is not None and body.grade not in grade_scale(db):
        raise _invalid(f"Unknown grade: {body.grade}")
    updated, out = apply(
        db,
        lambda: db.execute(
            "UPDATE student_courses SET grade = %s, source = 'admin', updated_at = now() WHERE id = %s AND student_id = %s", (body.grade, row_id, student_id)
        ).rowcount,
        student_id,
    )
    if updated == 0:
        raise _not_found("Course record not found")
    return _changed(db, student_id, out)


@router.delete("/students/{student_id}/courses/{row_id}")
def remove_course(student_id: int, row_id: int, db: Db) -> StudentProfile:
    """Remove one recorded attempt. Only the latest attempt at a course can go, so attempts stay numbered 1, 2, 3."""
    row = db.execute("SELECT course_id, attempt FROM student_courses WHERE id = %s AND student_id = %s", (row_id, student_id)).fetchone()
    if row is None:
        raise _not_found("Course record not found")
    later = db.execute(
        "SELECT 1 FROM student_courses WHERE student_id = %s AND course_id = %s AND attempt > %s LIMIT 1", (student_id, row["course_id"], row["attempt"])
    ).fetchone()
    if later:
        raise _conflict(f"Remove the later attempt at {row['course_id']} first")
    _, out = apply(db, lambda: db.execute("DELETE FROM student_courses WHERE id = %s", (row_id,)), student_id)
    return _changed(db, student_id, out)
