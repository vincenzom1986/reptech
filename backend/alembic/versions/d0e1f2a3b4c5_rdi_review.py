"""Revisione dei casi incerti (Classificazione testi): review e predictions sul giro, tabella delle correzioni

Solo aggiunte: due colonne nullable e una tabella nuova.

Revision ID: d0e1f2a3b4c5
Revises: c9d0e1f2a3b4
Create Date: 2026-12-11

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d0e1f2a3b4c5"
down_revision: Union[str, Sequence[str], None] = "c9d0e1f2a3b4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("rdi_run", sa.Column("review", sa.JSON(), nullable=True))
    op.add_column("rdi_run", sa.Column("predictions", sa.JSON(), nullable=True))
    op.create_table(
        "rdi_correction",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("run_id", sa.Integer(), sa.ForeignKey("rdi_run.id", ondelete="CASCADE"), nullable=False),
        sa.Column("task", sa.String(20), nullable=False),
        sa.Column("post_id", sa.Text(), nullable=False),
        sa.Column("value", sa.JSON(), nullable=False),
        sa.Column("confirmed_model", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("decided_by", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("run_id", "task", "post_id", name="uq_rdi_correction_case"),
    )
    op.create_index("ix_rdi_correction_run_id", "rdi_correction", ["run_id"])


def downgrade() -> None:
    op.drop_index("ix_rdi_correction_run_id", table_name="rdi_correction")
    op.drop_table("rdi_correction")
    op.drop_column("rdi_run", "predictions")
    op.drop_column("rdi_run", "review")
