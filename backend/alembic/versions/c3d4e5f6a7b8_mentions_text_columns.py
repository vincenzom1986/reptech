"""mentions: widen canonical string columns to unlimited Text

Fixed-length VARCHAR (e.g. media_type VARCHAR(32)) overflowed on real exports
(Brandwatch MediaTypeList lists >500 chars) -> psycopg StringDataRightTruncation.
These fields hold arbitrary values from heterogeneous tools, so they become Text.

Revision ID: c3d4e5f6a7b8
Revises: b2c3d4e5f6a7
"""
from alembic import op
import sqlalchemy as sa

revision = "c3d4e5f6a7b8"
down_revision = "b2c3d4e5f6a7"
branch_labels = None
depends_on = None

# column -> original VARCHAR length (for downgrade)
_COLUMNS = {
    "source_tool": 128,
    "channel": 64,
    "external_id": 256,
    "language": 16,
    "media_type": 32,
    "author_handle": 256,
    "author_name": 256,
    "country": 64,
}


def upgrade() -> None:
    for name, length in _COLUMNS.items():
        op.alter_column(
            "mentions", name,
            existing_type=sa.String(length=length),
            type_=sa.Text(),
            existing_nullable=True,
        )


def downgrade() -> None:
    for name, length in _COLUMNS.items():
        op.alter_column(
            "mentions", name,
            existing_type=sa.Text(),
            type_=sa.String(length=length),
            existing_nullable=True,
        )
