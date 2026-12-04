"""seed five more students: S1007 to S1011

Revision ID: 0024
Revises: 0023
Create Date: 2026-11-30

This migration loaded five more students from the old seed files. The seed is now one CSV per table in data/seed,
loaded by api.seed after the migrations (api/seed.py), so it does nothing. It stays so the revision chain is unbroken.
"""

from collections.abc import Sequence

revision: str = "0024"
down_revision: str | Sequence[str] | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
