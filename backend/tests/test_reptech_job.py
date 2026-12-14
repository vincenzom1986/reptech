import io
import json

import pytest
from sqlalchemy.orm import sessionmaker

from app.api import reptech_jobs
from app.models import Interlocution, MentionEnrichment
from app.reptech import pipeline
from app.reptech.classifier import FakeReptechClassifier
from tests.reptech_helpers import ENTI, TEMATICO

CSV = ("Id,Author,Message,Date,Parent Post Id\n"
       "A1,@anna,@bancaxyz conto bloccato aiuto,2026-05-04 09:00,\n"
       "R1,@bancaxyz,@anna ci scriva in DM,2026-05-04 10:00,A1\n"
       "B1,@bruno,Banca ABC app ottima,2026-05-05 09:00,\n").encode()


@pytest.fixture
def inline_jobs(monkeypatch, db_engine):
    monkeypatch.setattr(reptech_jobs, "_spawn", lambda target: target())
    monkeypatch.setattr(reptech_jobs, "_SESSION_FACTORY", sessionmaker(bind=db_engine))
    monkeypatch.setattr(pipeline, "CLASSIFIER_FACTORY", lambda: FakeReptechClassifier(
        lambda it: ("negativo", (), True) if "bloccato" in it.text_masked else ("positivo", (), False)))


def _dict(client, pid, obj, kind):
    return client.post(f"/projects/{pid}/reptech/dictionaries",
                       data={"kind": kind, "apply_now": "true"},
                       files={"file": (f"{kind}.json", io.BytesIO(json.dumps(obj).encode()), "application/json")})


def _ingest(client, pid, content=CSV):
    prev = client.post(f"/projects/{pid}/ingest/preview",
                       files={"files": ("t.csv", io.BytesIO(content), "text/csv")}).json()
    fp = prev["files"][0]
    mapping = {c["column"]: c["canonical_field"] for c in fp["proposed_mapping"] if c["canonical_field"]}
    return client.post(f"/projects/{pid}/ingest/confirm",
                       json={"upload_id": prev["upload_id"], "files": [{"dataset_id": fp["dataset_id"], "mapping": mapping}]})


def test_ingest_triggers_full_pipeline(client, inline_jobs, db):
    pid = client.post("/projects", json={"name": "RT", "kind": "reptech"}).json()["id"]
    assert _dict(client, pid, ENTI, "enti").status_code == 201
    assert _dict(client, pid, TEMATICO, "tematico").status_code == 201
    assert _ingest(client, pid).json()["results"][0]["rows_ok"] == 3
    st = client.get(f"/projects/{pid}/reptech/enrich/status").json()
    assert (st["status"], st["stage"], st["classified"]) == ("done", "done", 2)
    inter = db.query(Interlocution).all()
    assert len(inter) == 1 and inter[0].match_method == "metadata" and inter[0].response_minutes == 60.0
    assert db.query(MentionEnrichment).filter_by(author_role="ente").count() == 1


def test_listening_project_has_no_reptech_job(client, inline_jobs):
    pid = client.post("/projects", json={"name": "L"}).json()["id"]
    _ingest(client, pid)
    assert reptech_jobs._JOBS == {}
    assert client.post(f"/projects/{pid}/reptech/enrich").status_code == 409


def test_without_llm_keys_falls_back_to_lexicon(client, monkeypatch, db_engine, db):
    from app.ai.models import NoProviderConfiguredError
    from app.reptech.classifier import LiteLLMReptechClassifier
    monkeypatch.setattr(reptech_jobs, "_spawn", lambda target: target())
    monkeypatch.setattr(reptech_jobs, "_SESSION_FACTORY", sessionmaker(bind=db_engine))
    monkeypatch.setattr(pipeline, "CLASSIFIER_FACTORY", lambda: LiteLLMReptechClassifier())

    def no_keys(db, org_id):
        raise NoProviderConfiguredError("nessuna chiave")
    monkeypatch.setattr("app.ai.models.resolve_default_model", no_keys)
    pid = client.post("/projects", json={"name": "RT", "kind": "reptech"}).json()["id"]
    _dict(client, pid, ENTI, "enti")
    _ingest(client, pid)
    st = client.get(f"/projects/{pid}/reptech/enrich/status").json()
    assert st["status"] == "done" and "lessicale" in st["warning"]
    assert db.query(MentionEnrichment).filter(MentionEnrichment.target_entity.isnot(None)).count() == 3
    classified = db.query(MentionEnrichment).filter(MentionEnrichment.sentiment_class.isnot(None)).all()
    assert len(classified) == 2 and {e.model_versions["sentiment"] for e in classified} == {"lexicon@v1"}


def test_request_while_running_sets_rerun(monkeypatch):
    monkeypatch.setattr(reptech_jobs, "_spawn", lambda target: None)
    reptech_jobs.start_enrichment_background(42, 1)
    again = reptech_jobs.start_enrichment_background(42, 1)
    assert again["rerun"] is True and again["status"] == "running"


def test_status_idle_and_member_cannot_start(client):
    from app.api.deps import AuthCtx, get_current_user
    from app.main import app
    from app.models import User
    pid = client.post("/projects", json={"name": "RT", "kind": "reptech"}).json()["id"]
    assert client.get(f"/projects/{pid}/reptech/enrich/status").json() == {"status": "idle"}
    m = User(id=3, org_id=1, email="m@t.io", password_hash="x", name="M", role="member", email_verified=True)
    app.dependency_overrides[get_current_user] = lambda: AuthCtx(user=m, org_id=m.org_id, role="member")
    assert client.post(f"/projects/{pid}/reptech/enrich").status_code == 403


def _registra_backlog(monkeypatch, db_engine):
    """run_pipeline finto che annota il valore di `backlog` di ogni giro."""
    seen = []
    monkeypatch.setattr(reptech_jobs, "_spawn", lambda target: target())
    monkeypatch.setattr(reptech_jobs, "_SESSION_FACTORY", sessionmaker(bind=db_engine))
    monkeypatch.setattr(pipeline, "run_pipeline", lambda db, pid, job, backlog=False: seen.append(backlog))
    return seen


def test_ricalcola_classifica_anche_le_valutazioni_arretrate(client, monkeypatch, db_engine):
    """D15: solo «Ricalcola» (POST …/enrich) valuta le coppie arretrate dei contenuti già classificati;
    import e nuovo dizionario avviano la pipeline senza."""
    seen = _registra_backlog(monkeypatch, db_engine)
    pid = client.post("/projects", json={"name": "RT", "kind": "reptech"}).json()["id"]
    assert client.post(f"/projects/{pid}/reptech/enrich").status_code == 202
    assert seen == [True]
    assert _dict(client, pid, ENTI, "enti").status_code == 201
    _ingest(client, pid)
    assert seen == [True, False, False]


def test_ricalcola_durante_un_giro_lo_ripete_con_le_arretrate(monkeypatch, db_engine):
    seen = []
    monkeypatch.setattr(reptech_jobs, "_SESSION_FACTORY", sessionmaker(bind=db_engine))

    def run(db, pid, job, backlog=False):
        seen.append(backlog)
        if len(seen) == 1:            # «Ricalcola» arriva mentre gira il giro dell'import
            reptech_jobs.start_enrichment_background(pid, 1, backlog=True)
            reptech_jobs.start_enrichment_background(pid, 1)
    monkeypatch.setattr(pipeline, "run_pipeline", run)
    monkeypatch.setattr(reptech_jobs, "_spawn", lambda target: target())
    reptech_jobs.start_enrichment_background(43, 1)
    assert seen == [False, True]
