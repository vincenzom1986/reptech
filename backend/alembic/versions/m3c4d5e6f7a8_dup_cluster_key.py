"""dup_cluster_key column + index + backfill

Revision ID: m3c4d5e6f7a8
Revises: l2b3c4d5e6f7
Create Date: 2026-07-13

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "m3c4d5e6f7a8"
down_revision: Union[str, Sequence[str], None] = "l2b3c4d5e6f7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("mentions", sa.Column("dup_cluster_key", sa.Text(), nullable=True))
    op.create_index("ix_mentions_project_dupkey", "mentions", ["project_id", "dup_cluster_key"])
    from app.migrations_support import backfill_dup_cluster_key
    backfill_dup_cluster_key(op.get_bind())


def downgrade() -> None:
    op.drop_index("ix_mentions_project_dupkey", table_name="mentions")
    op.drop_column("mentions", "dup_cluster_key")
