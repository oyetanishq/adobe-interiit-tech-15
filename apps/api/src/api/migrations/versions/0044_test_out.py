"""Test-out checks after a strongly passed course (docs/roadmap/semester-and-roadmap.md, 3.3).

learner_events: `test_out`, the result of one: the topic, the course's level, and whether it was passed. The roadmap
engine reads it (roadmap/state.py): a pass counts the topic as known up to that level, a fail brings its modules back.
checks: the purpose `testout`, a short check of multiple-choice questions on the whole topic.

Widens two CHECK constraints only; no row changes.

Revision ID: 0044
Revises: 0043
Create Date: 2026-12-05
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0044"
down_revision: str | Sequence[str] | None = "0043"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

EVENTS = "'score', 'started', 'finished', 'claim', 'course_block', 'interest'"
PURPOSES = "'daily', 'weekly', 'recheck', 'checkpoint', 'prove', 'practice'"


def _set(table: str, column: str, values: str) -> None:
    op.execute(f"ALTER TABLE {table} DROP CONSTRAINT {table}_{column}_check")
    op.execute(f"ALTER TABLE {table} ADD CONSTRAINT {table}_{column}_check CHECK ({column} IN ({values}))")


def upgrade() -> None:
    _set("learner_events", "type", f"{EVENTS}, 'test_out'")
    _set("checks", "purpose", f"{PURPOSES}, 'testout'")


def downgrade() -> None:
    op.execute("DELETE FROM learner_events WHERE type = 'test_out'")
    op.execute("DELETE FROM checks WHERE purpose = 'testout'")
    _set("learner_events", "type", EVENTS)
    _set("checks", "purpose", PURPOSES)
