"""seed the course catalogue and the grade scale

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-22

Departments and programmes come from seed/departments.csv and seed/programmes.csv. Courses and the grade
scale come from the roadmap engine's courses.csv and rules.json (CATALOGUE_DIR).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from api import seedfiles

revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    bind.execute(sa.text("INSERT INTO departments (id, name) VALUES (:id, :name)"), seedfiles.departments())
    bind.execute(
        sa.text("INSERT INTO programmes (id, name, degree, department_id, semesters) VALUES (:id, :name, :degree, :department_id, :semesters)"),
        seedfiles.programmes(),
    )
    bind.execute(
        sa.text(
            "INSERT INTO courses (id, programme_id, semester, name, ltp, credits, kind, slots, streams) "
            "VALUES (:id, :programme_id, :semester, :name, :ltp, :credits, :kind, :slots, :streams)"
        ),
        seedfiles.courses(),
    )
    bind.execute(
        sa.text("INSERT INTO grade_scale (grade, points, passes, position) VALUES (:grade, :points, :passes, :position)"),
        seedfiles.grade_scale(),
    )


def downgrade() -> None:
    op.execute("DELETE FROM grade_scale")
    op.execute("DELETE FROM courses")
    op.execute("DELETE FROM programmes")
    op.execute("DELETE FROM departments")
