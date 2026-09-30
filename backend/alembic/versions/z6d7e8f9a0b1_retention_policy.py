"""Tempi di conservazione dei dati per progetto (RNF-PRIV-OBB-004)

- retention_policy: mesi di conservazione dei contenuti social/interazioni e degli articoli di
  stampa (NULL = per tutta la durata del contratto), ultimo esito del job di cancellazione.
Solo aggiunte: nessuna tabella esistente modificata.

Revision ID: z6d7e8f9a0b1
Revises: y5c6d7e8f9a0
Create Date: 2026-09-30

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "z6d7e8f9a0b1"
down_revision: Union[str, Sequence[str], None] = "y5c6d7e8f9a0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "retention_policy",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("social_months", sa.Integer(), nullable=True),
        sa.Column("news_months", sa.Integer(), nullable=True),
        sa.Column("updated_by", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_run_result", sa.JSON(), nullable=True),
    )
    op.create_index("ix_retention_policy_project_id", "retention_policy", ["project_id"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_retention_policy_project_id", table_name="retention_policy")
    op.drop_table("retention_policy")
