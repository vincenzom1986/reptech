"""enrichment fields

Revision ID: 2720445a84fe
Revises: a5ed33b45839
Create Date: 2026-06-28 22:49:48.114227

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '2720445a84fe'
down_revision: Union[str, Sequence[str], None] = 'a5ed33b45839'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("mentions", sa.Column("spam", sa.Boolean(), nullable=True))
    op.add_column("mentions", sa.Column("influencer_score", sa.Float(), nullable=True))
    op.add_column("mentions", sa.Column("domain", sa.Text(), nullable=True))
    op.add_column("mentions", sa.Column("gender", sa.Text(), nullable=True))
    from app.migrations_support import backfill_enrichment_from_raw
    backfill_enrichment_from_raw(op.get_bind())


def downgrade() -> None:
    """Downgrade schema."""
    for c in ("gender", "domain", "influencer_score", "spam"):
        op.drop_column("mentions", c)
