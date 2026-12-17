"""add job heartbeat

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-15 00:00:00.000000

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "jobs",
        sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True),
    )
    # In-flight jobs should not look stale the moment this migration lands.
    op.execute("UPDATE jobs SET heartbeat_at = started_at WHERE started_at IS NOT NULL")


def downgrade() -> None:
    op.drop_column("jobs", "heartbeat_at")
