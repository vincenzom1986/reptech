"""Tono dei post RepTech (RF-SOCIAL-QUAL-001): tono, confidenza, evidenze, affinamento del sentiment

Revision ID: w3a4b5c6d7e8
Revises: v2f3a4b5c6d7
Create Date: 2026-09-25

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "w3a4b5c6d7e8"
down_revision: Union[str, Sequence[str], None] = "v2f3a4b5c6d7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TABLES = ("mention_enrichment", "mention_prediction")


def upgrade() -> None:
    for t in _TABLES:
        op.add_column(t, sa.Column("tone", sa.String(24), nullable=True))
        op.add_column(t, sa.Column("tone_confidence", sa.Float(), nullable=True))
        op.add_column(t, sa.Column("tone_evidence", sa.JSON(), nullable=True))
        op.add_column(t, sa.Column("tone_source", sa.String(64), nullable=True))
        op.add_column(t, sa.Column("sentiment_refined_from", sa.String(24), nullable=True))


def downgrade() -> None:
    for t in _TABLES:
        for c in ("sentiment_refined_from", "tone_source", "tone_evidence", "tone_confidence", "tone"):
            op.drop_column(t, c)
