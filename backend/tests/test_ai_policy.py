"""AI opzionale (F1, Task 1): interruttore per org, guardia unica dentro complete(),
chiavi solo dell'org, un solo handler 409 con `code`."""
import sys
import types
from datetime import datetime, timezone

import pytest

from app.ai.errors import AiDisabledError, AiUnavailableError, NoProviderConfiguredError
from app.ai.models import resolve_default_model
from app.ai.policy import ai_enabled, ensure_ai_allowed
from app.config import settings
from app.models import Mention, OrgAiSettings, Project, ProviderKey
from app.security.crypto import encrypt
from app.security.keys import configured_providers, resolve_api_key

_ENV_KEYS = ["ANTHROPIC_API_KEY", "OPENAI_API_KEY", "OPENROUTER_API_KEY", "GEMINI_API_KEY"]
_MSGS = [{"role": "user", "content": "hi"}]


def _hermetic(monkeypatch):
    for k in _ENV_KEYS:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(settings, "llm_model", "anthropic/claude-sonnet-4-6")


def _fake_litellm(monkeypatch, captured=None, explode=False):
    mod = types.ModuleType("litellm")

    def completion(**kwargs):
        if explode:
            raise AssertionError("litellm non doveva essere chiamato")
        if captured is not None:
            captured.update(kwargs)
        return types.SimpleNamespace(
            choices=[types.SimpleNamespace(message=types.SimpleNamespace(content="ok"))])

    mod.completion = completion
    monkeypatch.setitem(sys.modules, "litellm", mod)


def _set_ai(db, org_id, enabled):
    row = db.get(OrgAiSettings, org_id)
    if row is None:
        db.add(OrgAiSettings(org_id=org_id, ai_enabled=enabled))
    else:
        row.ai_enabled = enabled
    db.commit()


def _add_key(db, org_id, provider="anthropic", value="org-key"):
    db.add(ProviderKey(org_id=org_id, provider=provider, encrypted_key=encrypt(value)))
    db.commit()


def test_error_codes():
    assert NoProviderConfiguredError().code == "no_provider"
    assert AiDisabledError().code == "ai_disabled"
    assert issubclass(NoProviderConfiguredError, AiUnavailableError)
    from app.ai.errors import AiCapReachedError
    e = AiCapReachedError(spent_eur=12.5, cap_eur=10.0)
    assert e.code == "cap_reached" and e.spent_eur == 12.5 and e.cap_eur == 10.0
    # ri-esportato da app.ai.models: gli import esistenti restano validi
    from app.ai import models as m
    assert m.NoProviderConfiguredError is NoProviderConfiguredError


def test_no_row_means_disabled(db, db_org_id):
    assert ai_enabled(db, db_org_id) is False
    with pytest.raises(AiDisabledError):
        ensure_ai_allowed(db, db_org_id)
    with pytest.raises(AiDisabledError):
        ensure_ai_allowed(db, None)
    _set_ai(db, db_org_id, True)
    assert ai_enabled(db, db_org_id) is True
    ensure_ai_allowed(db, db_org_id)  # nessuna eccezione


def test_complete_raises_ai_disabled_before_litellm(db, db_org_id, monkeypatch):
    _hermetic(monkeypatch)
    _fake_litellm(monkeypatch, explode=True)
    _add_key(db, db_org_id)
    from app.ingest.ai.llm import complete
    with pytest.raises(AiDisabledError):
        complete(_MSGS, model="anthropic/claude-sonnet-4-6", db=db, org_id=db_org_id)
    _set_ai(db, db_org_id, False)  # riga presente ma spenta
    with pytest.raises(AiDisabledError):
        complete(_MSGS, db=db, org_id=db_org_id)


def test_complete_without_org_is_disabled_unless_offline(monkeypatch):
    _hermetic(monkeypatch)
    from app.ingest.ai.llm import complete
    _fake_litellm(monkeypatch, explode=True)
    with pytest.raises(AiDisabledError):
        complete(_MSGS)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "env-offline")
    captured: dict = {}
    _fake_litellm(monkeypatch, captured)
    assert complete(_MSGS, offline=True) == "ok"
    assert captured["model"] == "anthropic/claude-sonnet-4-6"
    assert captured["api_key"] == "env-offline"


def test_env_key_ignored_for_org(db, db_org_id, monkeypatch):
    _hermetic(monkeypatch)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "env-key")
    _set_ai(db, db_org_id, True)
    assert resolve_api_key("anthropic", db, db_org_id) is None
    assert configured_providers(db, db_org_id) == set()
    with pytest.raises(NoProviderConfiguredError):
        resolve_default_model(db, db_org_id)


