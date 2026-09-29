"""mentions: parent_external_id, thread_id, title (RepTech)

Revision ID: q7a8b9c0d1e2
Revises: p6f7a8b9c0d1
Create Date: 2026-09-24

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "q7a8b9c0d1e2"
down_revision: Union[str, Sequence[str], None] = "p6f7a8b9c0d1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("mentions", sa.Column("parent_external_id", sa.Text(), nullable=True))
    op.add_column("mentions", sa.Column("thread_id", sa.Text(), nullable=True))
    op.add_column("mentions", sa.Column("title", sa.Text(), nullable=True))
    op.create_index("ix_mentions_project_parent", "mentions", ["project_id", "parent_external_id"])


def downgrade() -> None:
    op.drop_index("ix_mentions_project_parent", table_name="mentions")
    op.drop_column("mentions", "title")
    op.drop_column("mentions", "thread_id")
    op.drop_column("mentions", "parent_external_id")
