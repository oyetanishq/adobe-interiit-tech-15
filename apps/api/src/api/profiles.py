"""Read student profiles from Postgres and attach the numbers worked out from their course rows."""

from typing import Any

import psycopg
from psycopg.rows import DictRow

from api import clock
from api.record import Scale, build_record, summarise

Conn = psycopg.Connection[DictRow]

# Every student account, with its academic profile when it has one (profile columns are NULL otherwise)
_STUDENTS = """
    SELECT u.id, u.name, u.email,
           s.roll_no, s.programme_id, s.admission_year, s.current_semester, s.honours,
           p.name AS programme_name, p.degree, p.semesters, p.department_id, d.name AS department_name
    FROM users u
    LEFT JOIN students s ON s.user_id = u.id
    LEFT JOIN programmes p ON p.id = s.programme_id
    LEFT JOIN departments d ON d.id = p.department_id
    WHERE u.role = 'student'
"""

# Course rows carry their course's name, credits and kind, which is all the record needs from the catalogue
_COURSE_ROWS = """
    SELECT sc.id, sc.student_id, sc.course_id, sc.semester, sc.attempt, sc.slot_id, sc.grade, sc.source,
           c.name, c.credits, c.kind
    FROM student_courses sc
    JOIN courses c ON c.id = sc.course_id
"""


def grade_scale(db: Conn) -> Scale:
    return {row["grade"]: row for row in db.execute("SELECT grade, points, passes FROM grade_scale ORDER BY position").fetchall()}


def _programme(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["programme_id"],
        "name": row["programme_name"],
        "degree": row["degree"],
        "department_id": row["department_id"],
        "department_name": row["department_name"],
        "semesters": row["semesters"],
    }


def list_students(db: Conn) -> list[dict[str, Any]]:
    """Every student, newest first, with CGPA and backlog counts."""
    students = db.execute(_STUDENTS + " ORDER BY u.id DESC").fetchall()
    scale = grade_scale(db)
    rows: dict[int, list[dict[str, Any]]] = {}
    for row in db.execute(_COURSE_ROWS).fetchall():
        rows.setdefault(row["student_id"], []).append(row)

    out = []
    for s in students:
        summary = summarise(rows.get(s["id"], []), scale)
        out.append(
            {
                "id": s["id"],
                "name": s["name"],
                "email": s["email"],
                "profile": s if s["roll_no"] is not None else None,  # the model keeps only the profile's fields
                "cgpa": summary["cgpa"],
                "active_backlogs": len(summary["active_backlogs"]),
                "total_backlogs": len(summary["total_backlogs"]),
            }
        )
    return out


def load_profile(db: Conn, student_id: int) -> dict[str, Any] | None:
    """One student with their profile and full academic record. None if there is no such student.

    `profile` and `record` are None for an account that has no academic profile yet.
    """
    s = db.execute(_STUDENTS + " AND u.id = %s", (student_id,)).fetchone()
    if s is None:
        return None
    out: dict[str, Any] = {"id": s["id"], "name": s["name"], "email": s["email"], "profile": None, "record": None}
    if s["roll_no"] is None:
        return out

    out["profile"] = {
        "roll_no": s["roll_no"],
        "programme": _programme(s),
        "admission_year": s["admission_year"],
        "current_semester": s["current_semester"],
        "honours": s["honours"],
    }
    catalogue = db.execute("SELECT id, semester, name, credits, kind, slots FROM courses WHERE programme_id = %s", (s["programme_id"],)).fetchall()
    rows = db.execute(_COURSE_ROWS + " WHERE sc.student_id = %s", (student_id,)).fetchall()
    out["record"] = build_record(s, catalogue, rows, grade_scale(db), clock.real_today())
    return out


def load_catalogue(db: Conn) -> dict[str, Any]:
    """Programmes, the grade scale and every course: what the admin forms choose from."""
    programmes = db.execute(
        """
        SELECT p.id AS programme_id, p.name AS programme_name, p.degree, p.semesters, p.department_id, d.name AS department_name
        FROM programmes p JOIN departments d ON d.id = p.department_id
        ORDER BY p.name
        """
    ).fetchall()
    return {
        "programmes": [_programme(p) for p in programmes],
        "grades": db.execute("SELECT grade, points, passes FROM grade_scale ORDER BY position").fetchall(),
        "courses": db.execute("SELECT id, programme_id, semester, name, ltp, credits, kind, slots FROM courses ORDER BY programme_id, semester, id").fetchall(),
    }
