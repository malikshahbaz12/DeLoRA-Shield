"""validators who judge a round again before it is reported (ADR-026)

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-27
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import delora_api.db.coltypes

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _utc(name: str, *, nullable: bool = False) -> sa.Column[object]:
    return sa.Column(name, delora_api.db.coltypes.UtcDateTime(timezone=True), nullable=nullable)


def upgrade() -> None:
    op.create_table(
        "validators",
        sa.Column("address", sa.String(length=42), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("key_sha256", sa.String(length=64), nullable=False),
        _utc("created_utc"),
        _utc("last_seen_utc", nullable=True),
        _utc("revoked_utc", nullable=True),
        sa.PrimaryKeyConstraint("address"),
        sa.UniqueConstraint("name"),
        sa.UniqueConstraint("key_sha256"),
    )
    op.create_table(
        "report_cases",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("chain_round", sa.Integer(), nullable=False),
        sa.Column("chain_id", sa.BigInteger(), nullable=False),
        sa.Column("council", sa.String(length=42), nullable=False),
        sa.Column("number", sa.BigInteger(), nullable=False),
        sa.Column("metrics_hash", sa.String(length=66), nullable=False),
        sa.Column("nodes", sa.JSON(), nullable=False),
        sa.Column("uri", sa.Text(), nullable=False),
        sa.Column("needed", sa.Integer(), nullable=False),
        sa.Column("open", sa.Boolean(), nullable=False),
        _utc("created_utc"),
        sa.ForeignKeyConstraint(["chain_round"], ["chain_rounds.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("chain_round", name="uq_report_cases_round"),
    )
    op.create_table(
        "report_votes",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("case_id", sa.Integer(), nullable=False),
        sa.Column("validator", sa.String(length=42), nullable=False),
        sa.Column("agrees", sa.Boolean(), nullable=False),
        sa.Column("signature", sa.String(length=132), nullable=True),
        sa.Column("note", sa.Text(), nullable=False),
        _utc("voted_utc"),
        sa.ForeignKeyConstraint(["case_id"], ["report_cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["validator"], ["validators.address"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("case_id", "validator", name="uq_report_votes_once"),
    )


def downgrade() -> None:
    for table in ("report_votes", "report_cases", "validators"):
        op.drop_table(table)
