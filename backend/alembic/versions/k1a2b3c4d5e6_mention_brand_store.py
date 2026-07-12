"""mention_brand materialized store

Revision ID: k1a2b3c4d5e6
Revises: j0e1f2a3b4c5
"""
from alembic import op
import sqlalchemy as sa


revision = "k1a2b3c4d5e6"
down_revision = "j0e1f2a3b4c5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "mention_brand",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("mention_id", sa.Integer(), sa.ForeignKey("mentions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("brand_key", sa.Text(), nullable=False),
    )
    op.create_index("ix_mention_brand_project_id", "mention_brand", ["project_id"])
    op.create_index("ix_mention_brand_mention_id", "mention_brand", ["mention_id"])
    op.create_index("ix_mention_brand_project_brand", "mention_brand", ["project_id", "brand_key"])
    op.create_unique_constraint("uq_mention_brand_pair", "mention_brand",
                                ["project_id", "mention_id", "brand_key"])
    op.add_column("index_config", sa.Column("brands_sig", sa.Text(), nullable=True))
    op.add_column("index_config", sa.Column("brand_data_ver", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("index_config", "brand_data_ver")
    op.drop_column("index_config", "brands_sig")
    op.drop_constraint("uq_mention_brand_pair", "mention_brand", type_="unique")
    op.drop_index("ix_mention_brand_project_brand", table_name="mention_brand")
    op.drop_index("ix_mention_brand_mention_id", table_name="mention_brand")
    op.drop_index("ix_mention_brand_project_id", table_name="mention_brand")
    op.drop_table("mention_brand")
