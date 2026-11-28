"""The FORK dashboard: evening check-ins, weekly learning checks, and the dashboard's own small state

- check_ins: one evening reflection per student per (engine) day: how learning felt (mood 0..4, from
  "Draining" to "Great"), an optional note, and why unfinished activities stayed unfinished
  ({entry_id: reason}). The buddy reads the latest ones.
- weekly_checks: one row per topic checked in a week's learning check, with each question's answer and
  explanation so the answer review can be shown again.
- dashboard_state: what the template keeps in one localStorage object (fork.dashboard.v1): grace days and
  streak repairs, activity marks (partly done, skipped), activity feedback, plan adjustments, dismissed
  patterns, snoozed weekly checks and celebrated streak milestones.

Revision ID: 0016
Revises: 0015
Create Date: 2026-11-28
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0016"
down_revision: str | Sequence[str] | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE check_ins (
            user_id    bigint NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            day        date NOT NULL,
            mood       smallint CHECK (mood BETWEEN 0 AND 4),
            note       text NOT NULL DEFAULT '',
            reasons    jsonb NOT NULL DEFAULT '{}',
            done       integer NOT NULL DEFAULT 0,
            total      integer NOT NULL DEFAULT 0,
            at         timestamp NOT NULL,
            PRIMARY KEY (user_id, day)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE weekly_checks (
            user_id    bigint NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            monday     date NOT NULL,
            topic_id   text NOT NULL,
            correct    integer NOT NULL,
            total      integer NOT NULL,
            answers    jsonb NOT NULL,
            at         timestamp NOT NULL,
            PRIMARY KEY (user_id, monday, topic_id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE dashboard_state (
            user_id    bigint PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            data       jsonb NOT NULL DEFAULT '{}'
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE dashboard_state")
    op.execute("DROP TABLE weekly_checks")
    op.execute("DROP TABLE check_ins")
