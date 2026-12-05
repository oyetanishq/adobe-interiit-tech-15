"""A revoked MCP token is deleted, not kept (docs/mcp/README.md): revoking removes its row, so the column that marked
a revoked one goes, with any rows it marked.

Revision ID: 0049
Revises: 0048
Create Date: 2026-12-06
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0049"
down_revision: str | Sequence[str] | None = "0048"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("DELETE FROM mcp_tokens WHERE revoked_at IS NOT NULL")
    op.execute("ALTER TABLE mcp_tokens DROP COLUMN revoked_at")


def downgrade() -> None:
    op.execute("ALTER TABLE mcp_tokens ADD COLUMN revoked_at timestamptz")
