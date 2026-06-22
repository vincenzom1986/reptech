"""m2 engine: mapping_templates + datasets fields

Revision ID: a1b2c3d4e5f6
Revises: 4dc7ba6550c1
Create Date: 2026-06-22 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a1b2c3d4e5f6'
down_revision: Union[str, Sequence[str], None] = '4dc7ba6550c1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema: add mapping_templates table and M2 columns to datasets."""
    op.create_table(
        'mapping_templates',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('fingerprint', sa.String(length=64), nullable=False),
        sa.Column('source_tool', sa.String(length=128), nullable=True),
        sa.Column('mapping', sa.JSON(), nullable=False),
        sa.Column('sample_headers', sa.JSON(), nullable=True),
        sa.Column('times_used', sa.Integer(), nullable=False, server_default='0'),
        sa.Column(
            'created_at',
            sa.DateTime(timezone=True),
            server_default=sa.text('(CURRENT_TIMESTAMP)'),
            nullable=False,
        ),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('fingerprint'),
    )
    op.create_index(
        op.f('ix_mapping_templates_fingerprint'),
        'mapping_templates',
        ['fingerprint'],
        unique=True,
    )

    # M2 columns for datasets
    op.add_column('datasets', sa.Column('upload_id', sa.String(length=64), nullable=True))
    op.add_column('datasets', sa.Column('fingerprint', sa.String(length=64), nullable=True))
    op.add_column('datasets', sa.Column('mapping', sa.JSON(), nullable=True))
    op.add_column('datasets', sa.Column('warnings', sa.JSON(), nullable=True))
    op.add_column('datasets', sa.Column('file_format', sa.String(length=16), nullable=True))
    op.add_column('datasets', sa.Column('encoding', sa.String(length=32), nullable=True))
    op.add_column('datasets', sa.Column('delimiter', sa.String(length=8), nullable=True))
    op.add_column('datasets', sa.Column('granularity', sa.String(length=16), nullable=True))
    op.add_column('datasets', sa.Column('staging_path', sa.String(length=1024), nullable=True))
    op.create_index('ix_datasets_upload_id', 'datasets', ['upload_id'], unique=False)


def downgrade() -> None:
    """Downgrade schema: remove M2 columns and mapping_templates table."""
    op.drop_index('ix_datasets_upload_id', table_name='datasets')
    op.drop_column('datasets', 'staging_path')
    op.drop_column('datasets', 'granularity')
    op.drop_column('datasets', 'delimiter')
    op.drop_column('datasets', 'encoding')
    op.drop_column('datasets', 'file_format')
    op.drop_column('datasets', 'warnings')
    op.drop_column('datasets', 'mapping')
    op.drop_column('datasets', 'fingerprint')
    op.drop_column('datasets', 'upload_id')
    op.drop_index(
        op.f('ix_mapping_templates_fingerprint'), table_name='mapping_templates'
    )
    op.drop_table('mapping_templates')
