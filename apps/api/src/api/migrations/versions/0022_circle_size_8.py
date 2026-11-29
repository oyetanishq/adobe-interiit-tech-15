"""Study Circles: a circle can have up to 8 seats (was 6)

- circles.size: 3 to 8. Existing circles keep their size; only the upper limit changes.

Revision ID: 0022
Revises: 0021
Create Date: 2026-11-30
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0022"
down_revision: str | Sequence[str] | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE circles DROP CONSTRAINT circles_size_check")
    op.execute("ALTER TABLE circles ADD CONSTRAINT circles_size_check CHECK (size BETWEEN 3 AND 8)")


def downgrade() -> None:
    # Fails if a circle has more than 6 seats; shrink those first
    op.execute("ALTER TABLE circles DROP CONSTRAINT circles_size_check")
    op.execute("ALTER TABLE circles ADD CONSTRAINT circles_size_check CHECK (size BETWEEN 3 AND 6)")
