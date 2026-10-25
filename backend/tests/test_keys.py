from sqlalchemy.orm import sessionmaker

from app.ai.models import available_models
from app.models import ProviderKey
from app.security.crypto import encrypt
from app.security.keys import configured_providers, resolve_api_key


def _session(db_engine):
    return sessionmaker(bind=db_engine)()


def test_resolve_prefers_db_over_env(db_engine, db_org_id, monkeypatch):
    db = _session(db_engine)
    db.add(ProviderKey(org_id=db_org_id, provider="anthropic", encrypted_key=encrypt("db-key"))); db.commit()
    monkeypatch.setenv("ANTHROPIC_API_KEY", "env-key")
    assert resolve_api_key("anthropic", db, db_org_id) == "db-key"
    db.close()


def test_resolve_ignores_env_with_org_context(db_engine, db_org_id, monkeypatch):
    # con contesto org vale solo la chiave salvata dall'org: l'env del server mai
    db = _session(db_engine)
    monkeypatch.setenv("OPENAI_API_KEY", "env-openai")
    assert resolve_api_key("openai", db, db_org_id) is None
    # senza contesto org (solo chiamate offline) l'env resta leggibile
    assert resolve_api_key("openai") == "env-openai"
    db.close()


def test_resolve_unknown_provider_is_none(db_engine, db_org_id):
    db = _session(db_engine)
    assert resolve_api_key("nope", db, db_org_id) is None
    db.close()


def test_configured_providers_db_only(db_engine, db_org_id, monkeypatch):
    db = _session(db_engine)
    db.add(ProviderKey(org_id=db_org_id, provider="gemini", encrypted_key=encrypt("g"))); db.commit()
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "x")  # env del server: non conta per l'org
    assert configured_providers(db, db_org_id) == {"gemini"}
    db.close()


def test_available_models_includes_db_only_provider(db_engine, db_org_id, monkeypatch):
    for env in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "OPENROUTER_API_KEY", "GEMINI_API_KEY"):
        monkeypatch.delenv(env, raising=False)
    db = _session(db_engine)
    db.add(ProviderKey(org_id=db_org_id, provider="gemini", encrypted_key=encrypt("g"))); db.commit()
    ids = {m["id"] for m in available_models(db, db_org_id)}
    assert "gemini/gemini-2.5-flash" in ids  # provider gemini configurato solo via DB
    assert all(m["provider"] == "gemini" for m in available_models(db, db_org_id))
    db.close()
