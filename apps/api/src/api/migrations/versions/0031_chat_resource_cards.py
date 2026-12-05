"""Chat messages can carry resource cards (the buddy's find_resources tool, docs/roadmap/domain-roadmaps.md).

Adds one nullable column; no rows change.

Revision ID: 0031
Revises: 0030
Create Date: 2026-12-02
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0031"
down_revision: str | Sequence[str] | None = "0030"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # [{title, subtitle, resources: [...]}]: "where to learn it" lists shown under an assistant reply
    op.execute("ALTER TABLE chat_messages ADD COLUMN cards jsonb")


def downgrade() -> None:
    op.execute("ALTER TABLE chat_messages DROP COLUMN cards")