def test_complete_uses_only_org_key(db, db_org_id, monkeypatch):
    _hermetic(monkeypatch)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "env-key")
    _set_ai(db, db_org_id, True)
    _add_key(db, db_org_id, value="org-key")
    captured: dict = {}
    _fake_litellm(monkeypatch, captured)
    from app.ingest.ai.llm import complete
    assert complete(_MSGS, db=db, org_id=db_org_id) == "ok"
    assert captured["api_key"] == "org-key"


def test_bypass_switch_allows_key_test(db, db_org_id, monkeypatch):
    _hermetic(monkeypatch)
    _add_key(db, db_org_id)
    captured: dict = {}
    _fake_litellm(monkeypatch, captured)
    from app.ingest.ai.llm import complete
    assert ai_enabled(db, db_org_id) is False
    out = complete([{"role": "user", "content": "ping"}], model="anthropic/claude-haiku-4-5-20251001",
                   db=db, org_id=db_org_id, bypass_switch=True)
    assert out == "ok"
    assert captured["api_key"] == "org-key"
    # bypass senza contesto org resta vietato
    with pytest.raises(AiDisabledError):
        complete(_MSGS, bypass_switch=True)


def test_resolve_default_model_checks_switch(db, db_org_id, monkeypatch):
    _hermetic(monkeypatch)
    _add_key(db, db_org_id)
    with pytest.raises(AiDisabledError):
        resolve_default_model(db, db_org_id)
    _set_ai(db, db_org_id, True)
    assert resolve_default_model(db, db_org_id) == "anthropic/claude-sonnet-4-6"


def _seed_week(db, org_id):
    p = Project(name="P409", org_id=org_id); db.add(p); db.flush()
    for i in range(3):
        db.add(Mention(project_id=p.id, text=f"colazione {i}", channel="twitter",
                       published_at=datetime(2026, 1, 7, 12, i, tzinfo=timezone.utc)))
    db.commit()
    return p.id


def test_409_codes(client, db, db_org_id, monkeypatch):
    # peak-summary usa il generatore REALE (non sovrascritto dal fixture client)
    _hermetic(monkeypatch)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "env-key")  # ignorata: chiavi solo dell'org
    _fake_litellm(monkeypatch, explode=True)
    pid = _seed_week(db, db_org_id)
    params = {"week_start": "2026-01-05"}

    _set_ai(db, db_org_id, False)
    r = client.get(f"/projects/{pid}/analytics/peak-summary", params=params)
    assert r.status_code == 409
    body = r.json()
    assert body["code"] == "ai_disabled"
    assert "L'AI è spenta per la tua organizzazione" in body["detail"]
    assert "request_id" in body

    _set_ai(db, db_org_id, True)
    r = client.get(f"/projects/{pid}/analytics/peak-summary", params=params)
    assert r.status_code == 409
    body = r.json()
    assert body["code"] == "no_provider"
    assert body["detail"] == ("Nessuna chiave LLM configurata per l'organizzazione: "
                              "aggiungine una in Collegamenti → Chiavi dei modelli AI.")


def test_client_fixture_turns_ai_on(client, db, db_org_id):
    assert ai_enabled(db, db_org_id) is True


def test_raw_client_keeps_ai_off(raw_client, db, db_org_id):
    assert ai_enabled(db, db_org_id) is False


# --- Task 3: 409 presto sugli endpoint AI e job che si fermano puliti ---------------------------

import io as _io

from sqlalchemy.orm import sessionmaker as _sessionmaker


class _CountingAi:
    """Fake unico per tutti i generatori/scorer: conta le chiamate, non deve mai essere chiamato
    con l'AI spenta (il 409 deve arrivare prima)."""

    backend = "llm"
    batch_size = 20
    version = "llm:counting@v2"
    model = "anthropic/claude-sonnet-4-6"

    def __init__(self):
        self.calls = 0

    def _hit(self, *a, **k):
        self.calls += 1
        raise AssertionError("generatore AI chiamato con l'AI spenta")

    generate = answer = extract_filter = suggest = score = estimate = classify = _hit


def _xlsx(rows) -> bytes:
    from openpyxl import Workbook
    wb = Workbook()
    for r in rows:
        wb.active.append(list(r))
    buf = _io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


