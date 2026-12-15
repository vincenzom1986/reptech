"""Classificazione testi nel prodotto: impostazioni, anteprima, coda, worker, risultati (API)."""
from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

import pytest
from sqlalchemy.orm import sessionmaker

from app.models import RdiRun
from app.reptech import rdi_jobs as J

TAX = json.dumps([
    {"nome": "Mutui", "parent_is_a": None, "propagazione": False},
    {"nome": "Surroga", "parent_is_a": "Mutui", "propagazione": True},
    {"nome": "Carte", "parent_is_a": None, "propagazione": False},
]).encode()


def _train(n=60) -> bytes:
    rows = ['"id";"testo";"sentiment";"topic"']
    for i in range(n):
        k = i % 3
        t = [f"la surroga del mutuo è un disastro {i}", f"la carta funziona ottimamente {i}", f"oggi piove a Roma {i}"][k]
        s = ["negativo", "positivo", "neutro"][k]
        tp = ["Mutui|Surroga", "Carte", ""][k]
        rows.append(f'"{i}";"{t}";"{s}";"{tp}"')
    return ("\n".join(rows) + "\n").encode()


def _test(n=30) -> bytes:
    rows = ['"id";"testo"']
    for i in range(n):
        t = [f"surroga del mutuo disastrosa {i}", f"carta ottima {i}", f"traffico in città {i}"][i % 3]
        rows.append(f'"t{i}";"{t}"')
    return ("\n".join(rows) + "\n").encode()


def _files():
    return {"train": ("train.csv", _train(), "text/csv"), "test": ("test.csv", _test(), "text/csv"),
            "taxonomy": ("tassonomia.json", TAX, "application/json")}


LOCAL_ONLY = {"embedding_model": "", "sentiment_engine": "local", "topic_engine": "local", "tm_sizes": "3,5"}


# --- impostazioni ------------------------------------------------------------------------------

def test_settings_defaults_validate_and_save(db, db_org_id):
    v = J.get_settings(db, db_org_id)
    assert v["sentiment_engine"] == "auto" and v["seed"] == 42 and v["llm_model"] == ""
    out = J.save_settings(db, db_org_id, {"seed": "7", "tm_sizes": "15, 5,5", "llm_model": " azure/gpt4o "}, "a@b")
    assert out["seed"] == 7 and out["tm_sizes"] == "5,15" and out["llm_model"] == "azure/gpt4o"
    assert J.get_settings(db, db_org_id)["seed"] == 7
    for bad in ({"nope": 1}, {"seed": -1}, {"llm_concurrency": "x"}, {"sentiment_engine": "magic"},
                {"azure_api_base": "http://insicuro"}, {"tm_sizes": "1"}):
        with pytest.raises(J.SettingsError):
            J.validate_values(bad)


def test_run_config_and_endpoint():
    cfg = J.run_config({**J.DEFAULTS, "embedding_model": "", "llm_model": "azure/dep", "tm_sizes": "4,8",
                        "azure_api_base": "https://x.openai.azure.com", "azure_api_version": "2024-10-21"})
    assert cfg.embedding_model is None and cfg.llm_model == "azure/dep" and cfg.tm_sizes == (4, 8)
    assert J.llm_endpoint({"llm_model": "azure/dep", "azure_api_base": "https://x", "azure_api_version": "v"}) == \
        {"api_base": "https://x", "api_version": "v"}
    assert J.llm_endpoint({"llm_model": "openai/gpt-4o-mini", "azure_api_base": "https://x"}) == {}


def test_preview_reports_columns_and_errors():
    p = J.preview(_train(), "train.csv", _test(), "test.csv", TAX, "tassonomia.json")
    assert p["ok"], p["errors"]
    assert p["taxonomy"]["topic"] == 3 and p["taxonomy"]["con_propagazione"] == 1
    assert p["train"]["colonne"]["sentiment"] == "sentiment" and p["train"]["righe"] == 60
    assert p["test"]["righe"] == 30 and len(p["test"]["esempi"]) == 6
    bad = J.preview(_train(), "train.csv", _test(), "test.csv", b"{non json", "t.json")
    assert not bad["ok"] and bad["errors"][0].startswith("Tassonomia") and bad["test"] is not None


