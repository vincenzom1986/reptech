"""Test: chiavi LLM sono scoped per org — nessuna fuga cross-tenant."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy.orm import sessionmaker

from app.models import Organization, ProviderKey, User
from app.models import Session as DbSession
from app.security.crypto import encrypt
from app.security.keys import configured_providers, resolve_api_key
from app.security.passwords import hash_password
from app.security.tokens import new_token


def _create_auth_org(db_engine, name: str, email: str) -> dict:
    S = sessionmaker(bind=db_engine)
    with S() as s:
        org = Organization(name=name)
        s.add(org)
        s.flush()
        u = User(org_id=org.id, email=email, password_hash=hash_password("x"),
                 name="O", role="owner", email_verified=True)
        s.add(u)
        s.flush()
        plain, h = new_token()
        s.add(DbSession(user_id=u.id, token_hash=h,
                        expires_at=datetime.now(timezone.utc) + timedelta(days=7)))
        s.commit()
        return {"org_id": org.id, "user_id": u.id, "cookie": plain}


# ── Unit-level isolation tests ──────────────────────────────────────────────

@pytest.fixture
def two_orgs(db_engine):
    """Crea due organizzazioni distinte: (org_a_id, org_b_id, SessionFactory)."""
    S = sessionmaker(bind=db_engine)
    with S() as s:
        org_a = Organization(name="OrgA")
        org_b = Organization(name="OrgB")
        s.add_all([org_a, org_b])
        s.flush()
        a_id, b_id = org_a.id, org_b.id
        s.commit()
    return a_id, b_id, S


def test_resolve_api_key_isolation(two_orgs):
    """Org A salva openrouter — org B ottiene None (nessuna env var nei test)."""
    org_a_id, org_b_id, S = two_orgs

    with S() as s:
        s.add(ProviderKey(org_id=org_a_id, provider="openrouter",
                          encrypted_key=encrypt("sk-or-test-key-orgA")))
        s.commit()

    with S() as s:
        key_a = resolve_api_key("openrouter", s, org_a_id)
    assert key_a == "sk-or-test-key-orgA"

    with S() as s:
        key_b = resolve_api_key("openrouter", s, org_b_id)
    assert key_b is None, f"Cross-tenant leak! org_b got: {key_b!r}"


def test_resolve_no_org_context_uses_env_not_db(two_orgs, monkeypatch):
    """Senza db/org_id NON legge il DB: usa solo l'env (degrado sicuro, no crash)."""
    org_a_id, _org_b_id, S = two_orgs

    # Inserisci una chiave a DB per org A
    with S() as s:
        s.add(ProviderKey(org_id=org_a_id, provider="openrouter",
                          encrypted_key=encrypt("sk-or-db-key")))
        s.commit()

    # Senza contesto org: nessuna env var → None (la chiave a DB NON trapela)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    assert resolve_api_key("openrouter", db=None, org_id=None) is None

    # Con env var: ritorna l'env, non tocca il DB
    monkeypatch.setenv("OPENROUTER_API_KEY", "env-openrouter")
    assert resolve_api_key("openrouter", db=None, org_id=None) == "env-openrouter"

    # Anche con un db ma org_id mancante: env-only (db read è sempre org-scoped)
    with S() as s:
        assert resolve_api_key("openrouter", db=s, org_id=None) == "env-openrouter"


def test_configured_providers_isolation(two_orgs):
    """configured_providers riflette solo le chiavi dell'org richiesta."""
    org_a_id, org_b_id, S = two_orgs

    with S() as s:
        s.add(ProviderKey(org_id=org_a_id, provider="openai",
                          encrypted_key=encrypt("sk-openai-orgA")))
        s.commit()

    with S() as s:
        provs_a = configured_providers(s, org_a_id)
        provs_b = configured_providers(s, org_b_id)

    assert "openai" in provs_a
    assert "openai" not in provs_b, (
        f"Cross-tenant leak in configured_providers! org_b has: {provs_b}"
    )


# ── API-level isolation tests ────────────────────────────────────────────────

def test_keys_are_isolated_per_org(raw_client, db_engine):
    """Org A salva openrouter via API; org B non la vede; entrambe possono avere chiavi distinte."""
    org_a = _create_auth_org(db_engine, "OrgA_api", "a@orga.io")
    org_b = _create_auth_org(db_engine, "OrgB_api", "b@orgb.io")

    # Org A salva la chiave
    raw_client.cookies.set("ri_session", org_a["cookie"])
    r = raw_client.put("/settings/llm-keys/openrouter", json={"key": "key-of-org-a"})
    assert r.status_code == 200
    assert r.json()["configured"] is True
    assert r.json()["source"] == "db"

    # Org B non deve vederla
    raw_client.cookies.set("ri_session", org_b["cookie"])
    r = raw_client.get("/settings/llm-keys")
    assert r.status_code == 200
    keys = {k["provider"]: k for k in r.json()}
    assert keys["openrouter"]["configured"] is False
    assert keys["openrouter"]["source"] is None

    # Org B imposta la propria chiave
    r = raw_client.put("/settings/llm-keys/openrouter", json={"key": "key-of-org-b"})
    assert r.status_code == 200
    assert r.json()["configured"] is True

    # Org A vede ancora la propria (non quella di B)
    raw_client.cookies.set("ri_session", org_a["cookie"])
    r = raw_client.get("/settings/llm-keys")
    assert r.status_code == 200
    keys = {k["provider"]: k for k in r.json()}
    assert keys["openrouter"]["configured"] is True
    # hint deve terminare con gli ultimi 4 caratteri di "key-of-org-a"
    assert keys["openrouter"]["hint"].endswith("rg-a")
