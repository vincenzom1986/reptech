"""Impostazioni › Intelligenza artificiale: deployment dichiarati, profili, blocco dei dati reali."""
import io

from app.reptech import ai_config as A
from app.reptech import rdi_jobs as J


def test_residency_problems_only_for_api_models():
    deps = [{"name": "gpt-6-sol", "kind": "llm", "residency": "global"},
            {"name": "text-embedding-3-large", "kind": "embedding", "residency": "eu"}]
    ok = {"llm_model": "", "embedding_model": "azure/text-embedding-3-large"}
    assert A.residency_problems(deps, ok) == []
    assert A.residency_problems(deps, {"llm_model": "", "embedding_model": "intfloat/multilingual-e5-large"}) == []
    p = A.residency_problems(deps, {"llm_model": "azure/gpt-6-sol", "embedding_model": "azure/te-nuovo"})
    assert len(p) == 2 and "Global" in p[0] and "non dichiarata" in p[1]


def test_clean_deployments_rejects_bad_input():
    import pytest
    for bad in ([{"name": "", "kind": "llm", "residency": "eu"}],
                [{"name": "a", "kind": "chat", "residency": "eu"}],
                [{"name": "a", "kind": "llm", "residency": "usa"}],
                [{"name": "a", "kind": "llm", "residency": "eu"}, {"name": "A", "kind": "llm", "residency": "eu"}]):
        with pytest.raises(A.AiConfigError):
            A._clean_deployments(bad)


def test_api_config_profiles_activate_and_audit(client, db):
    r = client.get("/ai-config").json()
    names = [p["name"] for p in r["profiles"]]
    assert names == ["Prova 17/12 – consigliato", "Foundry spento", "Massima accuratezza"]
    assert r["active_profile"] is None
    # attivazione: le impostazioni correnti diventano quelle del profilo
    a = client.post("/ai-config/profiles/Foundry spento/activate")
    assert a.status_code == 200 and a.json()["values"]["sentiment_engine"] == "local"
    r = client.get("/ai-config").json()
    assert r["active_profile"] == "Foundry spento" and r["active_modified"] is False
    client.put("/rdi/settings", json={"values": {"llm_timeout": 30}})
    assert client.get("/ai-config").json()["active_modified"] is True
    # il profilo attivo non si elimina; gli altri sì
    assert client.delete("/ai-config/profiles/Foundry spento").status_code == 409
    assert client.delete("/ai-config/profiles/Massima accuratezza").status_code == 204
    # salvataggio con validazione delle impostazioni
    bad = client.put("/ai-config/profiles", json={"name": "X", "values": {"llm_reasoning_effort": "massimo"}})
    assert bad.status_code == 422
    ok = client.put("/ai-config/profiles", json={"name": "Mio", "values": {"llm_timeout": 45}, "description": "d"})
    assert ok.status_code == 200 and ok.json()["profile"]["values"]["llm_timeout"] == 45
    ren = client.put("/ai-config/profiles", json={"name": "Foundry spento (B)", "original_name": "Foundry spento",
                                                  "values": {"sentiment_engine": "local"}})
    assert ren.status_code == 200 and client.get("/ai-config").json()["active_profile"] == "Foundry spento (B)"
    body = client.get("/audit/events").json()
    ev = [e["event"] for e in (body if isinstance(body, list) else body.get("events", body.get("items", [])))]
    assert "config.ai_profile" in ev


def test_real_data_run_blocked_on_global_deployment(client):
    from tests.test_rdi_product import _files
    client.put("/rdi/settings", json={"values": {"llm_model": "azure/gpt-6-sol", "embedding_model": ""}})
    client.put("/ai-config/deployments", json={"deployments": [
        {"name": "gpt-6-sol", "kind": "llm", "residency": "global"}]})
    import json
    r = client.post("/rdi/runs", files=_files(), data={"overrides": json.dumps({"dati_reali": True})})
    assert r.status_code == 422 and "Global" in r.json()["detail"]
    # senza dati reali (prove interne) si può
    r = client.post("/rdi/runs", files=_files(), data={"overrides": json.dumps({"sentiment_engine": "local",
                                                                               "topic_engine": "local"})})
    assert r.status_code == 202
    # deployment in zona UE: i dati reali passano e il giro lo registra
    client.put("/ai-config/deployments", json={"deployments": [
        {"name": "gpt-6-sol", "kind": "llm", "residency": "eu"}]})
    r = client.post("/rdi/runs", files=_files(), data={"overrides": json.dumps({"dati_reali": True})})
    assert r.status_code == 202
    assert client.get(f"/rdi/runs/{r.json()['id']}").json()["config"]["dati_reali"] is True


def test_deployments_validation_and_test_without_key(client, monkeypatch):
    monkeypatch.delenv("AZURE_API_KEY", raising=False)
    assert client.put("/ai-config/deployments", json={"deployments": [{"name": "x", "kind": "x",
                                                                        "residency": "eu"}]}).status_code == 422
    r = client.post("/ai-config/deployments/test", json={"name": "gpt-6-sol"}).json()
    assert r["ok"] is False and "chiave" in r["error"].lower()


def test_deployment_test_calls_model_without_temperature(client, monkeypatch):
    seen = {}

    def fake_complete(messages, **kw):
        seen.update(kw)
        return "pronto"
    monkeypatch.setenv("AZURE_API_KEY", "k")
    monkeypatch.setattr("app.ingest.ai.llm.complete", fake_complete)
    r = client.post("/ai-config/deployments/test", json={"name": "gpt-6-sol"}).json()
    assert r["ok"] and seen["model"] == "azure/gpt-6-sol" and "temperature" not in seen


def test_non_admin_forbidden(raw_client):
    assert raw_client.get("/ai-config").status_code in (401, 403)


def test_profile_name_with_slash_activates_and_deletes(client):
    """«Prova 17/12 – consigliato»: la barra, codificata come %2F, non deve rompere la rotta."""
    from urllib.parse import quote
    name = "Prova 17/12 – consigliato"
    client.get("/ai-config")                                   # crea i profili iniziali
    a = client.post(f"/ai-config/profiles/{quote(name, safe='')}/activate")
    assert a.status_code == 200, a.text
    assert client.get("/ai-config").json()["active_profile"] == name
    client.post("/ai-config/profiles/Foundry spento/activate")
    assert client.delete(f"/ai-config/profiles/{quote(name, safe='')}").status_code == 204


def test_embedding_deployment_test_without_numpy(client, monkeypatch):
    class R:
        data = [{"embedding": [0.1] * 3072, "index": 0}]
    seen = {}

    def fake_embedding(**kw):
        seen.update(kw)
        return R()
    monkeypatch.setenv("AZURE_API_KEY", "k")
    monkeypatch.setattr("litellm.embedding", fake_embedding)
    r = client.post("/ai-config/deployments/test", json={"name": "text-embedding-3-large", "kind": "embedding"}).json()
    assert r["ok"] and "3072" in r["reply"] and seen["model"] == "azure/text-embedding-3-large"