# --- API ---------------------------------------------------------------------------------------

def test_api_settings_roundtrip(client):
    r = client.get("/rdi/settings")
    assert r.status_code == 200
    body = r.json()
    assert {f["key"] for f in body["schema"]} >= {"llm_model", "sentiment_engine", "unclassified_mode"}
    r = client.put("/rdi/settings", json={"values": {"seed": 3}})
    assert r.status_code == 200 and r.json()["values"]["seed"] == 3
    assert client.put("/rdi/settings", json={"values": {"seed": "x"}}).status_code == 422


def test_api_preview(client):
    r = client.post("/rdi/preview", files=_files())
    assert r.status_code == 200 and r.json()["ok"]


def test_api_rejects_llm_only_without_model(client):
    r = client.post("/rdi/runs", files=_files(), data={"overrides": json.dumps({"sentiment_engine": "llm"})})
    assert r.status_code == 422 and "LLM" in r.json()["detail"]


def test_status_and_heartbeat(client, db):
    s = client.get("/rdi/status").json()
    assert s["worker"]["online"] is False and s["queue"] == {"queued": 0, "running": 0}
    J.beat(db, "ml", {"pid": 1})
    s = client.get("/rdi/status").json()
    assert s["worker"]["online"] is True and s["worker"]["info"] == {"pid": 1}


def test_llm_test_without_model_or_key(client, monkeypatch):
    assert client.post("/rdi/llm-test", json={}).json()["ok"] is False
    monkeypatch.delenv("AZURE_API_KEY", raising=False)
    r = client.post("/rdi/llm-test", json={"values": {"llm_model": "azure/dep"}}).json()
    assert r["ok"] is False and "chiave" in r["error"]


def test_llm_test_calls_model_with_endpoint(client, monkeypatch):
    seen = {}

    def fake_complete(messages, **kw):
        seen.update(kw)
        return "pronto"
    monkeypatch.setenv("AZURE_API_KEY", "k-test")
    monkeypatch.setattr("app.ingest.ai.llm.complete", fake_complete)
    r = client.post("/rdi/llm-test", json={"values": {"llm_model": "azure/dep",
                                                      "azure_api_base": "https://x.openai.azure.com"}}).json()
    assert r["ok"] and r["reply"] == "pronto"
    assert seen["api_key"] == "k-test" and seen["api_base"] == "https://x.openai.azure.com" and seen["model"] == "azure/dep"


def test_queue_cancel_delete_and_isolation(client, db, db_engine):
    r = client.post("/rdi/runs", files=_files(), data={"label": "prova", "overrides": json.dumps(LOCAL_ONLY)})
    assert r.status_code == 202
    run = r.json()
    assert run["status"] == "queued" and run["label"] == "prova" and run["files"]["train"] == "train.csv"
    assert [x["id"] for x in client.get("/rdi/runs").json()] == [run["id"]]
    assert client.get(f"/rdi/runs/{run['id']}/download").status_code == 409
    assert client.post(f"/rdi/runs/{run['id']}/cancel").json()["status"] == "cancelled"
    assert client.post(f"/rdi/runs/{run['id']}/cancel").status_code == 409
    # un giro di un'altra organizzazione non è visibile
    from app.models import Organization
    other = Organization(name="Altra")
    db.add(other)
    db.commit()
    foreign = J.create_run(db, other.id, files={"train": ("a", b"x"), "test": ("b", b"y"), "taxonomy": ("c", b"z")},
                           overrides=None, label=None, user=None)
    assert client.get(f"/rdi/runs/{foreign.id}").status_code == 404
    assert client.delete(f"/rdi/runs/{run['id']}").status_code == 204
    assert db.query(RdiRun).count() == 1


