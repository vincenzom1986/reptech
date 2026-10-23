"""RepTech ondata 2: esclusioni, topic generali (topic_model_run, general_topic)

Revision ID: s9c0d1e2f3a4
Revises: r8b9c0d1e2f3
Create Date: 2026-09-24

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "s9c0d1e2f3a4"
down_revision: Union[str, Sequence[str], None] = "r8b9c0d1e2f3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("mention_enrichment", sa.Column("excluded_reason", sa.String(16), nullable=True))
    op.add_column("mention_enrichment", sa.Column("topic_general", sa.Integer(), nullable=True))
    op.create_table(
        "topic_model_run",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id"), nullable=False, index=True),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("model_version", sa.Text(), nullable=True),
        sa.Column("params", sa.JSON(), nullable=True),
        sa.Column("n_docs", sa.JSON(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("requested_by", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_topic_model_run_status", "topic_model_run", ["status", "id"])
    op.create_table(
        "general_topic",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id"), nullable=False, index=True),
        sa.Column("run_id", sa.Integer(), sa.ForeignKey("topic_model_run.id"), nullable=False, index=True),
        sa.Column("scope", sa.String(8), nullable=False),
        sa.Column("topic_id", sa.Integer(), nullable=False),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("keywords", sa.JSON(), nullable=True),
        sa.Column("size", sa.Integer(), nullable=False, server_default="0"),
        sa.UniqueConstraint("run_id", "scope", "topic_id", name="uq_general_topic_run"),
    )


def downgrade() -> None:
    op.drop_table("general_topic")
    op.drop_index("ix_topic_model_run_status", table_name="topic_model_run")
    op.drop_table("topic_model_run")
    op.drop_column("mention_enrichment", "topic_general")
    op.drop_column("mention_enrichment", "excluded_reason")
