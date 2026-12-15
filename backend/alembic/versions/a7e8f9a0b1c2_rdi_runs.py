"""Valutazione su dataset (prova RDI): impostazioni, coda dei giri, battito del worker

Solo aggiunte: nessuna tabella esistente modificata.

Revision ID: a7e8f9a0b1c2
Revises: z6d7e8f9a0b1
Create Date: 2026-12-12

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a7e8f9a0b1c2"
down_revision: Union[str, Sequence[str], None] = "z6d7e8f9a0b1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "rdi_settings",
        sa.Column("org_id", sa.Integer(), sa.ForeignKey("organizations.id"), primary_key=True),
        sa.Column("values", sa.JSON(), nullable=True),
        sa.Column("updated_by", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        "rdi_run",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("org_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("label", sa.Text(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("config", sa.JSON(), nullable=True),
        sa.Column("train_name", sa.Text(), nullable=False),
        sa.Column("test_name", sa.Text(), nullable=False),
        sa.Column("taxonomy_name", sa.Text(), nullable=False),
        sa.Column("train_data", sa.LargeBinary(), nullable=False),
        sa.Column("test_data", sa.LargeBinary(), nullable=False),
        sa.Column("taxonomy_data", sa.LargeBinary(), nullable=False),
        sa.Column("progress", sa.JSON(), nullable=True),
        sa.Column("summary", sa.JSON(), nullable=True),
        sa.Column("result_zip", sa.LargeBinary(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("requested_by", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_rdi_run_org_id", "rdi_run", ["org_id"])
    op.create_index("ix_rdi_run_status", "rdi_run", ["status", "id"])
    op.create_table(
        "worker_heartbeat",
        sa.Column("name", sa.String(64), primary_key=True),
        sa.Column("seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("info", sa.JSON(), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("worker_heartbeat")
    op.drop_index("ix_rdi_run_status", table_name="rdi_run")
    op.drop_index("ix_rdi_run_org_id", table_name="rdi_run")
    op.drop_table("rdi_run")
    op.drop_table("rdi_settings")
