"""Interview Studio: hints on a coding problem (docs/assessment/ai-interviewer.md, "Hints"). Each hint the student asked for,
written by the model when asked: its number, its text, and when it was given. Each costs part of the problem's score.

Revision ID: 0043
Revises: 0042
Create Date: 2026-12-05
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0043"
down_revision: str | Sequence[str] | None = "0042"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE interview_turns ADD COLUMN hints jsonb NOT NULL DEFAULT '[]'::jsonb")


def downgrade() -> None:
    op.execute("ALTER TABLE interview_turns DROP COLUMN hints")
