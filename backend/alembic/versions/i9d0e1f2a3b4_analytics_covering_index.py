"""analytics covering index

Revision ID: i9d0e1f2a3b4
Revises: h8c9d0e1f2a3
"""
from alembic import op
import sqlalchemy as sa


revision = "i9d0e1f2a3b4"
down_revision = "h8c9d0e1f2a3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "ix_mentions_project_analytics_cover",
        "mentions",
        ["project_id", "published_at", "channel"],
        unique=False,
        postgresql_include=[
            "sentiment", "reach", "engagement", "likes", "comments", "shares",
            "author_followers", "post_type",
        ],
        postgresql_where=sa.text("spam IS NOT TRUE AND is_duplicate IS NOT TRUE AND published_at IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("ix_mentions_project_analytics_cover", table_name="mentions")
