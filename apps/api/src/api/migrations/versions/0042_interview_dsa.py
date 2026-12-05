"""Interview Studio's DSA round (docs/assessment/ai-interviewer.md, "The DSA round"): a fifth kind of interview, `dsa`. Its
choices (topics, level, problems, minutes, explaining) are kept in the session's `parse`, which the plan is made from.

Revision ID: 0042
Revises: 0041
Create Date: 2026-12-05
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0042"
down_revision: str | Sequence[str] | None = "0041"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE interview_sessions DROP CONSTRAINT interview_sessions_mode_check")
    op.execute("ALTER TABLE interview_sessions ADD CONSTRAINT interview_sessions_mode_check CHECK (mode IN ('resume', 'hr', 'jd', 'opportunity', 'dsa'))")


def downgrade() -> None:
    op.execute("DELETE FROM interview_sessions WHERE mode = 'dsa'")
    op.execute("ALTER TABLE interview_sessions DROP CONSTRAINT interview_sessions_mode_check")
    op.execute("ALTER TABLE interview_sessions ADD CONSTRAINT interview_sessions_mode_check CHECK (mode IN ('resume', 'hr', 'jd', 'opportunity'))")
