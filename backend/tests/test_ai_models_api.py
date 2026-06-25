def test_ai_models_filters_by_provider_key(client, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    body = client.get("/ai/models").json()
    ids = [m["id"] for m in body["models"]]
    assert all(i.startswith("anthropic/") for i in ids)
    assert "anthropic/claude-sonnet-4-6" in ids
    assert not any(i.startswith("openai/") for i in ids)
    assert body["default"] == "anthropic/claude-sonnet-4-6"


def test_ai_models_empty_without_keys(client, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    body = client.get("/ai/models").json()
    assert body["models"] == []
