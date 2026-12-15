"""Reiterazioni: distinzione tra tutte e quelle sullo stesso argomento

Aggiunge interlocution.reiteration_same_topic. Le reiterazioni già registrate erano tutte sullo
stesso argomento (regola precedente): si marcano come tali. Quelle su argomento diverso compaiono
alla prima ricostruzione delle interlocuzioni del progetto.

Revision ID: f2a3b4c5d6e7
Revises: e1f2a3b4c5d6
Create Date: 2026-12-12

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f2a3b4c5d6e7"
down_revision: Union[str, Sequence[str], None] = "e1f2a3b4c5d6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("interlocution", sa.Column("reiteration_same_topic", sa.Boolean(), nullable=False,
                                             server_default=sa.false()))
    op.execute(sa.text("UPDATE interlocution SET reiteration_same_topic = :t WHERE reiteration_of IS NOT NULL")
               .bindparams(t=True))


def downgrade() -> None:
    op.drop_column("interlocution", "reiteration_same_topic")
