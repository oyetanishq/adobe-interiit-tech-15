"""SQL case room: the hints a student revealed on a story chapter (docs/assessment/sql-game/sql-case-room.md, decision 3).

One row per hint, in order: step 1 is the chapter's first hint. A hint revealed before the chapter was solved costs
part of the case's display-only score (api/stories.py); `at` is the engine clock, the same as attempts.at.

Revision ID: 0046
Revises: 0045
Create Date: 2026-12-05
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0046"
down_revision: str | Sequence[str] | None = "0045"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE story_hints (
            user_id     bigint NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            question_id text NOT NULL,
            step        int NOT NULL CHECK (step >= 1),
            at          timestamp,
            created_at  timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (user_id, question_id, step)
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE story_hints")
