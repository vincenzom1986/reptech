"""AI optional: per-org switch (org_ai_settings), every existing org starts with AI OFF

Revision ID: hh8c9d0e1f2a
Revises: gg7b8c9d0e1f
Create Date: 2026-10-25

"""
import sqlalchemy as sa
from alembic import op

revision = "hh8c9d0e1f2a"
down_revision = "gg7b8c9d0e1f"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "org_ai_settings",
        sa.Column("org_id", sa.Integer(), sa.ForeignKey("organizations.id"), primary_key=True),
        sa.Column("ai_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("monthly_cap_eur", sa.Numeric(10, 2), nullable=True),
        sa.Column("cap_mode", sa.Text(), nullable=False, server_default="warn"),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_by", sa.Integer(), nullable=True),
    )
    # every org (Internal included) starts with AI OFF: an admin turns it on with the org's own keys
    op.execute("INSERT INTO org_ai_settings (org_id, ai_enabled, cap_mode) "
               "SELECT id, false, 'warn' FROM organizations")


def downgrade() -> None:
    op.drop_table("org_ai_settings")
