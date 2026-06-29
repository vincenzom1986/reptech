"""is_duplicate

Revision ID: d40e1b901590
Revises: 2720445a84fe
Create Date: 2026-06-29 11:58:51.422440

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd40e1b901590'
down_revision: Union[str, Sequence[str], None] = '2720445a84fe'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("mentions", sa.Column("is_duplicate", sa.Boolean(), nullable=True))
    from app.migrations_support import backfill_is_duplicate
    backfill_is_duplicate(op.get_bind())


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("mentions", "is_duplicate")
