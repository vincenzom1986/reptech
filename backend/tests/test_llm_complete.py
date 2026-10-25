import sys
import types

import pytest


def _fake_litellm(captured):
    mod = types.ModuleType("litellm")

    def completion(**kwargs):
        captured.update(kwargs)
        return types.SimpleNamespace(
            choices=[types.SimpleNamespace(message=types.SimpleNamespace(content="ok"))]
        )

    mod.completion = completion
    return mod


def test_complete_injects_resolved_api_key(monkeypatch, db_engine, db_org_id, ai_on):
    from sqlalchemy.orm import sessionmaker
    captured: dict = {}
    monkeypatch.setitem(sys.modules, "litellm", _fake_litellm(captured))
    monkeypatch.setattr("app.security.keys.resolve_api_key",
                        lambda provider, db=None, org_id=None: "sk-test")
    from app.ingest.ai.llm import complete
    db = sessionmaker(bind=db_engine)()

    out = complete([{"role": "user", "content": "hi"}], model="openai/gpt-4o",
                   db=db, org_id=db_org_id)
    db.close()
    assert out == "ok"
    assert captured["model"] == "openai/gpt-4o"
    assert captured["api_key"] == "sk-test"


def test_complete_refuses_when_org_key_unresolved(monkeypatch, db_engine, db_org_id, ai_on):
    # senza chiave dell'org NON si chiama litellm: senza api_key esplicita
    # LiteLLM leggerebbe da solo l'env del server, vietato per le richieste di un'org
    from sqlalchemy.orm import sessionmaker
    from app.ai.errors import NoProviderConfiguredError
    captured: dict = {}
    monkeypatch.setitem(sys.modules, "litellm", _fake_litellm(captured))
    monkeypatch.setattr("app.security.keys.resolve_api_key",
                        lambda provider, db=None, org_id=None: None)
    from app.ingest.ai.llm import complete
    db = sessionmaker(bind=db_engine)()

    with pytest.raises(NoProviderConfiguredError):
        complete([{"role": "user", "content": "hi"}], model="openai/gpt-4o",
                 db=db, org_id=db_org_id)
    db.close()
    assert captured == {}


def test_complete_offline_omits_api_key_when_env_missing(monkeypatch):
    # percorso offline (pacchetto ml/): senza env lascia a LiteLLM la sua risoluzione
    captured: dict = {}
    monkeypatch.setitem(sys.modules, "litellm", _fake_litellm(captured))
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    from app.ingest.ai.llm import complete
    complete([{"role": "user", "content": "hi"}], model="openai/gpt-4o", offline=True)
    assert captured["model"] == "openai/gpt-4o"
    assert "api_key" not in captured
