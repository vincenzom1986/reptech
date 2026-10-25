"""RepTech: nessuna classificazione LLM automatica (AI opzionale). La pipeline usa sempre il lessico."""
import io
import json

import pytest
from sqlalchemy.orm import sessionmaker

from app.api import reptech_jobs
from app.models import MentionEnrichment, ReptechModel
from tests.test_reptech_job import CSV, ENTI, _dict, _ingest

WARNING = ("Nuovi contenuti classificati con il lessico (gratuito). Per usare il modello AI attivo avvia "
           "«Esegui modello» in Monitoraggio modelli: vedrai prima la stima del costo.")


@pytest.fixture
def boom(monkeypatch):
    calls = []

    def _complete(*a, **k):
        calls.append(1)
        raise AssertionError("chiamata LLM non ammessa")
    monkeypatch.setattr("app.ingest.ai.llm.complete", _complete)
    return calls


@pytest.fixture
def inline(monkeypatch, db_engine):
    monkeypatch.setattr(reptech_jobs, "_spawn", lambda target: target())
    monkeypatch.setattr(reptech_jobs, "_SESSION_FACTORY", sessionmaker(bind=db_engine))


def _versions(db):
    return {e.model_versions["sentiment"] for e in
            db.query(MentionEnrichment).filter(MentionEnrichment.sentiment_class.isnot(None)).all()}


def test_confirm_with_org_key_uses_lexicon(client, inline, boom, org_key, db):
    org_key("anthropic")
    pid = client.post("/projects", json={"name": "RT", "kind": "reptech"}).json()["id"]
    db.add(ReptechModel(project_id=pid, version="llm:anthropic/claude-sonnet-4-6@v2", backend="llm",
                        params={"llm_model": "anthropic/claude-sonnet-4-6"}, label="x", active=True))
    db.commit()
    _dict(client, pid, ENTI, "enti")
    _ingest(client, pid)
    st = client.get(f"/projects/{pid}/reptech/enrich/status").json()
    assert st["status"] == "done" and st["warning"] == WARNING
    assert _versions(db) == {"lexicon@v1"}
    assert boom == []
    active = db.query(ReptechModel).filter_by(project_id=pid, active=True).one()
    assert active.backend == "llm"          # il lessico non scalza il modello LLM attivo


def test_no_active_llm_no_warning(client, inline, boom, org_key, db):
    org_key("anthropic")
    pid = client.post("/projects", json={"name": "RT", "kind": "reptech"}).json()["id"]
    _dict(client, pid, ENTI, "enti")
    _ingest(client, pid)
    st = client.get(f"/projects/{pid}/reptech/enrich/status").json()
    assert st["status"] == "done" and not st.get("warning")
    assert _versions(db) == {"lexicon@v1"} and boom == []


def test_dictionary_upload_does_not_call_llm(client, inline, boom, org_key, db):
    org_key("anthropic")
    pid = client.post("/projects", json={"name": "RT", "kind": "reptech"}).json()["id"]
    _ingest(client, pid)
    assert _dict(client, pid, ENTI, "enti").status_code == 201
    assert client.get(f"/projects/{pid}/reptech/enrich/status").json()["status"] == "done"
    assert _versions(db) <= {"lexicon@v1"} and boom == []


def test_model_run_still_uses_llm(client, inline, db, monkeypatch):
    from app.reptech.classifier import FakeReptechClassifier, LiteLLMReptechClassifier
    seen = []
    fake = FakeReptechClassifier(lambda it: seen.append(it.uid) or ("negativo", (), True))
    monkeypatch.setattr(LiteLLMReptechClassifier, "classify",
                        lambda self, items, topics, **kw: fake.classify(items, topics, **kw))
    pid = client.post("/projects", json={"name": "RT", "kind": "reptech"}).json()["id"]
    _dict(client, pid, ENTI, "enti")
    _ingest(client, pid)
    body = {"backend": "llm", "llm_model": "openrouter/deepseek/deepseek-chat"}
    r = client.post(f"/projects/{pid}/reptech/models/run", json=body)
    assert r.status_code == 202, r.text
    assert seen        # il percorso esplicito classifica col modello scelto
