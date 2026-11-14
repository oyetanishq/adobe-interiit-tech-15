"""seed an admin and the students from seed/students.csv

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-14

The admin comes from SEED_ADMIN_* settings; students from seed/students.csv (name,email), all with
SEED_STUDENT_PASSWORD. Accounts whose email already exists are left untouched.
"""

import csv
from collections.abc import Sequence
from pathlib import Path

import sqlalchemy as sa
from alembic import op
from pwdlib import PasswordHash
from pydantic.networks import validate_email

from api.config import get_settings

revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _email(value: str) -> str:
    # The same normalisation the API applies, so seeded accounts can log in; a typo fails the migration
    return validate_email(value)[1].lower()


def _accounts() -> list[dict[str, str]]:
    """(name, email, role, password) for every seeded account."""
    settings = get_settings()
    accounts = [
        {"name": settings.seed_admin_name, "email": _email(settings.seed_admin_email), "role": "admin", "password": settings.seed_admin_password}
    ]
    with open(Path(settings.seed_dir) / "students.csv", newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            accounts.append({"name": row["name"].strip(), "email": _email(row["email"]), "role": "student", "password": settings.seed_student_password})
    return accounts


def upgrade() -> None:
    hasher = PasswordHash.recommended()
    rows = [{"name": a["name"], "email": a["email"], "role": a["role"], "password_hash": hasher.hash(a["password"])} for a in _accounts()]
    op.get_bind().execute(
        sa.text(
            "INSERT INTO users (email, password_hash, role, name) VALUES (:email, :password_hash, :role, :name) "
            "ON CONFLICT (email) DO NOTHING"
        ),
        rows,
    )


def downgrade() -> None:
    emails = [a["email"] for a in _accounts()]
    op.get_bind().execute(sa.text("DELETE FROM users WHERE email IN :emails").bindparams(sa.bindparam("emails", expanding=True)), {"emails": emails})
