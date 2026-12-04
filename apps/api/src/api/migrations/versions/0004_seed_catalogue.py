"""seed the course catalogue and the grade scale

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-22

This migration loaded the departments, programmes, courses and grade scale from the old seed files. The seed is now
one CSV per table in data/seed, loaded by api.seed after the migrations (api/seed.py), so it does nothing. It stays so
the revision chain is unbroken.
"""

from collections.abc import Sequence

revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
