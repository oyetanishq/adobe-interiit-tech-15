"""Every account's email moves to @mycollege.edu (asked for 2026-12-02).

The part before the @ stays: aarav.mehta@example.com becomes aarav.mehta@mycollege.edu. When two accounts share
that part, one already on @mycollege.edu keeps it, then a seeded @example.* one, then the oldest; the others get
the old domain's first word added (admin@iit.com becomes admin.iit@mycollege.edu). Sessions are by user id, so
nobody is logged out. Running it again changes nothing.

Not "my_college.edu": an underscore isn't allowed in a domain, so the app's email check would refuse it.

Revision ID: 0035
Revises: 0034
Create Date: 2026-12-02
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0035"
down_revision: str | Sequence[str] | None = "0034"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        WITH ranked AS (
            SELECT id,
                   split_part(email, '@', 1) AS local,
                   split_part(split_part(email, '@', 2), '.', 1) AS word,
                   row_number() OVER (
                       PARTITION BY split_part(email, '@', 1)
                       ORDER BY split_part(email, '@', 2) = 'mycollege.edu' DESC,
                                split_part(email, '@', 2) LIKE 'example.%' DESC,
                                id
                   ) AS turn
            FROM users
        )
        UPDATE users u
        SET email = CASE WHEN r.turn = 1 THEN r.local ELSE r.local || '.' || r.word END || '@mycollege.edu'
        FROM ranked r
        WHERE u.id = r.id AND u.email NOT LIKE '%@mycollege.edu'
        """
    )


def downgrade() -> None:
    pass  # the old addresses aren't kept, so there is nothing to go back to
