"""Provider keys: last free verification and last test request

Revision ID: kk1f2a3b4c5d
Revises: jj0e1f2a3b4c
Create Date: 2026-10-26

"""
import sqlalchemy as sa
from alembic import op

revision = "kk1f2a3b4c5d"
down_revision = "jj0e1f2a3b4c"
branch_labels = None
depends_on = None

_COLUMNS = (
    ("auth_ok", sa.Boolean()),
    ("auth_code", sa.Text()),
    ("auth_at", sa.DateTime(timezone=True)),
    ("auth_credit_usd", sa.Float()),
    ("req_ok", sa.Boolean()),
    ("req_code", sa.Text()),
    ("req_at", sa.DateTime(timezone=True)),
)


def upgrade() -> None:
    bind = op.get_bind()
    cols = {c["name"] for c in sa.inspect(bind).get_columns("provider_keys")}
    for name, type_ in _COLUMNS:
        if name not in cols:
            op.add_column("provider_keys", sa.Column(name, type_, nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    cols = {c["name"] for c in sa.inspect(bind).get_columns("provider_keys")}
    for name, _ in reversed(_COLUMNS):
        if name in cols:
            op.drop_column("provider_keys", name)
