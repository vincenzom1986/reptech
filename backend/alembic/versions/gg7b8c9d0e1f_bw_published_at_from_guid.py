"""Brandwatch tweets without `date`: derive published_at from the tweet id

Revision ID: gg7b8c9d0e1f
Revises: c9d1e2f3a4b5
Create Date: 2026-10-25

"""
from alembic import op

revision = "gg7b8c9d0e1f"
down_revision = "c9d1e2f3a4b5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from app.migrations_support import backfill_bw_published_from_guid
    backfill_bw_published_from_guid(op.get_bind())


def downgrade() -> None:
    # data-only migration: the previous NULL dates cannot be told apart from rows dated by the pull
    pass
