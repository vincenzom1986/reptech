"""mention_theme materialized store

Revision ID: j0e1f2a3b4c5
Revises: i9d0e1f2a3b4
"""
from alembic import op
import sqlalchemy as sa


revision = "j0e1f2a3b4c5"
down_revision = "i9d0e1f2a3b4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "mention_theme",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("mention_id", sa.Integer(), sa.ForeignKey("mentions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("theme_id", sa.Text(), nullable=False),
        sa.Column("tax_ref", sa.Integer(), nullable=False),
    )
    op.create_index("ix_mention_theme_project_id", "mention_theme", ["project_id"])
    op.create_index("ix_mention_theme_mention_id", "mention_theme", ["mention_id"])
    op.create_index("ix_mention_theme_project_theme", "mention_theme", ["project_id", "theme_id"])
    # Rete di sicurezza anti-doppioni: due self-heal concorrenti su un marker
    # stantio possono entrambi passare il check e ri-inserire le stesse coppie
    # (vedi lock+ri-check in theme_store.rebuild_assignments, prima barriera).
    op.create_unique_constraint("uq_mention_theme_pair", "mention_theme",
                                ["project_id", "mention_id", "theme_id"])
    op.add_column("project_themes", sa.Column("assignments_data_ver", sa.Integer(), nullable=True))
    # C5: indice per l'ORDER BY della pagina Dati (published_at DESC NULLS LAST, id DESC).
    # Postgres-only: SQLite non supporta NULLS LAST nel DDL degli indici (i test
    # SQLite usano create_all senza questo indice; nessun mirror __table_args__).
    if op.get_bind().dialect.name == "postgresql":
        op.execute(
            "CREATE INDEX ix_mentions_project_published_desc ON mentions "
            "(project_id, published_at DESC NULLS LAST, id DESC)"
        )


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP INDEX IF EXISTS ix_mentions_project_published_desc")
    op.drop_column("project_themes", "assignments_data_ver")
    op.drop_constraint("uq_mention_theme_pair", "mention_theme", type_="unique")
    op.drop_index("ix_mention_theme_project_theme", table_name="mention_theme")
    op.drop_index("ix_mention_theme_mention_id", table_name="mention_theme")
    op.drop_index("ix_mention_theme_project_id", table_name="mention_theme")
    op.drop_table("mention_theme")
