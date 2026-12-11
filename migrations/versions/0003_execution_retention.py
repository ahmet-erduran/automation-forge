"""Record the redaction of terminal execution payloads.

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("executions", sa.Column("redacted_at", sa.DateTime(timezone=True)))
    op.create_index(
        "ix_execution_retention", "executions", ["status", "redacted_at", "finished_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_execution_retention", table_name="executions")
    op.drop_column("executions", "redacted_at")
