"""dashboard query indexes

Revision ID: h8c9d0e1f2a3
Revises: d40e1b901590
"""
from alembic import op


revision = "h8c9d0e1f2a3"
down_revision = "d40e1b901590"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "ix_mentions_project_published_id",
        "mentions",
        ["project_id", "published_at", "id"],
        unique=False,
    )
    op.create_index(
        "ix_mentions_project_channel_published_id",
        "mentions",
        ["project_id", "channel", "published_at", "id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_mentions_project_channel_published_id", table_name="mentions")
    op.drop_index("ix_mentions_project_published_id", table_name="mentions")
