"""The student's focus topic: studied now, before the rest of the roadmap (api/roadmap/build.py, focus_set).

`{"topic_id": "...", "since": "YYYY-MM-DD"}`, or NULL. Set and cleared through a preview card (tools.focus_topic);
cleared on its own once the topic is done (engine.save_plan).

Revision ID: 0039
Revises: 0038
Create Date: 2026-12-04
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0039"
down_revision: str | Sequence[str] | None = "0038"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE learner_settings ADD COLUMN focus jsonb")


def downgrade() -> None:
    op.execute("ALTER TABLE learner_settings DROP COLUMN focus")
