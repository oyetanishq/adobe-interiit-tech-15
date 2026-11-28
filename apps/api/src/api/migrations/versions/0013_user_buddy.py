"""users: `buddy`, the companion character a student picked (FORK redesign)

One of penguin, rabbit, fox, dragon, owl, cat. Pip the penguin is the default.

Revision ID: 0013
Revises: 0012
Create Date: 2026-11-28
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0013"
down_revision: str | Sequence[str] | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE users ADD COLUMN buddy text NOT NULL DEFAULT 'penguin' "
        "CHECK (buddy IN ('penguin', 'rabbit', 'fox', 'dragon', 'owl', 'cat'))"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE users DROP COLUMN buddy")
