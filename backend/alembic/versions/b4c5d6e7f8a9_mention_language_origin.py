"""Origine della lingua del contenuto: indicata dalla fonte o dedotta dal testo

Aggiunge mention_enrichment.language_origin ("fonte" | "dedotta" | vuoto). I contenuti che hanno
già una lingua l'hanno ricevuta dalla fonte: si marcano «fonte». Gli altri restano vuoti finché
l'arricchimento del progetto («Ricalcola») non deduce la lingua dal testo.

Revision ID: b4c5d6e7f8a9
Revises: a3b4c5d6e7f8
Create Date: 2026-12-12

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b4c5d6e7f8a9"
down_revision: Union[str, Sequence[str], None] = "a3b4c5d6e7f8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("mention_enrichment", sa.Column("language_origin", sa.String(8), nullable=True))
    op.execute(sa.text(
        "UPDATE mention_enrichment SET language_origin = :o WHERE mention_id IN "
        "(SELECT id FROM mentions WHERE language IS NOT NULL AND TRIM(language) <> '')").bindparams(o="fonte"))


def downgrade() -> None:
    # la lingua dedotta resta in mentions.language: senza la colonna non si distingue più da quella della fonte
    op.drop_column("mention_enrichment", "language_origin")
