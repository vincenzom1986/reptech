"""RepTech ondata 3: registro modelli e predizioni per modello

Revision ID: t0d1e2f3a4b5
Revises: s9c0d1e2f3a4
Create Date: 2026-09-25

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "t0d1e2f3a4b5"
down_revision: Union[str, Sequence[str], None] = "s9c0d1e2f3a4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "reptech_model",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id"), nullable=False, index=True),
        sa.Column("version", sa.Text(), nullable=False),
        sa.Column("backend", sa.String(16), nullable=False),
        sa.Column("params", sa.JSON(), nullable=True),
        sa.Column("label", sa.Text(), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("project_id", "version", name="uq_reptech_model_version"),
    )
    op.create_table(
        "mention_prediction",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id"), nullable=False, index=True),
        sa.Column("mention_id", sa.Integer(), sa.ForeignKey("mentions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("model_id", sa.Integer(), sa.ForeignKey("reptech_model.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sentiment_class", sa.String(24), nullable=True),
        sa.Column("sentiment_score", sa.Float(), nullable=True),
        sa.Column("sentiment_rationale", sa.Text(), nullable=True),
        sa.Column("is_interlocution", sa.Boolean(), nullable=True),
        sa.Column("llm_topics", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("mention_id", "model_id", name="uq_mention_prediction_pair"),
    )
    op.create_index("ix_mention_prediction_model", "mention_prediction", ["model_id", "mention_id"])


def downgrade() -> None:
    op.drop_index("ix_mention_prediction_model", table_name="mention_prediction")
    op.drop_table("mention_prediction")
    op.drop_table("reptech_model")