def test_requeue_stale(db, db_org_id):
    files = {"train": ("a", b"x"), "test": ("b", b"y"), "taxonomy": ("c", b"z")}
    a = J.create_run(db, db_org_id, files=files, overrides=None, label=None, user=None)
    b = J.create_run(db, db_org_id, files=files, overrides=None, label=None, user=None)
    a.status, b.status = "running", "cancel_requested"
    db.commit()
    assert J.requeue_stale(db) == 1
    db.refresh(a)
    db.refresh(b)
    assert a.status == "queued" and b.status == "cancelled"


def test_cancel_while_running(db, db_engine, db_org_id):
    from app.reptech.core.rdi.runner import RunCancelled
    run = J.create_run(db, db_org_id, files={"train": ("a", b"x"), "test": ("b", b"y"), "taxonomy": ("c", b"z")},
                       overrides=None, label=None, user=None)
    S = sessionmaker(bind=db_engine)
    assert J.claim_next(db).id == run.id

    def runner(inputs, out, cfg, progress, embedder, llm, live=None):
        with S() as s:
            s.get(RdiRun, run.id).status = "cancel_requested"
            s.commit()
        progress("passo", 1.0)                       # frac=1 forza la scrittura → legge la richiesta
        raise AssertionError("non deve arrivare qui")

    assert J.process(S, run.id, runner=runner, llm=False) == "cancelled"
    db.refresh(run)
    assert run.status == "cancelled" and run.result_zip is None and run.finished_at is not None


def test_worker_runs_end_to_end_and_results_download(client, db, db_engine):
    pytest.importorskip("sklearn")
    from app.reptech.worker import run_rdi_once
    r = client.post("/rdi/runs", files=_files(), data={"overrides": json.dumps(LOCAL_ONLY)})
    rid = r.json()["id"]
    S = sessionmaker(bind=db_engine)
    assert run_rdi_once(S) is True
    assert run_rdi_once(S) is False                  # coda vuota
    d = client.get(f"/rdi/runs/{rid}").json()
    assert d["status"] == "done", d
    assert d["frac"] == 1.0 and d["log"] and d["summary"]["dati"] == {"train": 60, "test": 30}
    assert all(v["ok"] for v in d["summary"]["validazione"]), d["summary"]["validazione"]
    names = {f["name"] for f in client.get(f"/rdi/runs/{rid}/files").json()}
    assert names >= {"predizioni_classificazione.csv", "assegnazioni_topic_modeling.csv",
                     "descrizione_topic_modeling.csv", "metodologia.md", "metodologia.pdf", "report.json"}
    z = client.get(f"/rdi/runs/{rid}/download")
    assert z.status_code == 200 and z.headers["content-type"] == "application/zip"
    pdf = client.get(f"/rdi/runs/{rid}/download", params={"file": "metodologia.pdf"})
    assert pdf.headers["content-type"] == "application/pdf" and pdf.content.startswith(b"%PDF")
    with zipfile.ZipFile(io.BytesIO(z.content)) as zf:
        csv_in_zip = zf.read("predizioni_classificazione.csv")
    one = client.get(f"/rdi/runs/{rid}/download", params={"file": "predizioni_classificazione.csv"})
    assert one.content == csv_in_zip and one.content.startswith(b'"id";"sentiment";"topic"\n')
    assert client.get(f"/rdi/runs/{rid}/download", params={"file": "../x"}).status_code == 404
    # il worker ha battuto il cuore durante il giro
    assert client.get("/rdi/status").json()["worker"]["online"] is True


