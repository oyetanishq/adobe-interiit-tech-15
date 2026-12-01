"""learner_events: `interest`, one signal of how much the student wants a goal (strategy B15, handoff F-064).

An explicit ranking of goals (weight 3 for the top choice, 1 for another ranked one) or a consented look at a
goal's comparison or opportunities (weight 0.2, at most one a day per goal). api/interest.py turns them into
each goal's interest strength. Kept in the same log, but never passed to the roadmap engine.

Widens a CHECK constraint only; no row changes.

Revision ID: 0029
Revises: 0028
Create Date: 2026-12-01
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0029"
down_revision: str | Sequence[str] | None = "0028"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE learner_events DROP CONSTRAINT learner_events_type_check")
    op.execute(
        "ALTER TABLE learner_events ADD CONSTRAINT learner_events_type_check "
        "CHECK (type IN ('score', 'started', 'finished', 'claim', 'course_block', 'interest'))"
    )


def downgrade() -> None:
    op.execute("DELETE FROM learner_events WHERE type = 'interest'")
    op.execute("ALTER TABLE learner_events DROP CONSTRAINT learner_events_type_check")
    op.execute(
        "ALTER TABLE learner_events ADD CONSTRAINT learner_events_type_check "
        "CHECK (type IN ('score', 'started', 'finished', 'claim', 'course_block'))"
    )
