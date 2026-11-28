"""learner_settings: what the FORK onboarding asks for (docs/fork-redesign, Phase 1)

- overall_level: how the student places themselves (beginner, intermediate, advanced)
- skill_confidence: per goal skill, 0 (not explored) to 4 (can teach others); a skill left out is "not sure".
  The engine keeps reading self_rating (new/some/confident), which onboarding derives from this.
- learning_formats: how they like to learn (video lectures, docs, ...)
- practice_types: how they like to practise (coding problems, projects, ...)
- practice_style: hints, difficulty and session length

Revision ID: 0014
Revises: 0013
Create Date: 2026-11-28
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0014"
down_revision: str | Sequence[str] | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE learner_settings
            ADD COLUMN overall_level    text CHECK (overall_level IN ('beginner', 'intermediate', 'advanced')),
            ADD COLUMN skill_confidence jsonb NOT NULL DEFAULT '{}',
            ADD COLUMN learning_formats text[] NOT NULL DEFAULT '{}',
            ADD COLUMN practice_types   text[] NOT NULL DEFAULT '{}',
            ADD COLUMN practice_style   jsonb NOT NULL DEFAULT '{}'
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE learner_settings
            DROP COLUMN overall_level, DROP COLUMN skill_confidence, DROP COLUMN learning_formats,
            DROP COLUMN practice_types, DROP COLUMN practice_style
        """
    )
