"""Job arricchimento sentiment: target, scrittura, status, 409, batch falliti, cache clear."""
from datetime import datetime, timezone

import pytest
from sqlalchemy import func
from sqlalchemy.orm import sessionmaker

from app.ai.sentiment import FakeSentimentScorer, LiteLLMSentimentScorer
from app.api import sentiment as sentiment_api
from app.models.mention import Mention
from app.models.project import Project

_ENV_KEYS = ["ANTHROPIC_API_KEY", "OPENAI_API_KEY", "OPENROUTER_API_KEY", "GEMINI_API_KEY"]


@pytest.fixture(autouse=True)
def _llm_key(org_key):
    # il pre-flight resolve_default_model richiede una chiave salvata dall'org
    # (l'env del server non vale per le richieste di un'org): ne salviamo una.
    org_key("anthropic")


def _seed(db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="SentP", org_id=db_org_id)
        s.add(p); s.flush()
        base = dict(project_id=p.id, channel="tiktok",
                    published_at=datetime(2026, 7, 1, tzinfo=timezone.utc))
        s.add(Mention(**base, text="senza sentiment 1"))
        s.add(Mention(**base, text="senza sentiment 2"))
        s.add(Mention(**base, text="gia' valorizzata", sentiment=0.9))
        s.add(Mention(**base, text="spam qui", spam=True))
        s.add(Mention(**base, text="doppione", is_duplicate=True))
        s.add(Mention(**base, text=None))
        s.commit()
        return p.id


def _run_inline(monkeypatch, db_engine):
    # seam: thread inline + session factory del test engine
    monkeypatch.setattr(sentiment_api, "_spawn", lambda target: target())
    monkeypatch.setattr(sentiment_api, "_SESSION_FACTORY", sessionmaker(bind=db_engine))


def test_enrich_targets_and_writes(client, db_engine, db_org_id, monkeypatch):
    pid = _seed(db_engine, db_org_id)
    _run_inline(monkeypatch, db_engine)
    st = client.get(f"/projects/{pid}/sentiment/enrich/status").json()
    assert st["status"] == "idle" and st["remaining"] == 2
    resp = client.post(f"/projects/{pid}/sentiment/enrich")
    assert resp.status_code == 202 and resp.json()["total"] == 2
    st = client.get(f"/projects/{pid}/sentiment/enrich/status").json()
    assert st["status"] == "done" and st["done"] == 2 and st["failed"] == 0 and st["remaining"] == 0
    S = sessionmaker(bind=db_engine)
    with S() as s:
        # restano NULL: spam, duplicato e la riga con text NULL (3); la gia' valorizzata resta 0.9
        assert s.query(func.count(Mention.id)).filter(
            Mention.project_id == pid, Mention.sentiment.is_(None)).scalar() == 3
        vals = {m.text: m.sentiment for m in s.query(Mention).filter(Mention.project_id == pid)}
        assert vals["senza sentiment 1"] == 0.5 and vals["senza sentiment 2"] == 0.5
        assert vals["gia' valorizzata"] == 0.9
        assert vals["spam qui"] is None and vals["doppione"] is None


def test_double_start_409(client, db_engine, db_org_id, monkeypatch):
    pid = _seed(db_engine, db_org_id)
    monkeypatch.setattr(sentiment_api, "_SESSION_FACTORY", sessionmaker(bind=db_engine))
    monkeypatch.setattr(sentiment_api, "_spawn", lambda target: None)  # job resta "running"
    assert client.post(f"/projects/{pid}/sentiment/enrich").status_code == 202
    assert client.post(f"/projects/{pid}/sentiment/enrich").status_code == 409


def test_failed_batch_rows_stay_null(client, db_engine, db_org_id, monkeypatch):
    pid = _seed(db_engine, db_org_id)
    _run_inline(monkeypatch, db_engine)
    from app.ai.sentiment import get_sentiment_scorer
    from app.main import app
    from app.metrics import graph_cache
    graph_cache.panels.put(("k-fail",), {"v": 1})
    app.dependency_overrides[get_sentiment_scorer] = lambda: FakeSentimentScorer(fail=True)
    try:
        client.post(f"/projects/{pid}/sentiment/enrich")
        st = client.get(f"/projects/{pid}/sentiment/enrich/status").json()
        assert st["failed"] == 2 and st["done"] == 0 and st["remaining"] == 2
        # anche con scorer sempre-fallito il job TERMINA ("done") e la cache e' svuotata
        assert st["status"] == "done"
        assert graph_cache.panels.get(("k-fail",)) is None
    finally:
        app.dependency_overrides.pop(get_sentiment_scorer, None)


