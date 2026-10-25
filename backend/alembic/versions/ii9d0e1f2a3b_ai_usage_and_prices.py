"""AI optional F2: usage ledger (ai_usage) and per-org model prices (ai_model_price)

Revision ID: ii9d0e1f2a3b
Revises: hh8c9d0e1f2a
Create Date: 2026-10-25

"""
import sqlalchemy as sa
from alembic import op

revision = "ii9d0e1f2a3b"
down_revision = "hh8c9d0e1f2a"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ai_usage",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("org_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=False),
        # kept with NULL when the project is deleted (delete_project_cascade)
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id"), nullable=True),
        sa.Column("user_id", sa.Integer(), nullable=True),          # no FK to users (like audit_event)
        sa.Column("feature", sa.Text(), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("tokens_in", sa.Integer(), nullable=False),
        sa.Column("tokens_out", sa.Integer(), nullable=False),
        sa.Column("tokens_estimated", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("cost_eur", sa.Numeric(12, 6), nullable=True),   # NULL = model without a price
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),     # UTC naive
    )
    op.create_index("ix_ai_usage_org_created", "ai_usage", ["org_id", "created_at"])
    op.create_table(
        "ai_model_price",
        sa.Column("org_id", sa.Integer(), sa.ForeignKey("organizations.id"), primary_key=True),
        sa.Column("model", sa.Text(), primary_key=True),
        sa.Column("input_eur_per_mtok", sa.Numeric(10, 4), nullable=False),
        sa.Column("output_eur_per_mtok", sa.Numeric(10, 4), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_by", sa.Integer(), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("ai_model_price")
    op.drop_index("ix_ai_usage_org_created", table_name="ai_usage")
    op.drop_table("ai_usage")
