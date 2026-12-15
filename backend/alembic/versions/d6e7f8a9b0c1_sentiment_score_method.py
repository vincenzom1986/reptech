"""Metodo con cui è stato ottenuto lo score di sentiment (RF-SOCIAL-OBB-010)

Aggiunge sentiment_score_method a mention_enrichment e a mention_prediction: "modello" (score
proposto dal modello linguistico), "valore_atteso" (valore atteso sulle probabilità delle cinque
classi), "classe" (valore fisso della classe). Fino a oggi lo score è sempre stato il valore fisso
della classe: le righe che hanno già uno score ricevono «classe» e lo conservano finché il contenuto
non viene riclassificato.

Revision ID: d6e7f8a9b0c1
Revises: c5d6e7f8a9b0
Create Date: 2026-12-12

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d6e7f8a9b0c1"
down_revision: Union[str, Sequence[str], None] = "c5d6e7f8a9b0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLES = ("mention_enrichment", "mention_prediction")


def upgrade() -> None:
    for table in TABLES:
        op.add_column(table, sa.Column("sentiment_score_method", sa.String(16), nullable=True))
        op.execute(sa.text(f"UPDATE {table} SET sentiment_score_method = :m "
                           "WHERE sentiment_score IS NOT NULL").bindparams(m="classe"))


def downgrade() -> None:
    # lo score resta com'è: senza la colonna non si distingue più come è stato ottenuto
    for table in TABLES:
        op.drop_column(table, "sentiment_score_method")
