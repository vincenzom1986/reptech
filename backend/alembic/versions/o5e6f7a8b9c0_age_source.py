"""age_source column + label existing heuristic

Revision ID: o5e6f7a8b9c0
Revises: n4d5e6f7a8b9
Create Date: 2026-07-13

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "o5e6f7a8b9c0"
down_revision: Union[str, Sequence[str], None] = "n4d5e6f7a8b9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("mentions", sa.Column("age_source", sa.Text(), nullable=True))
    # le stime esistenti sono tutte euristiche (Fase 1): etichettale
    op.execute("UPDATE mentions SET age_source='heuristic' WHERE estimated_age_band IS NOT NULL")


def downgrade() -> None:
    op.drop_column("mentions", "age_source")
