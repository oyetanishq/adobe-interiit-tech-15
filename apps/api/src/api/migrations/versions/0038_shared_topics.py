"""Shared topics (docs/roadmap/shared-skills.md): remember which set of merged ids has been applied to stored data.

When topics from several domains are merged into one shared topic, rows saved before the merge still carry the
old ids (answers, weekly checks, circle items, plans, goal ids). At startup api.shared_topics rewrites them to the
current ids, once per set of aliases: `shared_topic_runs` holds a hash of each set it has applied, so a restart
with the same aliases does nothing.

Revision ID: 0038
Revises: 0037
Create Date: 2026-12-04
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0038"
down_revision: str | Sequence[str] | None = "0037"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE shared_topic_runs (
            aliases_hash text PRIMARY KEY,
            aliases      jsonb NOT NULL,
            counts       jsonb NOT NULL,
            applied_at   timestamptz NOT NULL DEFAULT now()
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE shared_topic_runs")
