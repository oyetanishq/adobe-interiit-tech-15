"""Several goals at once and consent scopes (strategy B15 and B17, handoff F-064/F-035 and F-082).

- learner_settings.goals: the student's other goals, ranked, besides the primary one in goal_variant_id. Each item
  is {"variant_id", "hard_date", "rank", "share"}; `share` is the part of weekly goal time it gets (the primary
  goal gets the rest). Empty for everyone today, so every existing roadmap is unchanged.
- user_consents: what the student allows Kibo to keep or do, one row per scope. A missing row means the default
  for that scope (see api/consent.py); a row records an explicit choice and when it was made.
  Scopes: memory (long-term buddy memory from chats), proactive (the buddy speaking first in the bell),
  mood (keeping check-in moods and notes beyond the retention window).

Adds a column with a default and a new table; no existing row changes.

Revision ID: 0028
Revises: 0027
Create Date: 2026-12-01
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0028"
down_revision: str | Sequence[str] | None = "0027"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE learner_settings ADD COLUMN goals jsonb NOT NULL DEFAULT '[]'::jsonb CHECK (jsonb_typeof(goals) = 'array')")
    op.execute(
        """
        CREATE TABLE user_consents (
            user_id    bigint NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            scope      text NOT NULL CHECK (scope IN ('memory', 'proactive', 'mood')),
            granted    boolean NOT NULL,
            updated_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (user_id, scope)
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE user_consents")
    op.execute("ALTER TABLE learner_settings DROP COLUMN goals")
