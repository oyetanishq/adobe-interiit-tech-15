"""attempts: `language`, the programming language of a coding-task attempt (cpp or python)

Null for everything else and for attempts made before students could choose.

Revision ID: 0012
Revises: 0011
Create Date: 2026-11-28
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0012"
down_revision: str | Sequence[str] | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE attempts ADD COLUMN language text")


def downgrade() -> None:
    op.execute("ALTER TABLE attempts DROP COLUMN language")
