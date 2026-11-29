"""Chat titles: a student can rename a conversation in My Buddy's list

- chat_sessions.title: the name the student gave it. Null until renamed; the list then shows the first question,
  as before. No existing row changes.

Revision ID: 0020
Revises: 0019
Create Date: 2026-11-29
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0020"
down_revision: str | Sequence[str] | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE chat_sessions ADD COLUMN title text")


def downgrade() -> None:
    op.execute("ALTER TABLE chat_sessions DROP COLUMN title")
