"""seed the academic profile and course record of the seeded students

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-22

This migration loaded the students' profiles and course records from the old seed files. The seed is now one CSV per
table in data/seed, loaded by api.seed after the migrations (api/seed.py), so it does nothing. It stays so the
revision chain is unbroken.
"""

from collections.abc import Sequence

revision: str = "0006"
down_revision: str | Sequence[str] | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
