"""Valutazione su dataset: golden facoltativo per giro (prove interne e «Prova generale»)

Solo aggiunte: due colonne nullable su rdi_run.

Revision ID: b8f9a0b1c2d3
Revises: a7e8f9a0b1c2
Create Date: 2026-12-11

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b8f9a0b1c2d3"
down_revision: Union[str, Sequence[str], None] = "a7e8f9a0b1c2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("rdi_run", sa.Column("golden_name", sa.Text(), nullable=True))
    op.add_column("rdi_run", sa.Column("golden_data", sa.LargeBinary(), nullable=True))


def downgrade() -> None:
    op.drop_column("rdi_run", "golden_data")
    op.drop_column("rdi_run", "golden_name")
