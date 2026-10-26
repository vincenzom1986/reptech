"""m5 auth multitenancy

Revision ID: a5ed33b45839
Revises: g7b8c9d0e1f2
Create Date: 2026-06-27 12:17:56.249639

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a5ed33b45839'
down_revision: Union[str, Sequence[str], None] = 'g7b8c9d0e1f2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    from app.security.passwords import hash_password
    import os
    from app.migrations_support import backfill_internal_org

    # 1) nuove tabelle
    op.create_table("organizations",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()))
    op.create_table("users",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("org_id", sa.Integer, sa.ForeignKey("organizations.id"), nullable=False, index=True),
        sa.Column("email", sa.String(320), nullable=False, unique=True, index=True),
        sa.Column("password_hash", sa.Text, nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("role", sa.String(16), nullable=False, server_default="member"),
        sa.Column("email_verified", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()))
    op.create_table("sessions",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False, index=True),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True, index=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False))
    op.create_table("auth_tokens",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False, index=True),
        sa.Column("type", sa.String(16), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True, index=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True))
    op.create_table("invitations",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("org_id", sa.Integer, sa.ForeignKey("organizations.id"), nullable=False, index=True),
        sa.Column("email", sa.String(320), nullable=False, index=True),
        sa.Column("role", sa.String(16), nullable=False, server_default="member"),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True, index=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False))

    # 2) org_id nullable su tabelle esistenti
    op.add_column("projects", sa.Column("org_id", sa.Integer, sa.ForeignKey("organizations.id"), nullable=True))
    op.add_column("mapping_templates", sa.Column("org_id", sa.Integer, sa.ForeignKey("organizations.id"), nullable=True))
    op.add_column("provider_keys", sa.Column("org_id", sa.Integer, sa.ForeignKey("organizations.id"), nullable=True))

    # 3) backfill: org Internal + assegnazione
    conn = op.get_bind()
    org_id = backfill_internal_org(conn, hash_password)

    # 4) owner da env (se presente)
    admin_email = os.environ.get("ADMIN_EMAIL")
    admin_password = os.environ.get("ADMIN_PASSWORD")
    if admin_email and admin_password:
        conn.execute(sa.text(
            "INSERT INTO users (org_id,email,password_hash,name,role,email_verified) "
            "VALUES (:o,:e,:h,'Admin','owner',true)"),
            {"o": org_id, "e": admin_email.lower(), "h": hash_password(admin_password)})

    # 5) NOT NULL + PK/unique compositi
    op.alter_column("projects", "org_id", nullable=False)
    op.alter_column("mapping_templates", "org_id", nullable=False)
    op.alter_column("provider_keys", "org_id", nullable=False)
    op.drop_constraint("provider_keys_pkey", "provider_keys", type_="primary")
    op.create_primary_key("provider_keys_pkey", "provider_keys", ["org_id", "provider"])
    # mapping_templates: sostituisci unique(fingerprint) con unique(org_id,fingerprint)
    op.drop_constraint("mapping_templates_fingerprint_key", "mapping_templates", type_="unique")
    op.create_unique_constraint("uq_mapping_org_fingerprint", "mapping_templates", ["org_id", "fingerprint"])


def downgrade() -> None:
    # Ripristina unique e PK originali
    op.drop_constraint("uq_mapping_org_fingerprint", "mapping_templates", type_="unique")
    op.create_unique_constraint("mapping_templates_fingerprint_key", "mapping_templates", ["fingerprint"])
    op.drop_constraint("provider_keys_pkey", "provider_keys", type_="primary")
    op.create_primary_key("provider_keys_pkey", "provider_keys", ["provider"])

    # Rimuovi org_id dalle tabelle esistenti
    op.drop_column("provider_keys", "org_id")
    op.drop_column("mapping_templates", "org_id")
    op.drop_column("projects", "org_id")

    # Rimuovi le nuove tabelle (in ordine inverso per FK)
    op.drop_table("invitations")
    op.drop_table("auth_tokens")
    op.drop_table("sessions")
    op.drop_table("users")
    op.drop_table("organizations")
