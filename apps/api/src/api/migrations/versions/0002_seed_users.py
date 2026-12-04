"""seed an admin and the students from seed/students.csv

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-14

This migration loaded the admin and the student accounts from the old seed files. The seed is now one CSV per table in
data/seed, loaded by api.seed after the migrations (api/seed.py), so it does nothing. It stays so the revision chain
is unbroken.
"""

from collections.abc import Sequence

revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
