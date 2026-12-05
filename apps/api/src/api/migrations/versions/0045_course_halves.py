"""The student's own split of a course's modules at the mid-sem (docs/roadmap/semester-and-roadmap.md, 4.2).

learner_settings.course_halves: {course_id: {module_id: "before" | "after"}}, the modules the student moved to the
other half of the term. The roadmap engine reads it (roadmap/coverage.py): a moved module is due before that half's
exams. Written only by an accepted `move_course_module` card (api/tools.py).

Revision ID: 0045
Revises: 0044
Create Date: 2026-12-05
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0045"
down_revision: str | Sequence[str] | None = "0044"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE learner_settings ADD COLUMN course_halves jsonb NOT NULL DEFAULT '{}'::jsonb "
        "CHECK (jsonb_typeof(course_halves) = 'object')"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE learner_settings DROP COLUMN course_halves")
