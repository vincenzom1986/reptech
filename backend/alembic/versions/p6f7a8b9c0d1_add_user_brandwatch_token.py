"""add user_brandwatch_tokens table

Revision ID: p6f7a8b9c0d1
Revises: o5e6f7a8b9c0
Create Date: 2026-10-23

"""
from alembic import op
import sqlalchemy as sa

revision = "p6f7a8b9c0d1"
down_revision = "o5e6f7a8b9c0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "user_brandwatch_tokens",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("encrypted_token", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("user_brandwatch_tokens")
