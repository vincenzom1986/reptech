"""Parametri del motore RepTech per progetto (finestre di tempo decise dal Supervisore)

- reptech_params: una riga per progetto con i valori salvati (JSON), chi li ha modificati e quando.
  Un progetto senza riga usa i predefiniti (risposta 7 giorni, reiterazione 7, esito 14).
Solo aggiunte: nessuna tabella esistente modificata.

Revision ID: c5d6e7f8a9b0
Revises: b4c5d6e7f8a9
Create Date: 2026-12-12

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c5d6e7f8a9b0"
down_revision: Union[str, Sequence[str], None] = "b4c5d6e7f8a9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "reptech_params",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("params", sa.JSON(), nullable=False),
        sa.Column("updated_by", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_reptech_params_project_id", "reptech_params", ["project_id"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_reptech_params_project_id", table_name="reptech_params")
    op.drop_table("reptech_params")
