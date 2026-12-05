"""Saved opportunities (docs/fork-redesign): the catalogue's bookmark button.

- saved_opportunities: one row per student and catalogue item. The catalogue itself is the seed file
  `data/knowledge_base/opportunities.json`, so the id is text, not a foreign key.

Only a new table; no existing row changes.

Revision ID: 0025
Revises: 0024
Create Date: 2026-11-30
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0025"
down_revision: str | Sequence[str] | None = "0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE saved_opportunities (
            user_id        bigint NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            opportunity_id text NOT NULL CHECK (length(opportunity_id) BETWEEN 1 AND 40),
            saved_at       timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (user_id, opportunity_id)
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE saved_opportunities")
