"""RepTech: dictionary_upload, supervised_entity, entity_stats, mention_entity, mention_enrichment, interlocution

Revision ID: r8b9c0d1e2f3
Revises: q7a8b9c0d1e2
Create Date: 2026-09-24

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "r8b9c0d1e2f3"
down_revision: Union[str, Sequence[str], None] = "q7a8b9c0d1e2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "dictionary_upload",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id"), nullable=False, index=True),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("filename", sa.Text(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("note", sa.String(200), nullable=True),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("user_label", sa.Text(), nullable=True),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("errors", sa.JSON(), nullable=True),
        sa.Column("applied_now", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_dictionary_upload_project_kind", "dictionary_upload", ["project_id", "kind", "effective_from"])
    op.create_table(
        "supervised_entity",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id"), nullable=False, index=True),
        sa.Column("upload_id", sa.Integer(), sa.ForeignKey("dictionary_upload.id"), nullable=False, index=True),
        sa.Column("entity_key", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("vat", sa.Text(), nullable=True),
        sa.Column("abi", sa.Text(), nullable=True),
        sa.Column("category", sa.Text(), nullable=True),
        sa.Column("accounts", sa.JSON(), nullable=False),
        sa.Column("keywords", sa.JSON(), nullable=False),
        sa.UniqueConstraint("upload_id", "entity_key", name="uq_supervised_entity_version"),
    )
    op.create_table(
        "entity_stats",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id"), nullable=False, index=True),
        sa.Column("entity_key", sa.Text(), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        *[sa.Column(c, sa.Float(), nullable=True)
          for c in ("reclami", "esposti", "ricorsi_abf", "rapporti", "finanziamenti", "raccolta")],
        sa.UniqueConstraint("project_id", "entity_key", "year", name="uq_entity_stats_year"),
    )
    op.create_table(
        "mention_entity",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id"), nullable=False, index=True),
        sa.Column("mention_id", sa.Integer(), sa.ForeignKey("mentions.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("entity_key", sa.Text(), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("is_target", sa.Boolean(), nullable=False),
        sa.Column("upload_id", sa.Integer(), sa.ForeignKey("dictionary_upload.id"), nullable=True),
        sa.UniqueConstraint("mention_id", "entity_key", name="uq_mention_entity_pair"),
    )
    op.create_index("ix_mention_entity_project_entity", "mention_entity", ["project_id", "entity_key"])
    op.create_table(
        "mention_enrichment",
        sa.Column("mention_id", sa.Integer(), sa.ForeignKey("mentions.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id"), nullable=False, index=True),
        sa.Column("source_type", sa.String(8), nullable=False),
        sa.Column("author_role", sa.String(8), nullable=False),
        sa.Column("author_entity", sa.Text(), nullable=True),
        sa.Column("is_private_user", sa.Boolean(), nullable=False),
        sa.Column("target_entity", sa.Text(), nullable=True),
        sa.Column("mention_kind", sa.String(16), nullable=True),
        sa.Column("sentiment_class", sa.String(24), nullable=True),
        sa.Column("sentiment_score", sa.Float(), nullable=True),
        sa.Column("sentiment_rationale", sa.Text(), nullable=True),
        sa.Column("is_interlocution", sa.Boolean(), nullable=True),
        sa.Column("topic_primary", sa.Text(), nullable=True),
        sa.Column("topics", sa.JSON(), nullable=True),
        sa.Column("topic_evidence", sa.JSON(), nullable=True),
        sa.Column("model_versions", sa.JSON(), nullable=True),
        sa.Column("classified_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_mention_enrichment_project_inter", "mention_enrichment", ["project_id", "is_interlocution"])
    op.create_index("ix_mention_enrichment_project_target", "mention_enrichment", ["project_id", "target_entity"])
    op.create_table(
        "interlocution",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id"), nullable=False, index=True),
        sa.Column("mention_id", sa.Integer(), sa.ForeignKey("mentions.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("entity_key", sa.Text(), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("response_mention_id", sa.Integer(), sa.ForeignKey("mentions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("response_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("response_minutes", sa.Float(), nullable=True),
        sa.Column("match_method", sa.String(16), nullable=False),
        sa.Column("reiteration_of", sa.Integer(), nullable=True),
    )
    op.create_index("ix_interlocution_project_entity_opened", "interlocution", ["project_id", "entity_key", "opened_at"])


def downgrade() -> None:
    for t in ("interlocution", "mention_enrichment", "mention_entity", "entity_stats", "supervised_entity",
              "dictionary_upload"):
        op.drop_table(t)
