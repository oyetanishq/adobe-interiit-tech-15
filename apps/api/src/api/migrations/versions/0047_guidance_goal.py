"""A guidance-only goal beside (or instead of) the tracked goal (docs/guidance-goals/README.md, B2).

learner_settings.guidance_goal holds one id from data/knowledge_base/guidance/goals.json ("guide:upsc_cse"), or NULL.
The ids are checked by the app, not by the database: the goals live in the knowledge base files.

Revision ID: 0047
Revises: 0046
Create Date: 2026-12-06
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0047"
down_revision: str | Sequence[str] | None = "0046"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE learner_settings ADD COLUMN guidance_goal text CHECK (guidance_goal LIKE 'guide:%')")


def downgrade() -> None:
    op.execute("ALTER TABLE learner_settings DROP COLUMN guidance_goal")
