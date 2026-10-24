"""backfill datasets.source_tool from filename / raw keys

Revision ID: dd4e5f6a7b8c
Revises: cc3d4e5f6a7b
Create Date: 2026-10-24

"""
from alembic import op

revision = "dd4e5f6a7b8c"
down_revision = "cc3d4e5f6a7b"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from app.migrations_support import backfill_dataset_source_tool
    backfill_dataset_source_tool(op.get_bind())


def downgrade() -> None:
    pass
