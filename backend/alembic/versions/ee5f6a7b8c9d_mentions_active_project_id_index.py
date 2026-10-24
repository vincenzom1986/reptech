"""partial index on active mentions (project_id, id)

Semi-joins from materialized stores (mention_theme, mention_brand) back to
mentions re-check `spam IS NOT TRUE AND is_duplicate IS NOT TRUE` per row:
on a 67k-id theme that was 67k heap lookups (395 ms). With this partial
index the join becomes an Index Only Scan (25 ms). Postgres-only, like
ix_mentions_project_published_desc; no model mirror (SQLite tests don't need it).

Revision ID: ee5f6a7b8c9d
Revises: dd4e5f6a7b8c
Create Date: 2026-10-24

"""
from alembic import op

revision = "ee5f6a7b8c9d"
down_revision = "dd4e5f6a7b8c"
branch_labels = None
depends_on = None

_INDEX = "ix_mentions_project_id_active"


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute(
            f"CREATE INDEX IF NOT EXISTS {_INDEX} ON mentions (project_id, id) "
            "WHERE spam IS NOT TRUE AND is_duplicate IS NOT TRUE"
        )


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute(f"DROP INDEX IF EXISTS {_INDEX}")
