"""learner_events: `course_block`, a semester self-study block the student marked done

Kept in the same log for history, but never passed to the roadmap engine (it has no such event).

Revision ID: 0009
Revises: 0008
Create Date: 2026-11-27
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0009"
down_revision: str | Sequence[str] | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE learner_events DROP CONSTRAINT learner_events_type_check")
    op.execute(
        "ALTER TABLE learner_events ADD CONSTRAINT learner_events_type_check "
        "CHECK (type IN ('score', 'started', 'finished', 'claim', 'course_block'))"
    )


def downgrade() -> None:
    op.execute("DELETE FROM learner_events WHERE type = 'course_block'")
    op.execute("ALTER TABLE learner_events DROP CONSTRAINT learner_events_type_check")
    op.execute(
        "ALTER TABLE learner_events ADD CONSTRAINT learner_events_type_check "
        "CHECK (type IN ('score', 'started', 'finished', 'claim'))"
    )
