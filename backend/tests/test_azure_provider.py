"""Azure AI Foundry come provider LLM: chiave per org/env, deployment da AZURE_MODELS."""
from sqlalchemy.orm import sessionmaker

from app.ai.models import available_models, azure_models, provider_default_model, resolve_default_model
from app.config import settings
from app.models import ProviderKey

_ENV = ["ANTHROPIC_API_KEY", "OPENAI_API_KEY", "OPENROUTER_API_KEY", "GEMINI_API_KEY", "AZURE_API_KEY",
        "AZURE_AI_API_KEY"]


def _base(monkeypatch, models=""):
    for k in _ENV:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(settings, "llm_model", "anthropic/claude-sonnet-4-6")
    monkeypatch.setattr(settings, "azure_models", models)


def test_azure_models_parsing(monkeypatch):
    _base(monkeypatch, " azure/gpt-4.1 , azure_ai/mistral-large, openai/gpt-4o, nonsense ,")
    assert [m["id"] for m in azure_models()] == ["azure/gpt-4.1", "azure_ai/mistral-large"]
    assert provider_default_model("azure") == "azure/gpt-4.1"
    assert provider_default_model("azure_ai") == "azure_ai/mistral-large"
    assert provider_default_model("openrouter") == "openrouter/deepseek/deepseek-chat"


def test_only_azure_configured_resolves_to_first_deployment(db_engine, db_org_id, monkeypatch):
    _base(monkeypatch, "azure/gpt-4.1-mini,azure/gpt-4.1")
    monkeypatch.setenv("AZURE_API_KEY", "k")
    with sessionmaker(bind=db_engine)() as s:
        assert resolve_default_model(s, db_org_id) == "azure/gpt-4.1-mini"
        assert [m["id"] for m in available_models(s, db_org_id)] == ["azure/gpt-4.1-mini", "azure/gpt-4.1"]


def test_llm_model_env_pointing_to_azure_is_kept(db_engine, db_org_id, monkeypatch):
    _base(monkeypatch, "azure/gpt-4.1")
    monkeypatch.setattr(settings, "llm_model", "azure/gpt-4.1")
    with sessionmaker(bind=db_engine)() as s:
        s.add(ProviderKey(org_id=db_org_id, provider="azure", encrypted_key="x"))
        s.commit()
        assert resolve_default_model(s, db_org_id) == "azure/gpt-4.1"


def test_key_test_endpoint_without_deployments(client, monkeypatch):
    _base(monkeypatch, "")
    monkeypatch.setenv("AZURE_API_KEY", "k")
    r = client.post("/settings/llm-keys/azure/test")
    assert r.status_code == 200
    assert r.json() == {"ok": False, "error": "Nessun deployment dichiarato in AZURE_MODELS per questo provider."}
    assert {k["provider"] for k in client.get("/settings/llm-keys").json()} >= {"azure", "azure_ai"}
