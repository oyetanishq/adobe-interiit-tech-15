"""attempts: a `run` context for code runs from the editor (sample tests only, never counted as evidence)

Revision ID: 0008
Revises: 0007
Create Date: 2026-11-27
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0008"
down_revision: str | Sequence[str] | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE attempts DROP CONSTRAINT attempts_context_check")
    op.execute(
        "ALTER TABLE attempts ADD CONSTRAINT attempts_context_check "
        "CHECK (context IN ('diagnostic', 'practice', 'checkpoint', 'verify', 'run'))"
    )


def downgrade() -> None:
    op.execute("DELETE FROM attempts WHERE context = 'run'")
    op.execute("ALTER TABLE attempts DROP CONSTRAINT attempts_context_check")
    op.execute(
        "ALTER TABLE attempts ADD CONSTRAINT attempts_context_check "
        "CHECK (context IN ('diagnostic', 'practice', 'checkpoint', 'verify'))"
    )
