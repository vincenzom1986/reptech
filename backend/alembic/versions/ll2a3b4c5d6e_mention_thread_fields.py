"""Mentions: thread_url/thread_author + backfill of post/reply and thread fields from the Brandwatch raw

Revision ID: ll2a3b4c5d6e
Revises: kk1f2a3b4c5d
Create Date: 2026-10-26

Backfill (app.migrations_support.backfill_thread_fields_from_raw): only Brandwatch rows of
non-RepTech projects; RepTech projects (kind = 'reptech') are left exactly as they are, including
their thread ids "0". Articles (media pageType) become "news", never "post".

No new index: the parent posts are looked up by url only for the top 50 threads of a payload,
within the project (already indexed); a btree on `url` would slow every insert and fails on urls
longer than ~2.7 KB.
"""
import sqlalchemy as sa
from alembic import op

revision = "ll2a3b4c5d6e"
down_revision = "kk1f2a3b4c5d"
branch_labels = None
depends_on = None

_COLUMNS = ("thread_url", "thread_author")


def upgrade() -> None:
    bind = op.get_bind()
    cols = {c["name"] for c in sa.inspect(bind).get_columns("mentions")}
    for name in _COLUMNS:
        if name not in cols:
            op.add_column("mentions", sa.Column(name, sa.Text(), nullable=True))
    from app.migrations_support import backfill_thread_fields_from_raw
    backfill_thread_fields_from_raw(bind)


def downgrade() -> None:
    """Drops thread_url/thread_author only. It does NOT restore the post_type/thread_id values the
    backfill wrote, nor the thread ids "0" it cleared: those changes stay."""
    bind = op.get_bind()
    cols = {c["name"] for c in sa.inspect(bind).get_columns("mentions")}
    for name in reversed(_COLUMNS):
        if name in cols:
            op.drop_column("mentions", name)
