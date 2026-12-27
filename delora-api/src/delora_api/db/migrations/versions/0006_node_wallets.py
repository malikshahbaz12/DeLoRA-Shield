"""wallets that belong to the nodes of a live run (ADR-025)

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-27
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import delora_api.db.coltypes

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("live_runs", schema=None) as t:
        t.add_column(
            sa.Column("own_wallets", sa.Boolean(), nullable=False, server_default=sa.false())
        )
        t.add_column(sa.Column("deployment_id", sa.String(length=64), nullable=True))
        t.add_column(sa.Column("commit_seconds", sa.Integer(), nullable=True))
        t.add_column(sa.Column("reveal_seconds", sa.Integer(), nullable=True))
    with op.batch_alter_table("live_nodes", schema=None) as t:
        t.add_column(sa.Column("address", sa.String(length=42), nullable=True))
        t.add_column(
            sa.Column(
                "address_utc", delora_api.db.coltypes.UtcDateTime(timezone=True), nullable=True
            )
        )
        t.create_unique_constraint("uq_live_nodes_run_address", ["run_id", "address"])
    with op.batch_alter_table("chain_wallets", schema=None) as t:
        t.drop_constraint("uq_chain_wallets_address", type_="unique")
        t.create_unique_constraint(
            "uq_chain_wallets_address", ["deployment_id", "run_id", "address"]
        )


def downgrade() -> None:
    with op.batch_alter_table("chain_wallets", schema=None) as t:
        t.drop_constraint("uq_chain_wallets_address", type_="unique")
        t.create_unique_constraint("uq_chain_wallets_address", ["deployment_id", "address"])
    with op.batch_alter_table("live_nodes", schema=None) as t:
        t.drop_constraint("uq_live_nodes_run_address", type_="unique")
        t.drop_column("address_utc")
        t.drop_column("address")
    with op.batch_alter_table("live_runs", schema=None) as t:
        t.drop_column("reveal_seconds")
        t.drop_column("commit_seconds")
        t.drop_column("deployment_id")
        t.drop_column("own_wallets")