def test_process_uses_injected_llm_and_resolved_key(db, db_engine, db_org_id, monkeypatch):
    """build_llm risolve la chiave una volta e la passa a ogni chiamata (niente DB nei thread)."""
    captured = {}

    def fake_litellm_complete(model, **kw):
        captured.update(kw, model=model)
        return lambda messages: "[]"
    monkeypatch.setenv("OPENAI_API_KEY", "k-openai")
    monkeypatch.setattr("app.reptech.core.rdi.llm.litellm_complete", fake_litellm_complete)
    eng = J.build_llm(db, db_org_id, {**J.DEFAULTS, "llm_model": "openai/gpt-4o-mini", "llm_batch_size": 5})
    assert eng.model == "openai/gpt-4o-mini" and eng.batch_size == 5 and eng.concurrency == 8
    assert captured["api_key"] == "k-openai" and "api_base" not in captured
    assert J.build_llm(db, db_org_id, J.DEFAULTS) is None


def test_llm_that_cannot_be_built_is_reported_in_the_run_log(db, db_engine, db_org_id, monkeypatch):
    """Es. chiave in DB non decifrabile dal worker (APP_ENCRYPTION_KEY diversa): si va avanti in locale,
    ma il motivo resta visibile nel registro del giro."""
    run = J.create_run(db, db_org_id, files={"train": ("a", b"x"), "test": ("b", b"y"), "taxonomy": ("c", b"z")},
                       overrides={"llm_model": "azure/dep"}, label=None, user=None)
    S = sessionmaker(bind=db_engine)
    J.claim_next(db)

    def boom(*a, **k):
        raise ValueError("InvalidToken")
    monkeypatch.setattr(J, "build_llm", boom)
    seen = {}

    def runner(inputs, out, cfg, progress, embedder, llm, live=None):
        seen["llm"] = llm
        raise RuntimeError("stop")
    assert J.process(S, run.id, runner=runner) == "failed"
    db.refresh(run)
    assert seen["llm"] is None
    assert "azure/dep non utilizzabile" in run.progress["log"][0] and "InvalidToken" in run.progress["log"][0]


def test_llm_params_reasoning_and_v1_endpoint(client, monkeypatch):
    """Endpoint Foundry v1 (…/openai/v1, nessuna versione API) + livello di ragionamento."""
    v = {"llm_model": "azure/sol", "azure_api_base": "https://r.services.ai.azure.com/openai/v1",
         "llm_reasoning_effort": "low"}
    assert J.llm_params({**J.DEFAULTS, **v}) == {"api_base": "https://r.services.ai.azure.com/openai/v1",
                                                 "api_version": "2025-04-01-preview", "reasoning_effort": "low"}
    assert "reasoning_effort" not in J.llm_params({**J.DEFAULTS, "llm_model": "azure/gpt41"})
    import pytest
    with pytest.raises(J.SettingsError):
        J.validate_values({"llm_reasoning_effort": "massimo"})
    # un URL incollato con /responses in fondo viene ripulito (litellm aggiunge da sé il percorso)
    assert J.validate_values({"azure_api_base": "https://r.services.ai.azure.com/openai/v1/responses"}) == \
        {"azure_api_base": "https://r.services.ai.azure.com"}
    assert J.validate_values({"azure_api_base": "https://x.openai.azure.com/"}) == \
        {"azure_api_base": "https://x.openai.azure.com"}

    seen = {}

    def fake_complete(messages, **kw):
        seen.update(kw)
        return "pronto"
    monkeypatch.setenv("AZURE_API_KEY", "k-test")
    monkeypatch.setattr("app.ingest.ai.llm.complete", fake_complete)
    assert client.post("/rdi/llm-test", json={"values": v}).json()["ok"]
    assert seen["reasoning_effort"] == "low"

    llm = J.build_llm(None, 1, {**J.DEFAULTS, **v})
    assert llm is not None


