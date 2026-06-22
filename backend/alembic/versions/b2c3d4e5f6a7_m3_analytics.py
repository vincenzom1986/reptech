"""m3 analytics: index_config + indice composito mentions

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
"""
from alembic import op
import sqlalchemy as sa

revision = "b2c3d4e5f6a7"
down_revision = "a1b2c3d4e5f6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "index_config",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("config", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id"),
    )
    op.create_index(op.f("ix_index_config_project_id"), "index_config", ["project_id"], unique=False)
    op.create_index("ix_mentions_project_published_channel", "mentions", ["project_id", "published_at", "channel"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_mentions_project_published_channel", table_name="mentions")
    op.drop_index(op.f("ix_index_config_project_id"), table_name="index_config")
    op.drop_table("index_config")
