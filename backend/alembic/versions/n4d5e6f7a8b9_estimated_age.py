"""estimated_age_band + age_confidence + backfill

Revision ID: n4d5e6f7a8b9
Revises: m3c4d5e6f7a8
Create Date: 2026-07-13

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "n4d5e6f7a8b9"
down_revision: Union[str, Sequence[str], None] = "m3c4d5e6f7a8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("mentions", sa.Column("estimated_age_band", sa.Text(), nullable=True))
    op.add_column("mentions", sa.Column("age_confidence", sa.Float(), nullable=True))
    from app.migrations_support import backfill_estimated_age
    backfill_estimated_age(op.get_bind())


def downgrade() -> None:
    op.drop_column("mentions", "age_confidence")
    op.drop_column("mentions", "estimated_age_band")
