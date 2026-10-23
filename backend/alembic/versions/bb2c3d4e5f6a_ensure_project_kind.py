"""ensure projects.kind exists

Databases that applied the Brandwatch-token migration while it still reused
revision p6f7a8b9c0d1 never ran the real project_kind migration.

Revision ID: bb2c3d4e5f6a
Revises: aa1b2c3d4e5f
Create Date: 2026-10-23

"""
from alembic import op
import sqlalchemy as sa

revision = "bb2c3d4e5f6a"
down_revision = "aa1b2c3d4e5f"
branch_labels = None
depends_on = None


def upgrade() -> None:
    columns = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("projects")}
    if "kind" not in columns:
        op.add_column("projects", sa.Column("kind", sa.String(16), nullable=False, server_default="listening"))


def downgrade() -> None:
    pass