def test_build_embedder_api_and_local(monkeypatch):
    """Embedding via API (Foundry) con la chiave dell'org; i modelli locali li carica il runner (None)."""
    assert J.build_embedder(None, 1, {**J.DEFAULTS}) is None
    seen = {}

    def fake_api(model, **kw):
        seen.update(model=model, **kw)
        return "EMB"
    monkeypatch.setattr("app.reptech.core.rdi.local.api_embedder", fake_api)
    monkeypatch.setenv("AZURE_API_KEY", "k-az")
    v = {**J.DEFAULTS, "embedding_model": "azure_ai/Cohere-Embed-V5-Pro",
         "azure_api_base": "https://r.services.ai.azure.com"}
    assert J.build_embedder(None, 1, v) == "EMB"
    assert seen["api_key"] == "k-az" and seen["api_version"] is None      # chiave azure riusata per azure_ai
    J.build_embedder(None, 1, {**v, "embedding_model": "azure/text-embedding-3-large"})
    assert seen["api_version"] == "2025-04-01-preview"
    assert J.validate_values({"embedding_model": "azure/text-embedding-3-large"})
    # Cohere Embed V5 su Foundry non espone l'API di embedding (404 api_not_supported): non è un'opzione
    import pytest
    with pytest.raises(J.SettingsError):
        J.validate_values({"embedding_model": "azure_ai/Cohere-Embed-V5-Pro"})


def test_api_embedder_batches_normalizes_and_azure_ai_endpoint(monkeypatch):
    import sys
    import types

    np = pytest.importorskip("numpy")
    calls = []

    def embedding(model, input, **kw):
        calls.append((model, len(input), kw.get("api_base")))
        return types.SimpleNamespace(data=[{"index": i, "embedding": [3.0, 4.0]} for i in range(len(input))])
    monkeypatch.setitem(sys.modules, "litellm", types.SimpleNamespace(embedding=embedding))
    from app.reptech.core.rdi.local import api_embedder
    emb = api_embedder("azure_ai/Cohere-Embed-V5-Pro", api_key="k", api_base="https://r.services.ai.azure.com",
                       batch_size=2)
    m = emb(["a", "b", "c"])
    assert m.shape == (3, 2) and np.allclose(m[0], [0.6, 0.8])
    assert len(calls) == 2 and calls[0][2] == "https://r.services.ai.azure.com/models"


def test_embedding_prefix_per_family():
    from app.reptech.core.rdi.local import embedding_prefix
    assert embedding_prefix("intfloat/multilingual-e5-base") == "query: "
    assert embedding_prefix("intfloat/multilingual-e5-large-instruct").startswith("Instruct: ")
    assert embedding_prefix("Qwen/Qwen3-Embedding-0.6B").endswith("Query: ")
    assert embedding_prefix("BAAI/bge-m3") == "" and embedding_prefix("paraphrase-multilingual-MiniLM-L12-v2") == ""


def test_sentence_embedder_returns_float32(monkeypatch):
    import sys
    import types

    np = pytest.importorskip("numpy")

    class FakeST:
        def __init__(self, *a, **k):
            pass

        def encode(self, texts, **kw):
            return np.ones((len(texts), 3), dtype="float16")
    monkeypatch.setitem(sys.modules, "sentence_transformers", types.SimpleNamespace(SentenceTransformer=FakeST))
    from app.reptech.core.rdi.local import sentence_embedder
    assert sentence_embedder("intfloat/multilingual-e5-large-instruct")(["a"]).dtype == np.float32


def test_worker_info_cache_uses_full_repo_ids(monkeypatch):
    seen = []
    import huggingface_hub
    monkeypatch.setattr(huggingface_hub, "try_to_load_from_cache",
                        lambda repo, fname: seen.append(repo) or ("/x" if repo.startswith("intfloat/") else None))
    info = J.worker_info()["embedding_in_cache"]
    assert J.hf_repo_id("paraphrase-multilingual-MiniLM-L12-v2") == \
        "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    assert "intfloat/multilingual-e5-large" in seen and info["intfloat/multilingual-e5-large"] is True
    assert "azure/text-embedding-3-large" not in info               # via API: nessuna cache locale
    assert J.EMBEDDINGS[0]["value"] == "intfloat/multilingual-e5-large"


