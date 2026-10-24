"""project_themes.meta (how a taxonomy was built)

Revision ID: c9d1e2f3a4b5
Revises: ff6a7b8c9d0e
Create Date: 2026-10-25

"""
import sqlalchemy as sa
from alembic import op

revision = "c9d1e2f3a4b5"
down_revision = "ff6a7b8c9d0e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    cols = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("project_themes")}
    if "meta" not in cols:
        op.add_column("project_themes", sa.Column("meta", sa.JSON(), nullable=True))


def downgrade() -> None:
    pass
