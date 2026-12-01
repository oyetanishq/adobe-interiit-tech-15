"""seed five more students: S1007 to S1011

Revision ID: 0024
Revises: 0023
Create Date: 2026-11-30

Migrations 0002 and 0006 already ran on existing databases, so rows added to seed/students.csv and
seed/student_courses.csv later never reach them. This loads only the new roll numbers: account, profile
and course record. On a fresh database 0002 and 0006 have already inserted them, and every insert here
skips rows that exist.
"""

from collections.abc import Sequence
from pathlib import Path

import sqlalchemy as sa
from alembic import op
from pwdlib import PasswordHash
from pydantic.networks import validate_email

from api import seedfiles
from api.config import get_settings

revision: str = "0024"
down_revision: str | Sequence[str] | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ROLL_NOS = {"S1007", "S1008", "S1009", "S1010", "S1011"}


def _profiles() -> list[dict]:
    return [p for p in seedfiles.student_profiles() if p["roll_no"] in ROLL_NOS]


def upgrade() -> None:
    bind = op.get_bind()
    profiles = _profiles()
    emails = {p["email"] for p in profiles}
    names = {
        validate_email(r["email"])[1].lower(): r["name"].strip()
        for r in seedfiles.read_csv(Path(get_settings().seed_dir) / "students.csv")
    }
    password_hash = PasswordHash.recommended().hash(get_settings().seed_student_password)
    bind.execute(
        sa.text(
            "INSERT INTO users (email, password_hash, role, name) VALUES (:email, :password_hash, 'student', :name) "
            "ON CONFLICT (email) DO NOTHING"
        ),
        [{"email": e, "password_hash": password_hash, "name": names[e]} for e in sorted(emails)],
    )
    bind.execute(
        sa.text(
            "INSERT INTO students (user_id, roll_no, programme_id, admission_year, current_semester, honours) "
            "SELECT id, :roll_no, :programme_id, :admission_year, :current_semester, :honours "
            "FROM users WHERE email = :email AND role = 'student' "
            "ON CONFLICT DO NOTHING"
        ),
        profiles,
    )
    rows = [r for r in seedfiles.student_courses() if r["roll_no"] in ROLL_NOS]
    if rows:
        bind.execute(
            sa.text(
                "INSERT INTO student_courses (student_id, course_id, semester, attempt, slot_id, grade) "
                "SELECT user_id, :course_id, :semester, :attempt, :slot_id, :grade "
                "FROM students WHERE roll_no = :roll_no "
                "ON CONFLICT DO NOTHING"
            ),
            rows,
        )


def downgrade() -> None:
    # their profile and course rows go with the account (ON DELETE CASCADE)
    emails = [p["email"] for p in _profiles()]
    op.get_bind().execute(
        sa.text("DELETE FROM users WHERE email IN :emails AND role = 'student'").bindparams(sa.bindparam("emails", expanding=True)),
        {"emails": emails},
    )
