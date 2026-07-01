import pytest
from sqlalchemy.orm import sessionmaker

from app.ai.models import resolve_default_model, NoProviderConfiguredError
from app.config import settings
from app.models import ProviderKey

_ENV_KEYS = ["ANTHROPIC_API_KEY", "OPENAI_API_KEY", "OPENROUTER_API_KEY", "GEMINI_API_KEY"]


def _base(monkeypatch):
    # ambiente ermetico: nessuna env key + default globale noto (anthropic)
    for k in _ENV_KEYS:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(settings, "llm_model", "anthropic/claude-sonnet-4-6")


def _add_key(session, org_id, provider):
    # configured_providers fa solo un existence-check → nessuna cifratura reale serve
    session.add(ProviderKey(org_id=org_id, provider=provider, encrypted_key="x"))
    session.commit()


def test_keeps_global_default_when_its_provider_configured(db_engine, db_org_id, monkeypatch):
    _base(monkeypatch)
    S = sessionmaker(bind=db_engine)
    with S() as s:
        _add_key(s, db_org_id, "anthropic")
        assert resolve_default_model(s, db_org_id) == "anthropic/claude-sonnet-4-6"


def test_picks_openrouter_default_when_only_openrouter(db_engine, db_org_id, monkeypatch):
    _base(monkeypatch)
    S = sessionmaker(bind=db_engine)
    with S() as s:
        _add_key(s, db_org_id, "openrouter")
        assert resolve_default_model(s, db_org_id) == "openrouter/deepseek/deepseek-chat"


def test_picks_by_priority_when_multiple(db_engine, db_org_id, monkeypatch):
    _base(monkeypatch)
    S = sessionmaker(bind=db_engine)
    with S() as s:
        _add_key(s, db_org_id, "openrouter")
        _add_key(s, db_org_id, "openai")
        # priorità [anthropic, openai, gemini, openrouter] → openai vince su openrouter
        assert resolve_default_model(s, db_org_id) == "openai/gpt-4o-mini"


def test_raises_when_no_provider(db_engine, db_org_id, monkeypatch):
    _base(monkeypatch)
    S = sessionmaker(bind=db_engine)
    with S() as s:
        with pytest.raises(NoProviderConfiguredError):
            resolve_default_model(s, db_org_id)
