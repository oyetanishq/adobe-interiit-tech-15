"""attempts: rename `praxis_token` to `grader_token`, the submission token from the practical grader

Revision ID: 0010
Revises: 0009
Create Date: 2026-11-27
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0010"
down_revision: str | Sequence[str] | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE attempts RENAME COLUMN praxis_token TO grader_token")


def downgrade() -> None:
    op.execute("ALTER TABLE attempts RENAME COLUMN grader_token TO praxis_token")
