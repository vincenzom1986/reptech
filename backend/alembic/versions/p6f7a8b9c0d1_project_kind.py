"""projects.kind (listening | reptech)

Revision ID: p6f7a8b9c0d1
Revises: o5e6f7a8b9c0
Create Date: 2026-09-24

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "p6f7a8b9c0d1"
down_revision: Union[str, Sequence[str], None] = "o5e6f7a8b9c0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("projects", sa.Column("kind", sa.String(16), nullable=False, server_default="listening"))


def downgrade() -> None:
    op.drop_column("projects", "kind")
