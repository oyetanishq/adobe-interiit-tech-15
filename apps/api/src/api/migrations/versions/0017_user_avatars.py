"""Profile photos: one small square image per user, stored in Postgres (docs/fork-redesign, Phase 2).

The API re-encodes every upload to a 256×256 WebP (about 15-30 KB), so the table stays small and nothing the
browser sent, such as photo metadata, is kept. A user's photo goes with the user.

Revision ID: 0017
Revises: 0016
Create Date: 2026-11-29
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0017"
down_revision: str | Sequence[str] | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE user_avatars (
            user_id      bigint PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            image        bytea NOT NULL,
            content_type text NOT NULL,
            updated_at   timestamptz NOT NULL DEFAULT now()
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE user_avatars")
