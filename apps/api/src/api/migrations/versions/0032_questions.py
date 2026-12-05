"""The question bank in the database (docs/assessment/question-bank.md).

One row per question, filled from data/knowledge_base/questions/*.jsonl by api.questions.sync at startup (only rows whose
content changed are written). `record` is what the API uses (statement, options, the MCQ answer, the marking
guide: answers never leave the server); `grading` holds the practical grader's rules and files, kept here so the
database has the whole question, though the grader itself reads folders made from the same seed.

Adds a table; no other rows change.

Revision ID: 0032
Revises: 0031
Create Date: 2026-12-02
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0032"
down_revision: str | Sequence[str] | None = "0031"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE questions (
            id          text PRIMARY KEY,
            version     integer NOT NULL,
            hash        text NOT NULL,
            domain      text NOT NULL,
            topic_id    text NOT NULL,
            kind        text NOT NULL CHECK (kind IN ('mcq', 'written', 'practical')),
            software    text NOT NULL,
            level       integer,
            title       text NOT NULL,
            record      jsonb NOT NULL,
            grading     jsonb,
            updated_at  timestamptz NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX questions_topic ON questions (topic_id)")


def downgrade() -> None:
    op.execute("DROP TABLE questions")
