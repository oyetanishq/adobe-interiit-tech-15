"""seed the academic profile and course record of the seeded students

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-22

Profiles come from the extra columns of seed/students.csv, course rows from seed/student_courses.csv.
A seeded student whose account no longer exists is skipped, along with their course rows.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from api import seedfiles

revision: str = "0006"
down_revision: str | Sequence[str] | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    profiles = seedfiles.student_profiles()
    if profiles:
        bind.execute(
            sa.text(
                "INSERT INTO students (user_id, roll_no, programme_id, admission_year, current_semester, honours) "
                "SELECT id, :roll_no, :programme_id, :admission_year, :current_semester, :honours "
                "FROM users WHERE email = :email AND role = 'student' "
                "ON CONFLICT DO NOTHING"
            ),
            profiles,
        )
    rows = seedfiles.student_courses()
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
    roll_nos = [p["roll_no"] for p in seedfiles.student_profiles()]
    if roll_nos:
        # their student_courses rows go with them (ON DELETE CASCADE)
        op.get_bind().execute(
            sa.text("DELETE FROM students WHERE roll_no IN :roll_nos").bindparams(sa.bindparam("roll_nos", expanding=True)), {"roll_nos": roll_nos}
        )
