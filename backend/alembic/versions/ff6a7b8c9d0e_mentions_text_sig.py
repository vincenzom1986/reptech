"""mentions.text_sig: per-row signature so theme diversity stops fetching `text`

Revision ID: ff6a7b8c9d0e
Revises: ee5f6a7b8c9d
Create Date: 2026-10-24

"""
from alembic import op
import sqlalchemy as sa

revision = "ff6a7b8c9d0e"
down_revision = "ee5f6a7b8c9d"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    cols = {c["name"] for c in sa.inspect(bind).get_columns("mentions")}
    if "text_sig" not in cols:
        op.add_column("mentions", sa.Column("text_sig", sa.Text(), nullable=True))
    from app.migrations_support import backfill_text_sig
    backfill_text_sig(bind)


def downgrade() -> None:
    op.drop_column("mentions", "text_sig")