def test_review_settings_in_schema_and_run_config():
    by_key = {f["key"]: f for f in J.SCHEMA}
    for k in ("review_margin", "review_band", "review_tm_sim", "review_rationale_timeout"):
        assert by_key[k]["group"] == "Revisione" and by_key[k]["type"] == "number"
    assert (J.DEFAULTS["review_margin"], J.DEFAULTS["review_band"], J.DEFAULTS["review_tm_sim"],
            J.DEFAULTS["review_rationale_timeout"]) == (15, 15, 30, 60)
    cfg = J.run_config({**J.DEFAULTS, "review_margin": 20})
    assert cfg.review_margin == 0.20 and cfg.review_band == 0.15 and cfg.review_tm_sim == 0.30
    assert cfg.review_rationale_timeout == 60.0
    assert J.run_config({"seed": 1}).review_margin == 0.15            # giri vecchi senza le chiavi nuove
    with pytest.raises(J.SettingsError):
        J.validate_values({"review_margin": 80})


def test_process_saves_review_predictions_and_live_progress(db, db_engine, db_org_id):
    from types import SimpleNamespace
    run = J.create_run(db, db_org_id, files={"train": ("a", b"x"), "test": ("b", b"y"), "taxonomy": ("c", b"z")},
                       overrides=None, label=None, user=None)
    S = sessionmaker(bind=db_engine)
    J.claim_next(db)
    llm = SimpleNamespace(calls=4, errors=1, seconds=2.0, info={"modello": "fake"})

    def runner(inputs, out, cfg, progress, embedder, llm, live=None):
        live.setdefault("incerti", {})["sentiment"] = 7
        progress("Task 1 — sentiment: 7 casi incerti segnati per la revisione", 0.37)
        with S() as s:
            p = s.get(RdiRun, run.id).progress
        assert p["incerti"] == {"sentiment": 7}
        assert p["llm"] == {"chiamate": 4, "errori": 1, "secondi_medi": 0.5}
        (Path(out) / "x.txt").write_text("ok")
        return SimpleNamespace(
            ok=True, seconds=1.0, tasks={}, validation=[], data={}, taxonomy={},
            review={"version": 1, "tasks": {"sentiment": {"criterion": "c", "found": 7, "cases": [{}] * 7},
                                            "topic": {"criterion": "c", "found": 0, "cases": []},
                                            "topic_modeling": {"criterion": "c", "found": 2, "cases": [{}, {}]}}},
            predictions={"ids": ["1"]})
    assert J.process(S, run.id, runner=runner, llm=llm) == "done"
    db.refresh(run)
    assert run.review["version"] == 1 and run.predictions == {"ids": ["1"]}
    assert run.summary["revisione"] == {"sentiment": 7, "topic": 0, "topic_modeling": 2}
    assert run.progress["incerti"] == {"sentiment": 7} and run.progress["llm"]["chiamate"] == 4


def test_run_detail_exposes_live_progress(client, db):
    rid = client.post("/rdi/runs", files=_files(), data={"overrides": json.dumps(LOCAL_ONLY)}).json()["id"]
    r = db.get(RdiRun, rid)
    r.progress = {"stage": "x", "frac": 0.3, "log": [], "incerti": {"sentiment": 3},
                  "llm": {"chiamate": 2, "errori": 0, "secondi_medi": 1.2}}
    db.commit()
    d = client.get(f"/rdi/runs/{rid}").json()
    assert d["live"] == {"incerti": {"sentiment": 3}, "llm": {"chiamate": 2, "errori": 0, "secondi_medi": 1.2}}
    assert "review" not in d and "predictions" not in d


