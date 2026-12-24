"""the chain: what the bridge settles, sends and reads (FR-11, ADR-020)

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-24
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import delora_api.db.coltypes

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _utc(name: str, *, nullable: bool) -> sa.Column[object]:
    return sa.Column(name, delora_api.db.coltypes.UtcDateTime(timezone=True), nullable=nullable)


def _id() -> sa.Column[int]:
    return sa.Column("id", sa.Integer(), autoincrement=True, nullable=False)


def _deployment(*, nullable: bool = False) -> sa.Column[str]:
    return sa.Column("deployment_id", sa.String(length=64), nullable=nullable)


def _of_deployment() -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(["deployment_id"], ["chain_deployments.id"], ondelete="CASCADE")


def _index(table: str, *columns: str) -> None:
    name = f"ix_{table}_{'_'.join(columns)}"
    with op.batch_alter_table(table, schema=None) as batch_op:
        batch_op.create_index(batch_op.f(name), list(columns), unique=False)


def upgrade() -> None:
    op.create_table(
        "chain_deployments",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("chain_id", sa.BigInteger(), nullable=False),
        sa.Column("genesis_hash", sa.String(length=66), nullable=False),
        sa.Column("contracts", sa.JSON(), nullable=False),
        sa.Column("roles", sa.JSON(), nullable=False),
        sa.Column("parameters", sa.JSON(), nullable=False),
        sa.Column("first_block", sa.BigInteger(), nullable=False),
        sa.Column("indexed_block", sa.BigInteger(), nullable=True),
        _utc("first_seen_utc", nullable=False),
        _utc("last_seen_utc", nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    _index("chain_deployments", "last_seen_utc")
    op.create_table(
        "chain_bridges",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("slot", sa.String(length=16), nullable=True),
        sa.Column("hostname", sa.String(length=255), nullable=False),
        sa.Column("pid", sa.Integer(), nullable=False),
        _deployment(nullable=True),
        sa.Column("state", sa.String(length=16), nullable=False),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("settings", sa.JSON(), nullable=False),
        sa.Column("block_number", sa.BigInteger(), nullable=True),
        sa.Column("clock_offset_s", sa.Float(), nullable=True),
        _utc("started_utc", nullable=False),
        _utc("heartbeat_utc", nullable=False),
        _utc("stopped_utc", nullable=True),
        sa.ForeignKeyConstraint(["deployment_id"], ["chain_deployments.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slot"),
    )
    op.create_table(
        "chain_attachments",
        _id(),
        _deployment(),
        sa.Column("run_id", sa.String(length=128), nullable=False),
        sa.Column("source", sa.String(length=8), nullable=False),
        sa.Column("first_round", sa.String(length=32), nullable=True),
        sa.Column("problem", sa.Text(), nullable=True),
        _utc("attached_utc", nullable=False),
        _of_deployment(),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("deployment_id", "run_id", name="uq_chain_attachments_run"),
    )
    _index("chain_attachments", "deployment_id")
    op.create_table(
        "chain_wallets",
        _id(),
        _deployment(),
        sa.Column("run_id", sa.String(length=128), nullable=False),
        sa.Column("client_id", sa.String(length=128), nullable=False),
        sa.Column("address", sa.String(length=42), nullable=False),
        _utc("created_utc", nullable=False),
        _of_deployment(),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("deployment_id", "run_id", "client_id", name="uq_chain_wallets_client"),
        sa.UniqueConstraint("deployment_id", "address", name="uq_chain_wallets_address"),
    )
    _index("chain_wallets", "deployment_id")
    op.create_table(
        "chain_rounds",
        _id(),
        _deployment(),
        sa.Column("run_id", sa.String(length=128), nullable=False),
        sa.Column("round_id", sa.String(length=32), nullable=False),
        sa.Column("model_version", sa.String(length=255), nullable=False),
        sa.Column("chain_round_id", sa.BigInteger(), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("phase", sa.String(length=16), nullable=True),
        sa.Column("outcome", sa.String(length=16), nullable=True),
        sa.Column("verdict_table", sa.Text(), nullable=False),
        sa.Column("table_hash", sa.String(length=66), nullable=False),
        sa.Column("report_hash", sa.String(length=66), nullable=True),
        sa.Column("report_status", sa.String(length=16), nullable=True),
        sa.Column("merged_uri", sa.Text(), nullable=True),
        _utc("commit_deadline_utc", nullable=True),
        _utc("reveal_deadline_utc", nullable=True),
        _utc("report_deadline_utc", nullable=True),
        _utc("dispute_deadline_utc", nullable=True),
        _utc("appeal_deadline_utc", nullable=True),
        sa.Column("burned", sa.String(length=80), nullable=True),
        sa.Column("redistributed", sa.String(length=80), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        _utc("created_utc", nullable=False),
        _utc("updated_utc", nullable=False),
        _utc("settled_utc", nullable=True),
        _of_deployment(),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("deployment_id", "run_id", "round_id", name="uq_chain_rounds_round"),
        sa.UniqueConstraint("deployment_id", "chain_round_id", name="uq_chain_rounds_number"),
    )
    _index("chain_rounds", "deployment_id")
    _index("chain_rounds", "status")
    op.create_table(
        "chain_steps",
        _id(),
        _deployment(),
        sa.Column("run_id", sa.String(length=128), nullable=False),
        sa.Column("round_id", sa.String(length=32), nullable=False),
        sa.Column("step", sa.String(length=24), nullable=False),
        sa.Column("client_id", sa.String(length=128), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("signer", sa.String(length=42), nullable=True),
        sa.Column("nonce", sa.BigInteger(), nullable=True),
        sa.Column("tx_hash", sa.String(length=66), nullable=True),
        sa.Column("earlier_tx", sa.JSON(), nullable=False),
        sa.Column("max_fee_wei", sa.BigInteger(), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        _utc("next_try_utc", nullable=True),
        _utc("sent_utc", nullable=True),
        sa.Column("block_number", sa.BigInteger(), nullable=True),
        sa.Column("gas_used", sa.BigInteger(), nullable=True),
        _utc("created_utc", nullable=False),
        _utc("updated_utc", nullable=False),
        _of_deployment(),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "deployment_id", "run_id", "round_id", "step", "client_id", name="uq_chain_steps_step"
        ),
    )
    _index("chain_steps", "deployment_id")
    _index("chain_steps", "status")
    op.create_table(
        "chain_events",
        _id(),
        _deployment(),
        sa.Column("chain_id", sa.BigInteger(), nullable=False),
        sa.Column("block_number", sa.BigInteger(), nullable=False),
        sa.Column("block_hash", sa.String(length=66), nullable=False),
        _utc("block_time_utc", nullable=False),
        sa.Column("tx_hash", sa.String(length=66), nullable=False),
        sa.Column("log_index", sa.Integer(), nullable=False),
        sa.Column("contract", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("args", sa.JSON(), nullable=False),
        sa.Column("chain_round_id", sa.BigInteger(), nullable=True),
        _of_deployment(),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("deployment_id", "tx_hash", "log_index", name="uq_chain_events_log"),
    )
    with op.batch_alter_table("chain_events", schema=None) as batch_op:
        batch_op.create_index("ix_chain_events_round", ["deployment_id", "chain_round_id"])
        batch_op.create_index(
            "ix_chain_events_block", ["deployment_id", "block_number", "log_index"]
        )
    op.create_table(
        "chain_files",
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("store", sa.String(length=16), nullable=False),
        sa.Column("uri", sa.String(length=255), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        _utc("stored_utc", nullable=False),
        sa.PrimaryKeyConstraint("sha256", "store"),
    )
    op.create_table(
        "bridge_events",
        _id(),
        _utc("ts", nullable=False),
        sa.Column("type", sa.String(length=64), nullable=False),
        sa.Column("experiment", sa.String(length=128), nullable=True),
        sa.Column("round", sa.String(length=32), nullable=True),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    for table in (
        "bridge_events",
        "chain_files",
        "chain_events",
        "chain_steps",
        "chain_rounds",
        "chain_wallets",
        "chain_attachments",
        "chain_bridges",
        "chain_deployments",
    ):
        op.drop_table(table)
