"""Exam pause: no roadmap tasks around exams (docs/roadmap/exam-pause.md).

One column with the student's settings; every existing student gets the defaults (on, stop 7 days before,
rest 2 days after, ramp back over 5 days). No other rows change.

Revision ID: 0033
Revises: 0032
Create Date: 2026-12-02
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0033"
down_revision: str | Sequence[str] | None = "0032"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE learner_settings ADD COLUMN exam_pause jsonb NOT NULL "
        """DEFAULT '{"on": true, "before": 7, "rest": 2, "ramp": 5}'"""
    )


def downgrade() -> None:
    op.execute("ALTER TABLE learner_settings DROP COLUMN exam_pause")
