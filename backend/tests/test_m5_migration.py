"""
Test del backfill M5: verifica che backfill_internal_org crei l'org 'Internal'
e assegni org_id a tutti i record orfani.

Il test usa SQLite con uno schema minimale costruito via raw SQL
(org_id nullable) perché:
  1. I modelli ORM hanno già org_id NOT NULL (Task 1 completato).
  2. Alembic non gira nei test (SQLite non supporta tutte le op DDL).
  3. Vogliamo testare solo la logica pura di backfill, senza dipendere
     da Postgres o dall'ordine delle migration.
"""
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.pool import StaticPool

from app.migrations_support import backfill_internal_org


DDL = """
CREATE TABLE organizations (
    id   INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL
);

CREATE TABLE projects (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    name   TEXT NOT NULL,
    org_id INTEGER REFERENCES organizations(id)
);

CREATE TABLE mapping_templates (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    fingerprint TEXT NOT NULL,
    mapping     TEXT NOT NULL DEFAULT '{}',
    org_id      INTEGER REFERENCES organizations(id)
);

CREATE TABLE provider_keys (
    provider      TEXT NOT NULL,
    encrypted_key TEXT NOT NULL,
    org_id        INTEGER REFERENCES organizations(id),
    PRIMARY KEY (provider)
);
"""


@pytest.fixture
def sqlite_conn():
    """In-memory SQLite con schema minimale (org_id nullable)."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    with engine.connect() as conn:
        for stmt in DDL.strip().split(";"):
            stmt = stmt.strip()
            if stmt:
                conn.execute(text(stmt))
        conn.commit()
        yield conn


def test_backfill_creates_internal_org(sqlite_conn):
    """backfill_internal_org deve creare una riga in organizations con name='Internal'."""
    org_id = backfill_internal_org(sqlite_conn, lambda pw: pw)
    row = sqlite_conn.execute(
        text("SELECT id, name FROM organizations WHERE id=:i"), {"i": org_id}
    ).fetchone()
    assert row is not None
    assert row[1] == "Internal"


def test_backfill_assigns_org_to_orphan_project(sqlite_conn):
    """I project senza org_id devono ricevere l'org_id dell'Internal."""
    sqlite_conn.execute(text("INSERT INTO projects (name) VALUES ('Progetto orfano')"))
    sqlite_conn.commit()

    org_id = backfill_internal_org(sqlite_conn, lambda pw: pw)

    row = sqlite_conn.execute(
        text("SELECT org_id FROM projects WHERE name='Progetto orfano'")
    ).fetchone()
    assert row is not None
    assert row[0] == org_id


def test_backfill_does_not_overwrite_existing_org(sqlite_conn):
    """I record che hanno già un org_id non devono essere modificati."""
    # Crea un'altra org
    sqlite_conn.execute(text("INSERT INTO organizations (name) VALUES ('AltreOrg')"))
    sqlite_conn.commit()
    other_org_id = sqlite_conn.execute(
        text("SELECT id FROM organizations WHERE name='AltreOrg'")
    ).scalar()

    # Project già assegnato a un'altra org
    sqlite_conn.execute(
        text("INSERT INTO projects (name, org_id) VALUES ('Già assegnato', :o)"),
        {"o": other_org_id},
    )
    sqlite_conn.commit()

    backfill_internal_org(sqlite_conn, lambda pw: pw)

    row = sqlite_conn.execute(
        text("SELECT org_id FROM projects WHERE name='Già assegnato'")
    ).fetchone()
    assert row[0] == other_org_id, "Il record già assegnato non deve essere sovrascritto"


def test_backfill_assigns_mapping_templates_and_provider_keys(sqlite_conn):
    """Tutti e tre i tipi di record orfani vengono assegnati."""
    sqlite_conn.execute(
        text("INSERT INTO mapping_templates (fingerprint) VALUES ('abc123')")
    )
    sqlite_conn.execute(
        text("INSERT INTO provider_keys (provider, encrypted_key) VALUES ('openai', 'enc')")
    )
    sqlite_conn.commit()

    org_id = backfill_internal_org(sqlite_conn, lambda pw: pw)

    mt_org = sqlite_conn.execute(
        text("SELECT org_id FROM mapping_templates WHERE fingerprint='abc123'")
    ).scalar()
    pk_org = sqlite_conn.execute(
        text("SELECT org_id FROM provider_keys WHERE provider='openai'")
    ).scalar()

    assert mt_org == org_id
    assert pk_org == org_id


def test_backfill_returns_correct_org_id(sqlite_conn):
    """Il valore di ritorno deve corrispondere all'id dell'org creata."""
    org_id = backfill_internal_org(sqlite_conn, lambda pw: pw)
    assert isinstance(org_id, int)
    assert org_id > 0
    count = sqlite_conn.execute(
        text("SELECT COUNT(*) FROM organizations WHERE id=:i AND name='Internal'"),
        {"i": org_id},
    ).scalar()
    assert count == 1
