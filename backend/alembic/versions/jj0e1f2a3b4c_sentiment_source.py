"""Free sentiment (rules) and teacher-student: mentions.sentiment_source

Revision ID: jj0e1f2a3b4c
Revises: ii9d0e1f2a3b
Create Date: 2026-10-25

"""
import sqlalchemy as sa
from alembic import op

revision = "jj0e1f2a3b4c"
down_revision = "ii9d0e1f2a3b"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    cols = {c["name"] for c in sa.inspect(bind).get_columns("mentions")}
    if "sentiment_source" not in cols:
        op.add_column("mentions", sa.Column("sentiment_source", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("mentions", "sentiment_source")