_AI_ENDPOINTS = [
    ("insight", "post", "/projects/{pid}/insight", {}),
    ("ask", "post", "/projects/{pid}/ask", {"json": {"question": "cosa dicono?"}}),
    ("themes", "post", "/projects/{pid}/themes/generate", {}),
    ("peak", "get", "/projects/{pid}/analytics/peak-summary", {"params": {"week_start": "2026-01-05"}}),
    ("sentiment", "post", "/projects/{pid}/sentiment/enrich", {}),
    ("age", "post", "/projects/{pid}/age/refine", {}),
    ("brands", "post", "/projects/{pid}/brands/suggest", {"json": {}}),
    ("rt_run", "post", "/projects/{rid}/reptech/models/run",
     {"json": {"backend": "llm", "llm_model": "anthropic/claude-sonnet-4-6"}}),
    ("rt_run_default", "post", "/projects/{rid}/reptech/models/run", {"json": {"backend": "llm"}}),
    ("rt_play", "post", "/projects/{rid}/reptech/playground/analyze", {"json": {"text": "@bancaxyz truffa"}}),
    ("rt_batch", "post", "/projects/{rid}/reptech/playground/batch",
     {"files": {"file": ("t.xlsx", _xlsx([("Testo",), ("@bancaxyz truffa",)]),
                         "application/octet-stream")}, "data": {"analysis": "sentiment"}}),
    ("rt_eval", "post", "/projects/{rid}/reptech/monitor/evaluate",
     {"files": {"file": ("t.xlsx", _xlsx([("Testo", "sentiment"), ("@bancaxyz truffa", "negativo")]),
                         "application/octet-stream")}}),
]


@pytest.mark.parametrize("name,method,path,kw", _AI_ENDPOINTS, ids=[e[0] for e in _AI_ENDPOINTS])
def test_ai_endpoints_409_when_off(name, method, path, kw, client, db, db_org_id, ai_off, monkeypatch):
    from app.ai.age_estimator import get_age_estimator
    from app.api.ask import get_ask_generator
    from app.ai.brand_suggest import get_brand_suggester
    from app.ai.peak_summary import get_peak_summary_generator
    from app.ai.sentiment import get_sentiment_scorer
    from app.api.themes import get_theme_generator
    from app.api import age_llm as age_llm_api
    from app.api import reptech_jobs
    from app.api import sentiment as sentiment_api
    from app.api.output import get_insight_generator
    from app.main import app
    from app.reptech import classifier as rt_classifier
    from app.reptech import pipeline
    from tests.reptech_helpers import ENTI, make_project, upload

    _hermetic(monkeypatch)
    _fake_litellm(monkeypatch, explode=True)
    fake = _CountingAi()
    for dep in (get_insight_generator, get_ask_generator, get_theme_generator, get_peak_summary_generator,
                get_sentiment_scorer, get_age_estimator, get_brand_suggester):
        app.dependency_overrides[dep] = lambda: fake
    monkeypatch.setattr(pipeline, "CLASSIFIER_FACTORY", lambda: fake)
    monkeypatch.setattr(rt_classifier.LiteLLMReptechClassifier, "classify", fake._hit)
    spawned = []
    for mod in (sentiment_api, age_llm_api, reptech_jobs):
        monkeypatch.setattr(mod, "_spawn", lambda target: spawned.append(target))
    _add_key(db, db_org_id)                   # una chiave c'è: il motivo del 409 è l'interruttore

    pid = _seed_week(db, db_org_id)
    rid, _ = make_project(db, db_org_id)
    upload(db, rid, ENTI)
    r = getattr(client, method)(path.format(pid=pid, rid=rid), **kw)
    assert r.status_code == 409, (r.status_code, r.text)
    assert r.json()["code"] == "ai_disabled"
    assert fake.calls == 0
    assert spawned == []                      # nessun job registrato/avviato


def test_ai_off_does_not_block_non_llm_reptech_analysis(client, db, db_org_id, ai_off, monkeypatch):
    """Analisi «topic» del playground e modello lessicale: niente LLM → funzionano con l'AI spenta."""
    from app.api import reptech_jobs
    from tests.reptech_helpers import ENTI, TEMATICO, make_project, upload
    monkeypatch.setattr(reptech_jobs, "_spawn", lambda target: None)
    rid, _ = make_project(db, db_org_id)
    upload(db, rid, ENTI)
    upload(db, rid, TEMATICO, kind="tematico")
    r = client.post(f"/projects/{rid}/reptech/playground/analyze",
                    json={"text": "@bancaxyz truffa", "analysis": "topic"})
    assert r.status_code == 200, r.text
    r = client.post(f"/projects/{rid}/reptech/models/run", json={"backend": "lexicon"})
    assert r.status_code == 202, r.text


def _seed_sentiment(db_engine, org_id, n=5):
    S = _sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="Stop", org_id=org_id); s.add(p); s.flush()
        for i in range(n):
            s.add(Mention(project_id=p.id, channel="tiktok", text=f"testo {i}",
                          published_at=datetime(2026, 7, 1, tzinfo=timezone.utc)))
        s.commit()
        return p.id


class _StopsAtSecond:
    """Scorer/estimator/classifier che al 2° batch trova l'AI spenta."""

    backend = "fake"
    batch_size = 1
    version = "fake@stop"

    def __init__(self, ok):
        self.calls, self.ok = 0, ok

    def _call(self, items, *a, **k):
        self.calls += 1
        if self.calls >= 2:
            raise AiDisabledError()
        return self.ok(items)


