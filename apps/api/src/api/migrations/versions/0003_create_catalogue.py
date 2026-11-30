"""create the course catalogue tables

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-22
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE departments (
            id   text PRIMARY KEY,
            name text NOT NULL
        )
        """
    )
    op.execute(
        """
        CREATE TABLE programmes (
            id            text PRIMARY KEY,
            name          text NOT NULL,
            degree        text NOT NULL,
            department_id text NOT NULL REFERENCES departments(id),
            semesters     smallint NOT NULL CHECK (semesters >= 1)
        )
        """
    )
    # Same columns as the roadmap engine's courses.csv.
    # kind: core (everyone takes it), slot (an elective slot), option (a course that can fill a slot),
    # honours and conditional (taken by some students), activity and summer (no self-study share).
    op.execute(
        """
        CREATE TABLE courses (
            id           text PRIMARY KEY,
            programme_id text NOT NULL REFERENCES programmes(id),
            semester     smallint NOT NULL CHECK (semester >= 1),
            name         text NOT NULL,
            ltp          text NOT NULL DEFAULT '',
            credits      smallint NOT NULL CHECK (credits >= 0),
            kind         text NOT NULL CHECK (kind IN ('core', 'slot', 'option', 'honours', 'conditional', 'activity', 'summer')),
            slots        text[] NOT NULL DEFAULT '{}',
            streams      text[] NOT NULL DEFAULT '{}'
        )
        """
    )
    # points is NULL for pass/fail grades (S, X): they pass or fail a course but stay out of SGPA and CGPA
    op.execute(
        """
        CREATE TABLE grade_scale (
            grade    text PRIMARY KEY,
            points   smallint CHECK (points >= 0),
            passes   boolean NOT NULL,
            position smallint NOT NULL
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE grade_scale")
    op.execute("DROP TABLE courses")
    op.execute("DROP TABLE programmes")
    op.execute("DROP TABLE departments")
