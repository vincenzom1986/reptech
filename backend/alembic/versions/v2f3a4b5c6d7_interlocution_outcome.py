"""Esito delle interlocuzioni (outcome, risoluzione, passaggio in privato)

Revision ID: v2f3a4b5c6d7
Revises: u1e2f3a4b5c6
Create Date: 2026-09-25

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "v2f3a4b5c6d7"
down_revision: Union[str, Sequence[str], None] = "u1e2f3a4b5c6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("interlocution", sa.Column("outcome", sa.String(16), nullable=True))
    op.add_column("interlocution", sa.Column("outcome_mention_id", sa.Integer(), nullable=True))
    op.create_foreign_key("fk_interlocution_outcome_mention", "interlocution", "mentions",
                          ["outcome_mention_id"], ["id"], ondelete="SET NULL")
    op.add_column("interlocution", sa.Column("outcome_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("interlocution", sa.Column("resolution_minutes", sa.Float(), nullable=True))
    op.add_column("interlocution", sa.Column("private_handoff", sa.Boolean(), nullable=False,
                                             server_default=sa.false()))


def downgrade() -> None:
    op.drop_column("interlocution", "private_handoff")
    op.drop_column("interlocution", "resolution_minutes")
    op.drop_column("interlocution", "outcome_at")
    op.drop_constraint("fk_interlocution_outcome_mention", "interlocution", type_="foreignkey")
    op.drop_column("interlocution", "outcome_mention_id")
    op.drop_column("interlocution", "outcome")
