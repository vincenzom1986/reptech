"""onda3: mentions.post_type + backfill

Revision ID: f6a7b8c9d0e1
Revises: e5f6a7b8c9d0
"""
import json

from alembic import op
import sqlalchemy as sa

revision = "f6a7b8c9d0e1"
down_revision = "e5f6a7b8c9d0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("mentions", sa.Column("post_type", sa.Text(), nullable=True))
    # Backfill dei dati esistenti: riusa la funzione pura (niente logica duplicata in SQL).
    from app.ingest.classify_post_type import classify_post_type

    conn = op.get_bind()
    rows = conn.execute(
        sa.text("SELECT id, raw, channel FROM mentions WHERE post_type IS NULL")
    ).fetchall()
    updates = []
    for r in rows:
        raw = r.raw if isinstance(r.raw, dict) else (json.loads(r.raw) if r.raw else {})
        updates.append({"pt": classify_post_type(raw or {}, channel=r.channel), "id": r.id})
    if updates:
        conn.execute(sa.text("UPDATE mentions SET post_type = :pt WHERE id = :id"), updates)


def downgrade() -> None:
    op.drop_column("mentions", "post_type")
