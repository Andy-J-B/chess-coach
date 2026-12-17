"""add provider to coach explanations

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-14 00:00:00.000000

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "coach_explanations",
        sa.Column("provider", sa.String(length=32), nullable=True),
    )
    # Before this column existed the coach used Anthropic, except for the
    # deterministic template cache. Rows whose model contains a "/" are most
    # likely from the newer OpenRouter path, but the provider cannot be proven,
    # so label them "legacy" rather than guessing incorrectly.
    op.execute(
        """
        UPDATE coach_explanations
        SET provider = CASE
            WHEN model = 'template' THEN 'template'
            WHEN model LIKE '%/%' THEN 'legacy'
            ELSE 'anthropic'
        END
        """
    )
    op.alter_column("coach_explanations", "provider", nullable=False)


def downgrade() -> None:
    op.drop_column("coach_explanations", "provider")
