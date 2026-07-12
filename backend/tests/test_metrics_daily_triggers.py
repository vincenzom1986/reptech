"""Trigger eager di rebuild_metrics_daily: confirm ingest + fine job sentiment.

Task 5 (ultimo della ondata metrics_daily): i due punti di mutazione noti
(nuove mention al confirm, sentiment aggiornato in-place a fine job) devono
ricostruire proattivamente lo store, non solo affidarsi al self-heal pigro
in lettura."""
import io
from datetime import datetime, timezone

import pytest
from sqlalchemy.orm import sessionmaker

import app.metrics.daily_store as daily_store
from app.api import sentiment as sentiment_api
from app.models.mention import Mention
from app.models.project import Project


@pytest.fixture(autouse=True)
def _llm_env(monkeypatch):
    # pre-flight resolve_default_model del job sentiment richiede un provider
    # configurato: nell'ambiente test/CI non ci sono chiavi env -> simuliamo una.
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")


def _preview(client, project_id, name, content):
    return client.post(
        f"/projects/{project_id}/ingest/preview",
        files={"files": (name, io.BytesIO(content), "text/csv")},
    ).json()


def test_ingest_confirm_rebuilds(client, monkeypatch):
    calls = []
    monkeypatch.setattr(
        daily_store, "rebuild_metrics_daily",
        lambda db, project_id: calls.append(project_id),
    )

    project = client.post("/projects", json={"name": "Trigger Ingest"}).json()
    csv = b"Author,Message,Sentiment,Likes,Date\n@joe,love it,positive,5,2026-05-01\n"
    preview = _preview(client, project["id"], "export.csv", csv)
    fp = preview["files"][0]
    mapping = {c["column"]: c["canonical_field"] for c in fp["proposed_mapping"] if c["canonical_field"]}

    resp = client.post(
        f"/projects/{project['id']}/ingest/confirm",
        json={"upload_id": preview["upload_id"],
              "files": [{"dataset_id": fp["dataset_id"], "mapping": mapping, "source_tool": "Brandwatch"}]},
    )
    assert resp.status_code == 200
    assert calls.count(project["id"]) >= 1


def _seed_sentiment(db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="Trigger Sentiment", org_id=db_org_id)
        s.add(p); s.flush()
        base = dict(project_id=p.id, channel="tiktok",
                    published_at=datetime(2026, 7, 1, tzinfo=timezone.utc))
        s.add(Mention(**base, text="senza sentiment 1"))
        s.add(Mention(**base, text="senza sentiment 2"))
        s.commit()
        return p.id


def test_sentiment_job_rebuilds(client, db_engine, db_org_id, monkeypatch):
    calls = []
    monkeypatch.setattr(
        daily_store, "rebuild_metrics_daily",
        lambda db, project_id, **kwargs: calls.append(project_id),
    )
    # seam: thread inline + session factory del test engine (come test_sentiment_enrich.py)
    monkeypatch.setattr(sentiment_api, "_spawn", lambda target: target())
    monkeypatch.setattr(sentiment_api, "_SESSION_FACTORY", sessionmaker(bind=db_engine))

    pid = _seed_sentiment(db_engine, db_org_id)
    resp = client.post(f"/projects/{pid}/sentiment/enrich")
    assert resp.status_code == 202 and resp.json()["total"] == 2

    st = client.get(f"/projects/{pid}/sentiment/enrich/status").json()
    assert st["status"] == "done"
    assert calls.count(pid) >= 1