def test_job_stops_when_ai_turned_off(client, db_engine, db_org_id, org_key, monkeypatch):
    from app.ai.sentiment import get_sentiment_scorer
    from app.api import sentiment as sentiment_api
    from app.main import app
    org_key("anthropic")
    pid = _seed_sentiment(db_engine, db_org_id, n=5)
    scorer = _StopsAtSecond(lambda texts: [0.5] * len(texts))
    scorer.score = scorer._call
    app.dependency_overrides[get_sentiment_scorer] = lambda: scorer
    monkeypatch.setattr(sentiment_api, "_BATCH", 2)
    monkeypatch.setattr(sentiment_api, "_spawn", lambda target: target())
    monkeypatch.setattr(sentiment_api, "_SESSION_FACTORY", _sessionmaker(bind=db_engine))

    assert client.post(f"/projects/{pid}/sentiment/enrich").status_code == 202
    st = client.get(f"/projects/{pid}/sentiment/enrich/status").json()
    assert st["status"] == "stopped" and st["stop_reason"] == "ai_disabled"
    assert st["done"] == 2 and st["failed"] == 0 and st["remaining"] == 3
    assert scorer.calls == 2                  # niente batch successivi dopo lo stop
    with _sessionmaker(bind=db_engine)() as s:
        saved = s.query(Mention).filter(Mention.project_id == pid, Mention.sentiment.isnot(None)).count()
    assert saved == 2                          # le righe del 1° batch restano salvate


def test_age_job_stops_when_ai_turned_off(client, db_engine, db_org_id, org_key, monkeypatch):
    from app.ai.age_estimator import get_age_estimator
    from app.api import age_llm as age_llm_api
    from app.main import app
    org_key("anthropic")
    S = _sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="AgeStop", org_id=db_org_id); s.add(p); s.flush(); pid = p.id
        for h in ("@a", "@b", "@c"):
            s.add(Mention(project_id=pid, author_handle=h, channel="TikTok", text="ciao"))
        s.commit()
    est = _StopsAtSecond(lambda profiles: [{"band": "25-34", "confidence": 0.7} for _ in profiles])
    est.estimate = est._call
    app.dependency_overrides[get_age_estimator] = lambda: est
    monkeypatch.setattr(age_llm_api, "_BATCH", 1)
    monkeypatch.setattr(age_llm_api, "_spawn", lambda target: target())
    monkeypatch.setattr(age_llm_api, "_SESSION_FACTORY", S)

    assert client.post(f"/projects/{pid}/age/refine").status_code == 202
    st = client.get(f"/projects/{pid}/age/refine/status").json()
    assert st["status"] == "stopped" and st["stop_reason"] == "ai_disabled"
    assert st["done"] == 1 and st["failed"] == 0 and est.calls == 2


def test_reptech_model_job_stops_when_ai_turned_off(db, db_engine, db_org_id, monkeypatch):
    from app.api import reptech_jobs
    from app.reptech.classifier import FakeReptechClassifier, classify_into_predictions, run_classification
    from app.reptech.pipeline import run_entities
    from tests.reptech_helpers import ENTI, make_project, upload

    rid, ds = make_project(db, db_org_id)
    upload(db, rid, ENTI)
    for i in range(3):
        db.add(Mention(project_id=rid, dataset_id=ds, channel="twitter", author_handle=f"@u{i}",
                       text=f"@bancaxyz problema {i}",
                       published_at=datetime(2026, 2, 1, 12, i, tzinfo=timezone.utc)))
    db.commit()
    run_entities(db, rid, {})

    for fn in (classify_into_predictions, run_classification):
        base = FakeReptechClassifier(batch_size=1, version=f"fake@{fn.__name__}")
        clf = _StopsAtSecond(lambda items: FakeReptechClassifier.classify(base, items, []))
        clf.version, clf.batch_size = base.version, 1
        clf.classify = lambda items, topics, **k: clf._call(items)
        job: dict = {}
        stats = fn(db, rid, clf, org_id=db_org_id, job=job)
        assert stats["stopped"] == "ai_disabled" and job["stop_reason"] == "ai_disabled"
        assert stats["done"] == 1 and stats["failed"] == 0 and clf.calls == 2

    # il job del registro chiude con status «stopped», non «done»/«error»
    monkeypatch.setattr(reptech_jobs, "_SESSION_FACTORY", _sessionmaker(bind=db_engine))
    monkeypatch.setattr(reptech_jobs, "_spawn", lambda target: target())

    def work(session, job):
        job["stop_reason"] = "ai_disabled"
    job = reptech_jobs.start_model_job(rid, db_org_id, "model_run", work)
    assert job["status"] == "stopped" and job["stop_reason"] == "ai_disabled"
    from app.api.reptech import _job_out
    assert _job_out(job)["stop_reason"] == "ai_disabled"