def test_review_that_cannot_be_saved_does_not_lose_the_run(db, db_engine, db_org_id):
    from types import SimpleNamespace
    run = J.create_run(db, db_org_id, files={"train": ("a", b"x"), "test": ("b", b"y"), "taxonomy": ("c", b"z")},
                       overrides=None, label=None, user=None)
    S = sessionmaker(bind=db_engine)
    J.claim_next(db)

    def runner(inputs, out, cfg, progress, embedder, llm, live=None):
        (Path(out) / "x.txt").write_text("ok")
        return SimpleNamespace(ok=True, seconds=1.0, tasks={}, validation=[], data={}, taxonomy={},
                               review={"tasks": {"sentiment": {"cases": [{"bad": {1, 2}}]}}},
                               predictions={"ids": {3}})
    assert J.process(S, run.id, runner=runner) == "done"
    db.refresh(run)
    assert run.status == "done" and run.result_zip and run.review is None and run.predictions is None
    assert "revisione" not in run.summary
    assert any("non salvati" in line for line in run.progress["log"])


def test_live_llm_counters_refresh_between_steps(db, db_engine, db_org_id, monkeypatch):
    """Durante le chiamate all'LLM (minuti senza `step`) i contatori dal vivo si aggiornano lo stesso."""
    import time as _t
    from types import SimpleNamespace
    monkeypatch.setattr(J, "LIVE_LLM_SECONDS", 0.05)
    run = J.create_run(db, db_org_id, files={"train": ("a", b"x"), "test": ("b", b"y"), "taxonomy": ("c", b"z")},
                       overrides=None, label=None, user=None)
    S = sessionmaker(bind=db_engine)
    J.claim_next(db)
    llm = SimpleNamespace(calls=0, errors=0, seconds=0.0, info={"modello": "fake"})
    seen = []

    def runner(inputs, out, cfg, progress, embedder, llm, live=None):
        progress("task 1 — sentiment: LLM", 0.30)
        llm.calls, llm.seconds = 6, 3.0                 # chiamate in corso, nessun step
        deadline = _t.monotonic() + 3
        while _t.monotonic() < deadline:
            with S() as s:
                p = s.get(RdiRun, run.id).progress
            if (p.get("llm") or {}).get("chiamate") == 6:
                seen.append(p)
                break
            _t.sleep(0.02)
        (Path(out) / "x.txt").write_text("ok")
        return SimpleNamespace(ok=True, seconds=1.0, tasks={}, validation=[], data={}, taxonomy={})
    assert J.process(S, run.id, runner=runner, llm=llm) == "done"
    assert seen and seen[0]["llm"] == {"chiamate": 6, "errori": 0, "secondi_medi": 0.5}
    assert seen[0]["stage"] == "task 1 — sentiment: LLM"          # il resto dell'avanzamento non arretra
    db.refresh(run)
    assert run.progress["stage"] == "completato"                  # il timer è fermo: non sovrascrive la fine
    _t.sleep(0.2)
    db.expire_all()
    assert db.get(RdiRun, run.id).progress["stage"] == "completato"


def test_predictions_saved_alone_if_review_cannot_be_saved(db, db_engine, db_org_id):
    from types import SimpleNamespace
    run = J.create_run(db, db_org_id, files={"train": ("a", b"x"), "test": ("b", b"y"), "taxonomy": ("c", b"z")},
                       overrides=None, label=None, user=None)
    S = sessionmaker(bind=db_engine)
    J.claim_next(db)

    def runner(inputs, out, cfg, progress, embedder, llm, live=None):
        (Path(out) / "x.txt").write_text("ok")
        return SimpleNamespace(ok=True, seconds=1.0, tasks={}, validation=[], data={}, taxonomy={},
                               review={"tasks": {"sentiment": {"cases": [{"bad": {1, 2}}]}}},
                               predictions={"ids": ["1"]})
    assert J.process(S, run.id, runner=runner) == "done"
    db.refresh(run)
    assert run.review is None and run.predictions == {"ids": ["1"]} and "revisione" not in run.summary
