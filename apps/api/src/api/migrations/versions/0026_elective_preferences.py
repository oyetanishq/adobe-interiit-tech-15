"""Elective preferences (Semester Planning): a student's ranking of every course on offer for an elective slot.

- elective_preferences: one row per student, term and slot. `ranking` lists the slot's course ids, first choice
  first. Course and slot ids come from the seed catalogue, so they are text, not foreign keys. The ranking only
  records the student's wishes: the roadmap and the record are untouched until the institute allots a course.

Only a new table; no existing row changes.

Revision ID: 0026
Revises: 0025
Create Date: 2026-12-01
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0026"
down_revision: str | Sequence[str] | None = "0025"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE elective_preferences (
            user_id    bigint NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            term_id    text NOT NULL CHECK (length(term_id) BETWEEN 1 AND 40),
            slot_id    text NOT NULL CHECK (length(slot_id) BETWEEN 1 AND 40),
            ranking    text[] NOT NULL CHECK (cardinality(ranking) BETWEEN 1 AND 100),
            updated_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (user_id, term_id, slot_id)
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE elective_preferences")
