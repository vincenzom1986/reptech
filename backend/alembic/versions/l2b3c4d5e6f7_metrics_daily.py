"""metrics_daily aggregate store

Revision ID: l2b3c4d5e6f7
Revises: k1a2b3c4d5e6
"""
from alembic import op
import sqlalchemy as sa

revision = "l2b3c4d5e6f7"
down_revision = "k1a2b3c4d5e6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "metrics_daily",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("day", sa.Text(), nullable=True),
        sa.Column("channel", sa.Text(), nullable=True),
        sa.Column("mention_count", sa.Integer(), nullable=False),
        sa.Column("pos_count", sa.Integer(), nullable=False),
        sa.Column("neu_count", sa.Integer(), nullable=False),
        sa.Column("neg_count", sa.Integer(), nullable=False),
        sa.Column("unk_count", sa.Integer(), nullable=False),
        sa.Column("sent_sum", sa.Float(), nullable=False),
        sa.Column("sent_cnt", sa.Integer(), nullable=False),
        sa.Column("reach_sum", sa.BigInteger(), nullable=False),
        sa.Column("engagement_sum", sa.Float(), nullable=False),
        sa.Column("interactions_sum", sa.Float(), nullable=False),
    )
    op.create_index("ix_metrics_daily_project_id", "metrics_daily", ["project_id"])
    op.create_index("ix_metrics_daily_project_day", "metrics_daily", ["project_id", "day"])
    op.create_unique_constraint("uq_metrics_daily_key", "metrics_daily", ["project_id", "day", "channel"])
    op.add_column("index_config", sa.Column("metrics_daily_ver", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("index_config", "metrics_daily_ver")
    op.drop_constraint("uq_metrics_daily_key", "metrics_daily", type_="unique")
    op.drop_index("ix_metrics_daily_project_day", table_name="metrics_daily")
    op.drop_index("ix_metrics_daily_project_id", table_name="metrics_daily")
    op.drop_table("metrics_daily")