def test_multi_batch_offset_skips_only_failed_rows(client, db_engine, db_org_id, monkeypatch):
    """Pinna l'invariante offset(job["failed"]) su piu' batch: il primo batch fallisce
    e viene saltato per sempre, i successivi vengono scritti senza saltare righe legittime."""
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="SentMB", org_id=db_org_id)
        s.add(p); s.flush()
        base = dict(project_id=p.id, channel="tiktok",
                    published_at=datetime(2026, 7, 1, tzinfo=timezone.utc))
        for i in range(1, 7):
            s.add(Mention(**base, text=f"t{i}"))
        s.commit()
        pid = p.id
    _run_inline(monkeypatch, db_engine)
    monkeypatch.setattr(sentiment_api, "_BATCH", 2)

    class FailFirstScorer:
        def __init__(self):
            self.calls = 0

        def score(self, texts, *, model=None, db=None, org_id=None):
            self.calls += 1
            return None if self.calls == 1 else [0.5] * len(texts)

    from app.ai.sentiment import get_sentiment_scorer
    from app.main import app
    app.dependency_overrides[get_sentiment_scorer] = FailFirstScorer
    try:
        resp = client.post(f"/projects/{pid}/sentiment/enrich")
        assert resp.status_code == 202 and resp.json()["total"] == 6
        st = client.get(f"/projects/{pid}/sentiment/enrich/status").json()
        assert st["status"] == "done"
        assert st["failed"] == 2 and st["done"] == 4 and st["remaining"] == 2
        with S() as s:
            vals = {m.text: m.sentiment for m in s.query(Mention).filter(Mention.project_id == pid)}
        # 1o batch (t1,t2) fallito -> resta NULL; t3..t6 scritti: nessuna riga legittima saltata
        assert vals["t1"] is None and vals["t2"] is None
        assert all(vals[f"t{i}"] == 0.5 for i in range(3, 7))
    finally:
        app.dependency_overrides.pop(get_sentiment_scorer, None)


def test_spawn_failure_marks_job_error(client, db_engine, db_org_id, monkeypatch):
    pid = _seed(db_engine, db_org_id)
    monkeypatch.setattr(sentiment_api, "_SESSION_FACTORY", sessionmaker(bind=db_engine))

    def _boom(target):
        raise RuntimeError("no thread")

    monkeypatch.setattr(sentiment_api, "_spawn", _boom)
    assert client.post(f"/projects/{pid}/sentiment/enrich").status_code == 500
    st = client.get(f"/projects/{pid}/sentiment/enrich/status").json()
    assert st["status"] == "error"
    # il registro non resta "running": un nuovo start non va in 409
    monkeypatch.setattr(sentiment_api, "_spawn", lambda target: None)
    assert client.post(f"/projects/{pid}/sentiment/enrich").status_code == 202


def test_no_llm_provider_preflight_409(client, db_engine, db_org_id, monkeypatch):
    """Org senza chiavi LLM: il POST fallisce SUBITO con 409 (pre-flight),
    senza registrare il job ne' avviare il loop di batch."""
    pid = _seed(db_engine, db_org_id)
    # l'org di test non ha ProviderKey in DB (tolta quella del fixture) e un'env
    # impostata NON conta → NoProviderConfiguredError
    from app.models import ProviderKey
    S = sessionmaker(bind=db_engine)
    with S() as s:
        s.query(ProviderKey).filter(ProviderKey.org_id == db_org_id).delete()
        s.commit()
    monkeypatch.setenv("ANTHROPIC_API_KEY", "env-key-ignored")
    r = client.post(f"/projects/{pid}/sentiment/enrich")
    assert r.status_code == 409
    assert "Nessuna chiave LLM" in r.json()["detail"]
    assert r.json()["code"] == "no_provider"
    assert pid not in sentiment_api._JOBS
    st = client.get(f"/projects/{pid}/sentiment/enrich/status").json()
    assert st["status"] == "idle"


def test_cache_cleared_after_job(client, db_engine, db_org_id, monkeypatch):
    pid = _seed(db_engine, db_org_id)
    _run_inline(monkeypatch, db_engine)
    from app.metrics import graph_cache
    graph_cache.panels.put(("k",), {"v": 1})
    client.post(f"/projects/{pid}/sentiment/enrich")
    assert graph_cache.panels.get(("k",)) is None


def test_litellm_parse_defensive():
    p = LiteLLMSentimentScorer._parse
    assert p('[0.5, -0.3]', 2) == [0.5, -0.3]
    assert p('testo prima [0.1, 0.2] dopo', 2) == [0.1, 0.2]
    assert p('[2.0, -5]', 2) == [1.0, -1.0]          # clamp
    assert p('[0.5]', 2) is None                       # lunghezza sbagliata
    assert p('[0.5, "x"]', 2) is None                  # non numerico
    assert p('niente array', 2) is None
