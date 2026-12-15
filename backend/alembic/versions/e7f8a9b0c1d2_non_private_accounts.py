"""Account non privati: elenco per progetto, tipo di account dichiarato dalla fonte, motivo

- non_private_account: account che il Supervisore dichiara «non privato» per il progetto (coppia
  fonte + account nelle forme normalizzate, categoria obbligatoria, nota, chi e quando). Una sola
  voce per fonte + account in ogni progetto.
- mentions.author_type: tipo di account dichiarato dalla fonte (facoltativo).
- mention_enrichment.non_private_reason: perché l'autore di un post non è un utente privato
  («elenco:<categoria>» o «fonte:<tipo dichiarato>»); vuoto se privato, ente o articolo.
Solo aggiunte: le righe esistenti restano come sono (nessun tipo, nessun motivo: tutti privati come
prima, finché il Supervisore non compila l'elenco e rilancia l'arricchimento).

Revision ID: e7f8a9b0c1d2
Revises: d6e7f8a9b0c1
Create Date: 2026-12-12

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e7f8a9b0c1d2"
down_revision: Union[str, Sequence[str], None] = "d6e7f8a9b0c1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "non_private_account",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("channel", sa.Text(), nullable=False),
        sa.Column("channel_key", sa.Text(), nullable=False),
        sa.Column("handle", sa.Text(), nullable=False),
        sa.Column("handle_key", sa.Text(), nullable=False),
        sa.Column("category", sa.String(16), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_by", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("project_id", "channel_key", "handle_key", name="uq_non_private_account"),
    )
    op.create_index("ix_non_private_account_project_id", "non_private_account", ["project_id"])
    op.add_column("mentions", sa.Column("author_type", sa.Text(), nullable=True))
    op.add_column("mention_enrichment", sa.Column("non_private_reason", sa.String(80), nullable=True))


def downgrade() -> None:
    # senza la colonna del motivo e senza l'elenco restano i soli valori di is_private_user già calcolati
    op.drop_column("mention_enrichment", "non_private_reason")
    op.drop_column("mentions", "author_type")
    op.drop_index("ix_non_private_account_project_id", table_name="non_private_account")
    op.drop_table("non_private_account")
