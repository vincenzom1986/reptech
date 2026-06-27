"""
Pure backfill helpers — importati sia dalla migrazione Alembic sia dai test.
Nessuna dipendenza da Alembic op; prendono solo una connessione DBAPI/SA-core.
"""
from sqlalchemy import text


def backfill_internal_org(conn, hash_password) -> int:
    """
    Crea l'org 'Internal', assegna tutti i record orfani a quell'org
    e ritorna l'org_id creato.

    Parametri
    ----------
    conn          : connessione SQLAlchemy Core (op.get_bind() o engine.connect())
    hash_password : callable str->str (es. bcrypt.hash) — non usato qui,
                    presente per firma uniforme con la migrazione
    """
    org_id = conn.execute(
        text("INSERT INTO organizations (name) VALUES ('Internal') RETURNING id")
    ).scalar()
    for tbl in ("projects", "mapping_templates", "provider_keys"):
        conn.execute(
            text(f"UPDATE {tbl} SET org_id=:o WHERE org_id IS NULL"),
            {"o": org_id},
        )
    return org_id
