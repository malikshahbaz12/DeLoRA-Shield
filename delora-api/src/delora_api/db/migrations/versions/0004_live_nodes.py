"""live runs: nodes on other computers and the updates they sent (ADR-023)

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-23
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import delora_api.db.coltypes

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _utc(name: str, *, nullable: bool) -> sa.Column[object]:
    return sa.Column(name, delora_api.db.coltypes.UtcDateTime(timezone=True), nullable=nullable)


def upgrade() -> None:
    op.create_table(
        "live_runs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("model", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("policy_file", sa.String(length=128), nullable=False),
        sa.Column("rounds", sa.Integer(), nullable=False),
        sa.Column("current_round", sa.Integer(), nullable=False),
        sa.Column("min_nodes", sa.Integer(), nullable=False),
        sa.Column("close_when_all_sent", sa.Boolean(), nullable=False),
        sa.Column("job_id", sa.String(length=64), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        _utc("created_utc", nullable=False),
        _utc("updated_utc", nullable=False),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "live_nodes",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("run_id", sa.String(length=36), nullable=False),
        sa.Column("node_id", sa.String(length=64), nullable=False),
        sa.Column("key_sha256", sa.String(length=64), nullable=False),
        _utc("created_utc", nullable=False),
        _utc("last_seen_utc", nullable=True),
        _utc("revoked_utc", nullable=True),
        sa.ForeignKeyConstraint(["run_id"], ["live_runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("key_sha256"),
        sa.UniqueConstraint("run_id", "node_id", name="uq_live_nodes_run_node"),
    )
    with op.batch_alter_table("live_nodes", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_live_nodes_run_id"), ["run_id"], unique=False)
    op.create_table(
        "live_updates",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("run_id", sa.String(length=36), nullable=False),
        sa.Column("round_index", sa.Integer(), nullable=False),
        sa.Column("node_id", sa.String(length=64), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("n_samples", sa.Integer(), nullable=False),
        sa.Column("seconds", sa.Float(), nullable=True),
        _utc("received_utc", nullable=False),
        sa.ForeignKeyConstraint(["run_id"], ["live_runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("run_id", "round_index", "node_id", name="uq_live_updates_node_round"),
    )
    with op.batch_alter_table("live_updates", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_live_updates_run_id"), ["run_id"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("live_updates", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_live_updates_run_id"))
    op.drop_table("live_updates")
    with op.batch_alter_table("live_nodes", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_live_nodes_run_id"))
    op.drop_table("live_nodes")
    op.drop_table("live_runs")
