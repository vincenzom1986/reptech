from app.models import ProviderKey


def test_list_keys_unconfigured(client, monkeypatch):
    for env in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "OPENROUTER_API_KEY", "GEMINI_API_KEY",
                "AZURE_API_KEY", "AZURE_AI_API_KEY"):
        monkeypatch.delenv(env, raising=False)
    r = client.get("/settings/llm-keys")
    assert r.status_code == 200
    body = r.json()
    provs = {x["provider"] for x in body}
    assert provs == {"anthropic", "openai", "openrouter", "gemini", "azure", "azure_ai"}
    assert all(x["configured"] is False and x["source"] is None and x["hint"] is None for x in body)


def test_set_key_stores_encrypted_and_masks(client, db_engine):
    r = client.put("/settings/llm-keys/anthropic", json={"key": "sk-ant-SECRET7890"})
    assert r.status_code == 200
    st = r.json()
    assert st["configured"] is True and st["source"] == "db"
    assert st["hint"] == "…7890" and "SECRET" not in (st["hint"] or "")
    # la riga DB non contiene il plaintext
    from sqlalchemy.orm import sessionmaker
    db = sessionmaker(bind=db_engine)()
    row = db.query(ProviderKey).filter(ProviderKey.provider == "anthropic").first()
    assert row is not None and "SECRET" not in row.encrypted_key
    db.close()


def test_set_key_rejects_empty(client):
    r = client.put("/settings/llm-keys/anthropic", json={"key": "  "})
    assert r.status_code == 422


def test_set_key_rejects_unknown_provider(client):
    r = client.put("/settings/llm-keys/nope", json={"key": "x"})
    assert r.status_code == 422


def test_delete_key(client):
    client.put("/settings/llm-keys/openai", json={"key": "sk-openai-1234"})
    r = client.delete("/settings/llm-keys/openai")
    assert r.status_code == 204
    r2 = client.delete("/settings/llm-keys/openai")
    assert r2.status_code == 404


def test_test_endpoint_without_key_is_422(client, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    r = client.post("/settings/llm-keys/gemini/test")
    assert r.status_code == 422


def test_test_endpoint_ok_with_mocked_complete(client, monkeypatch):
    client.put("/settings/llm-keys/gemini", json={"key": "g-key-1234"})
    monkeypatch.setattr("app.api.settings.complete", lambda *a, **k: "pong")
    r = client.post("/settings/llm-keys/gemini/test")
    assert r.status_code == 200 and r.json() == {"ok": True}


def test_test_endpoint_reports_error(client, monkeypatch):
    client.put("/settings/llm-keys/gemini", json={"key": "g-key-1234"})
    def boom(*a, **k):
        raise RuntimeError("401 unauthorized")
    monkeypatch.setattr("app.api.settings.complete", boom)
    r = client.post("/settings/llm-keys/gemini/test")
    assert r.status_code == 200
    assert r.json()["ok"] is False and "unauthorized" in r.json()["error"]
