"""Registro di sicurezza, blocco account, flag dei post degli enti (ondata 8)

- audit_event: registro in sola aggiunta con catena di impronte (RNF-SEC-OBB-010/011/012); su
  Postgres un trigger rifiuta UPDATE e DELETE.
- users.failed_logins / locked_until: blocco dopo troppi tentativi di accesso errati.
- mention_enrichment.is_repost / mentions_user: indicatori dei post degli enti (RF-SOCIAL-OBB-014),
  valorizzati dallo stadio A alla prossima esecuzione dell'arricchimento.

Revision ID: y5c6d7e8f9a0
Revises: x4b5c6d7e8f9
Create Date: 2026-09-25

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "y5c6d7e8f9a0"
down_revision: Union[str, Sequence[str], None] = "x4b5c6d7e8f9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "audit_event",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("ts", sa.String(32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("org_id", sa.Integer(), nullable=True),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("user_email", sa.Text(), nullable=True),
        sa.Column("event", sa.String(48), nullable=False),
        sa.Column("outcome", sa.String(8), nullable=False),
        sa.Column("detail", sa.JSON(), nullable=True),
        sa.Column("ip", sa.String(64), nullable=True),
        sa.Column("request_id", sa.String(64), nullable=True),
        sa.Column("prev_hash", sa.String(64), nullable=False),
        sa.Column("hash", sa.String(64), nullable=False),
    )
    op.create_index("ix_audit_event_created_at", "audit_event", ["created_at"])
    op.create_index("ix_audit_event_org_id", "audit_event", ["org_id"])
    op.create_index("ix_audit_event_event", "audit_event", ["event"])
    if op.get_bind().dialect.name == "postgresql":
        op.execute("""
            CREATE OR REPLACE FUNCTION audit_event_append_only() RETURNS trigger AS $$
            BEGIN
                RAISE EXCEPTION 'audit_event: registro in sola aggiunta (modifica e cancellazione non consentite)';
            END;
            $$ LANGUAGE plpgsql;
        """)
        op.execute("""
            CREATE TRIGGER audit_event_append_only BEFORE UPDATE OR DELETE ON audit_event
            FOR EACH ROW EXECUTE FUNCTION audit_event_append_only();
        """)
    op.add_column("users", sa.Column("failed_logins", sa.Integer(), server_default="0", nullable=False))
    op.add_column("users", sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True))
    op.add_column("mention_enrichment", sa.Column("is_repost", sa.Boolean(), nullable=True))
    op.add_column("mention_enrichment", sa.Column("mentions_user", sa.Boolean(), nullable=True))


def downgrade() -> None:
    op.drop_column("mention_enrichment", "mentions_user")
    op.drop_column("mention_enrichment", "is_repost")
    op.drop_column("users", "locked_until")
    op.drop_column("users", "failed_logins")
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP TRIGGER IF EXISTS audit_event_append_only ON audit_event")
        op.execute("DROP FUNCTION IF EXISTS audit_event_append_only()")
    op.drop_index("ix_audit_event_event", table_name="audit_event")
    op.drop_index("ix_audit_event_org_id", table_name="audit_event")
    op.drop_index("ix_audit_event_created_at", table_name="audit_event")
    op.drop_table("audit_event")
