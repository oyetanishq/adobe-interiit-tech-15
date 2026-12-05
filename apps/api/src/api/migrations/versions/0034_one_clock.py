"""One clock: the app runs on the real date (docs/roadmap/one-clock.md).

Drops the demo clock's per-student offset. Every student's "today" is the real date from now on.

Revision ID: 0034
Revises: 0033
Create Date: 2026-12-02
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0034"
down_revision: str | Sequence[str] | None = "0033"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE learner_settings DROP COLUMN clock_offset_days")


def downgrade() -> None:
    op.execute("ALTER TABLE learner_settings ADD COLUMN clock_offset_days integer NOT NULL DEFAULT 0")
