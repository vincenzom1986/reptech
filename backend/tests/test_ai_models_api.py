def test_ai_models_filters_by_provider_key(client, org_key, monkeypatch):
    org_key("anthropic")  # chiave salvata dall'org (l'env del server non conta)
    monkeypatch.setenv("OPENAI_API_KEY", "env-ignored")
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    body = client.get("/ai/models").json()
    ids = [m["id"] for m in body["models"]]
    assert all(i.startswith("anthropic/") for i in ids)
    assert "anthropic/claude-sonnet-4-6" in ids
    assert not any(i.startswith("openai/") for i in ids)
    assert body["default"] == "anthropic/claude-sonnet-4-6"


def test_ai_models_empty_without_keys(client, monkeypatch):
    # anche con chiavi nell'env del server: senza ProviderKey dell'org nessun modello
    monkeypatch.setenv("ANTHROPIC_API_KEY", "env-ignored")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    body = client.get("/ai/models").json()
    assert body["models"] == []
    assert body["default"] is None
