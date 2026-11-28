"""learner_settings.preference_notes: what the student told their buddy during onboarding

{"learning": "...", "practice": "...", "avoid": [...]}: free-text notes on how they like to learn and
practise, and formats or habits to avoid (the template's "Tell your buddy" dialogs).

Revision ID: 0015
Revises: 0014
Create Date: 2026-11-28
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0015"
down_revision: str | Sequence[str] | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE learner_settings ADD COLUMN preference_notes jsonb NOT NULL DEFAULT '{}'")


def downgrade() -> None:
    op.execute("ALTER TABLE learner_settings DROP COLUMN preference_notes")
