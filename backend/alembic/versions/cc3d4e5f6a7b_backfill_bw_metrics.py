"""backfill reach/followers/interactions of Brandwatch API mentions from raw

The API normalizer used to read only `impressions` and `twitterFollowers` and no
interaction field at all, so mentions pulled from Brandwatch had those columns empty.

Revision ID: cc3d4e5f6a7b
Revises: bb2c3d4e5f6a
Create Date: 2026-10-24

"""
from alembic import op

revision = "cc3d4e5f6a7b"
down_revision = "bb2c3d4e5f6a"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from app.migrations_support import backfill_bw_metrics_from_raw
    backfill_bw_metrics_from_raw(op.get_bind())


def downgrade() -> None:
    pass
