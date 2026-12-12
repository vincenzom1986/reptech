"""Tre tempi dell'interlocuzione: intervento, risoluzione dell'ente, conferma dell'utente

Aggiunge a interlocution l'intervento dell'ente (contenuto, data, minuti) e le due componenti del
tempo di risoluzione (dichiarata dall'ente, confermata dall'utente). Colonne vuote finché non si
ricostruiscono le interlocuzioni del progetto («Ricalcola»); resolution_minutes non cambia.

Revision ID: a3b4c5d6e7f8
Revises: f2a3b4c5d6e7
Create Date: 2026-12-12

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a3b4c5d6e7f8"
down_revision: Union[str, Sequence[str], None] = "f2a3b4c5d6e7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("interlocution", sa.Column("intervention_mention_id", sa.Integer(), nullable=True))
    op.create_foreign_key("fk_interlocution_intervention_mention", "interlocution", "mentions",
                          ["intervention_mention_id"], ["id"], ondelete="SET NULL")
    op.add_column("interlocution", sa.Column("intervention_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("interlocution", sa.Column("intervention_minutes", sa.Float(), nullable=True))
    op.add_column("interlocution", sa.Column("entity_resolution_minutes", sa.Float(), nullable=True))
    op.add_column("interlocution", sa.Column("user_confirmation_minutes", sa.Float(), nullable=True))


def downgrade() -> None:
    op.drop_column("interlocution", "user_confirmation_minutes")
    op.drop_column("interlocution", "entity_resolution_minutes")
    op.drop_column("interlocution", "intervention_minutes")
    op.drop_column("interlocution", "intervention_at")
    op.drop_constraint("fk_interlocution_intervention_mention", "interlocution", type_="foreignkey")
    op.drop_column("interlocution", "intervention_mention_id")
