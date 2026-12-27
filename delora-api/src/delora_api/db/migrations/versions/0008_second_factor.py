"""a second factor at sign-in (ADR-027)

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-27
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("users") as t:
        t.add_column(sa.Column("totp_secret", sa.String(length=128), nullable=True))
        t.add_column(sa.Column("totp_pending", sa.String(length=128), nullable=True))
        t.add_column(sa.Column("totp_last_step", sa.BigInteger(), nullable=True))
        t.add_column(sa.Column("recovery_codes", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("users") as t:
        for name in ("recovery_codes", "totp_last_step", "totp_pending", "totp_secret"):
            t.drop_column(name)
