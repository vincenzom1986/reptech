"""add user_brandwatch_tokens table

Revision ID: aa1b2c3d4e5f
Revises: z6d7e8f9a0b1
Create Date: 2026-10-23

"""
from alembic import op
import sqlalchemy as sa

revision = "aa1b2c3d4e5f"
down_revision = "z6d7e8f9a0b1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "user_brandwatch_tokens" not in inspector.get_table_names():
        op.create_table(
            "user_brandwatch_tokens",
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
            sa.Column("encrypted_token", sa.Text(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        )


def downgrade() -> None:
    op.drop_table("user_brandwatch_tokens")
