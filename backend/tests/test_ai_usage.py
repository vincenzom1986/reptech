"""AI opzionale F2 (Task 8): registro dei consumi `ai_usage` e prezzi per org `ai_model_price`.

Nessuna chiamata reale: litellm è un modulo finto in sys.modules."""
import io
import math
import sys
import threading
import types
from datetime import datetime, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.models import Mention, Project

MODEL = "anthropic/claude-sonnet-4-6"
_MSGS = [{"role": "system", "content": "sei un assistente"}, {"role": "user", "content": "ciao a tutti!"}]
_ENV_KEYS = ["ANTHROPIC_API_KEY", "OPENAI_API_KEY", "OPENROUTER_API_KEY", "GEMINI_API_KEY"]


def _fake_litellm(monkeypatch, *, usage=(120, 30), content="ok", exc=None, calls=None):
    """`usage=None` → risposta SENZA attributo usage (alcuni provider/OpenRouter)."""
    mod = types.ModuleType("litellm")

    def completion(**kwargs):
        if calls is not None:
            calls.append(kwargs)
        if exc is not None:
            raise exc
        resp = types.SimpleNamespace(
            choices=[types.SimpleNamespace(message=types.SimpleNamespace(content=content))])
        if usage is not None:
            resp.usage = types.SimpleNamespace(prompt_tokens=usage[0], completion_tokens=usage[1])
        return resp

    mod.completion = completion
    monkeypatch.setitem(sys.modules, "litellm", mod)


@pytest.fixture
def hermetic(monkeypatch):
    for k in _ENV_KEYS:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(settings, "llm_model", MODEL)


def _rows(db_engine):
    from app.models import AiUsage
    with sessionmaker(bind=db_engine)() as s:
        return s.query(AiUsage).order_by(AiUsage.id).all()


def _complete(db, org_id, **kw):
    from app.ingest.ai.llm import complete
    return complete(_MSGS, model=kw.pop("model", MODEL), db=db, org_id=org_id, **kw)


# --- complete() scrive il registro ----------------------------------------------------------------

def test_usage_row_from_response_usage(db, db_engine, db_org_id, ai_on, org_key, hermetic, monkeypatch):
    org_key("anthropic")
    _fake_litellm(monkeypatch, usage=(120, 30))
    assert _complete(db, db_org_id) == "ok"
    rows = _rows(db_engine)
    assert len(rows) == 1
    r = rows[0]
    assert (r.org_id, r.model, r.tokens_in, r.tokens_out) == (db_org_id, MODEL, 120, 30)
    assert r.tokens_estimated is False and r.status == "ok"
    assert r.feature == "unknown" and r.project_id is None and r.user_id is None
    assert r.cost_eur is None                       # nessun prezzo per il modello
    assert r.created_at is not None


def test_usage_estimated_when_missing(db, db_engine, db_org_id, ai_on, org_key, hermetic, monkeypatch):
    """Review Focus 5: risposta senza `usage` → token stimati chars/4, nessuna eccezione."""
    org_key("anthropic")
    _fake_litellm(monkeypatch, usage=None, content="risposta di prova")
    assert _complete(db, db_org_id) == "risposta di prova"
    r = _rows(db_engine)[0]
    chars_in = sum(len(m["content"]) for m in _MSGS)
    assert r.tokens_in == math.ceil(chars_in / 4)
    assert r.tokens_out == math.ceil(len("risposta di prova") / 4)
    assert r.tokens_estimated is True and r.status == "ok"


def test_usage_estimated_when_usage_fields_none(db, db_engine, db_org_id, ai_on, org_key, hermetic, monkeypatch):
    org_key("anthropic")
    _fake_litellm(monkeypatch, usage=(None, None), content="abcd")
    _complete(db, db_org_id)
    r = _rows(db_engine)[0]
    assert r.tokens_estimated is True and r.tokens_out == 1


def test_cost_from_org_price(db, db_engine, db_org_id, ai_on, org_key, hermetic, monkeypatch):
    from app.ai.usage import cost_eur, price_for
    from app.models import AiModelPrice
    org_key("anthropic")
    db.add(AiModelPrice(org_id=db_org_id, model=MODEL, input_eur_per_mtok=Decimal("3"),
                        output_eur_per_mtok=Decimal("15")))
    db.commit()
    assert price_for(db, db_org_id, MODEL) == (3.0, 15.0)
    assert cost_eur(120, 30, (3.0, 15.0)) == pytest.approx(120 * 3 / 1e6 + 30 * 15 / 1e6)
    _fake_litellm(monkeypatch, usage=(120, 30))
    _complete(db, db_org_id)
    r = _rows(db_engine)[0]
    assert isinstance(r.cost_eur, Decimal)
    assert r.cost_eur == Decimal("0.000810")        # 6 decimali, niente deriva float
    assert float(r.cost_eur) == pytest.approx(120 * 3 / 1e6 + 30 * 15 / 1e6)


def test_cost_null_without_price(db, db_engine, db_org_id, ai_on, org_key, hermetic, monkeypatch):
    from app.ai.usage import cost_eur, price_for
    from app.models import AiModelPrice, Organization
    org_key("anthropic")
    other = Organization(name="Altra"); db.add(other); db.flush()
    # il prezzo di un'ALTRA org non vale per questa (ogni org paga le sue chiavi)
    db.add(AiModelPrice(org_id=other.id, model=MODEL, input_eur_per_mtok=1, output_eur_per_mtok=1))
    db.commit()
    assert price_for(db, db_org_id, MODEL) is None
    assert cost_eur(120, 30, None) is None
    _fake_litellm(monkeypatch)
    _complete(db, db_org_id)
    assert _rows(db_engine)[0].cost_eur is None     # mai 0 €: costo non stimabile


def test_error_call_recorded_then_raised(db, db_engine, db_org_id, ai_on, org_key, hermetic, monkeypatch):
    org_key("anthropic")
    _fake_litellm(monkeypatch, exc=RuntimeError("provider giù"))
    with pytest.raises(RuntimeError, match="provider giù"):
        _complete(db, db_org_id)
    r = _rows(db_engine)[0]
    assert r.status == "error" and r.tokens_out == 0 and r.tokens_estimated is True
    assert r.tokens_in == math.ceil(sum(len(m["content"]) for m in _MSGS) / 4)


def test_policy_refusal_is_not_recorded(db, db_engine, db_org_id, ai_off, org_key, hermetic, monkeypatch):
    """AI spenta: nessuna chiamata al provider → nessuna riga (non è consumo)."""
    from app.ai.errors import AiDisabledError
    org_key("anthropic")
    _fake_litellm(monkeypatch)
    with pytest.raises(AiDisabledError):
        _complete(db, db_org_id)
    assert _rows(db_engine) == []


def test_offline_is_not_recorded(db_engine, monkeypatch):
    from app.ingest.ai.llm import complete
    _fake_litellm(monkeypatch)
    assert complete(_MSGS, model=MODEL, offline=True) == "ok"
    assert _rows(db_engine) == []


def test_feature_from_context_and_bypass(db, db_engine, db_org_id, ai_on, org_key, hermetic, monkeypatch):
    from app.ai.usage import ai_context, current_context
    org_key("anthropic")
    _fake_litellm(monkeypatch)
    assert current_context() is None
    with ai_context("themes", project_id=None, user_id=7):
        assert current_context() == {"feature": "themes", "project_id": None, "user_id": 7}
        _complete(db, db_org_id)
    assert current_context() is None                # ripristinato all'uscita
    _complete(db, db_org_id, bypass_switch=True)
    feats = [(r.feature, r.user_id) for r in _rows(db_engine)]
    assert feats == [("themes", 7), ("key_test", None)]


def test_context_does_not_cross_threads():
    """Per questo i job a thread impostano `ai_context` DENTRO il worker."""
    from app.ai.usage import ai_context, current_context
    seen = []
    with ai_context("sentiment", project_id=1):
        t = threading.Thread(target=lambda: seen.append(current_context()))
        t.start(); t.join()
    assert seen == [None]


def test_usage_does_not_commit_caller_transaction(db_engine, db_org_id, ai_on, org_key, hermetic, monkeypatch):
    """La riga del registro ha una sessione propria: il rollback del chiamante non la tocca e
    il registro non committa il lavoro pendente del chiamante (separazione visibile su Postgres;
    SQLite+StaticPool condivide UNA connessione per tutte le sessioni, quindi lì si verifica solo
    che la riga sopravviva al rollback del chiamante)."""
    org_key("anthropic")
    _fake_litellm(monkeypatch)
    caller = sessionmaker(bind=db_engine)()
    caller.add(Project(name="Pendente", org_id=db_org_id))
    caller.flush()                                  # lavoro nella transazione del chiamante
    _complete(caller, db_org_id)
    caller.rollback()
    caller.close()
    assert len(_rows(db_engine)) == 1               # il registro è committato a parte
    if db_engine.dialect.name != "sqlite":
        with sessionmaker(bind=db_engine)() as s:
            assert s.query(Project).filter(Project.name == "Pendente").count() == 0


def test_ledger_failure_does_not_break_call(db, db_engine, db_org_id, ai_on, org_key, hermetic, monkeypatch, caplog):
    """Se l'inserimento nel registro fallisce, la chiamata AI restituisce comunque la risposta."""
    from app.models import AiUsage
    org_key("anthropic")
    _fake_litellm(monkeypatch)
    AiUsage.__table__.drop(db_engine)
    try:
        with caplog.at_level("WARNING"):
            assert _complete(db, db_org_id) == "ok"
        assert any("ai_usage" in rec.getMessage() for rec in caplog.records)
        # la sessione del chiamante resta utilizzabile
        assert db.query(Project).count() >= 0
    finally:
        AiUsage.__table__.create(db_engine)


def test_ledger_failure_on_error_path_reraises_provider_error(db, db_engine, db_org_id, ai_on, org_key,
                                                              hermetic, monkeypatch):
    from app.models import AiUsage
    org_key("anthropic")
    _fake_litellm(monkeypatch, exc=ValueError("rate limit"))
    AiUsage.__table__.drop(db_engine)
    try:
        with pytest.raises(ValueError, match="rate limit"):
            _complete(db, db_org_id)
    finally:
        AiUsage.__table__.create(db_engine)


# --- mese di Roma ---------------------------------------------------------------------------------

def test_month_start_rome():
    from app.ai.usage import month_start_rome
    rome = ZoneInfo("Europe/Rome")
    # 2026-11-01 00:30 a Roma = 2026-10-31 23:30 UTC: è già novembre → inizio = 1/11 00:00 CET
    now = datetime(2026, 11, 1, 0, 30, tzinfo=rome)
    assert now.astimezone(timezone.utc).replace(tzinfo=None) == datetime(2026, 10, 31, 23, 30)
    assert month_start_rome(now) == datetime(2026, 10, 31, 23, 0)
    # naive = UTC
    assert month_start_rome(datetime(2026, 10, 31, 23, 30)) == datetime(2026, 10, 31, 23, 0)
    # ottobre (ora legale, UTC+2): 1/10 00:00 CEST = 30/9 22:00 UTC
    assert month_start_rome(datetime(2026, 10, 15, 12, 0, tzinfo=timezone.utc)) == datetime(2026, 9, 30, 22, 0)
    # 31/10 22:30 UTC = 31/10 23:30 a Roma → ancora ottobre
    assert month_start_rome(datetime(2026, 10, 31, 22, 30)) == datetime(2026, 9, 30, 22, 0)
    assert month_start_rome(now).tzinfo is None


# --- cancellazione progetto -----------------------------------------------------------------------

def test_delete_project_keeps_usage_with_null_project(client, db, db_engine, db_org_id):
    from app.models import AiUsage
    pid = client.post("/projects", json={"name": "DaCancellare"}).json()["id"]
    db.add(AiUsage(org_id=db_org_id, project_id=pid, user_id=1, feature="insight", model=MODEL,
                   tokens_in=10, tokens_out=5, tokens_estimated=False, status="ok"))
    db.commit()
    assert client.delete(f"/projects/{pid}").status_code == 204
    rows = _rows(db_engine)
    assert len(rows) == 1 and rows[0].project_id is None and rows[0].feature == "insight"


# --- ogni endpoint AI imposta `feature` -----------------------------------------------------------

def _xlsx(rows) -> bytes:
    from openpyxl import Workbook
    wb = Workbook()
    for r in rows:
        wb.active.append(list(r))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


_PLAY = {"text": "@bancaxyz mi hanno truffato", "analysis": "all"}

_FEATURE_ENDPOINTS = [
    ("mapping", "mapping", None, None, {}),
    ("insight", "insight", "post", "/projects/{pid}/insight", {}),
    ("ask", "ask", "post", "/projects/{pid}/ask", {"json": {"question": "cosa dicono?"}}),
    ("themes", "themes", "post", "/projects/{pid}/themes/generate", {}),
    ("peak_summary", "peak_summary", "get", "/projects/{pid}/analytics/peak-summary",
     {"params": {"week_start": "2026-01-05"}}),
    ("sentiment", "sentiment", "post", "/projects/{pid}/sentiment/enrich", {}),
    ("age_refine", "age_refine", "post", "/projects/{pid}/age/refine", {}),
    ("brand_suggest", "brand_suggest", "post", "/projects/{pid}/brands/suggest", {"json": {}}),
    ("key_test", "key_test", "post", "/settings/llm-keys/anthropic/test", {}),
    ("rt_run", "reptech_model_run", "post", "/projects/{rid}/reptech/models/run",
     {"json": {"backend": "llm", "llm_model": MODEL}}),
    ("rt_play", "reptech_monitor", "post", "/projects/{rid}/reptech/playground/analyze", {"json": _PLAY}),
    ("rt_batch", "reptech_monitor", "post", "/projects/{rid}/reptech/playground/batch",
     {"files": {"file": ("t.xlsx", _xlsx([("Testo",), ("@bancaxyz truffa",)]), "application/octet-stream")},
      "data": {"analysis": "sentiment"}}),
    ("rt_eval", "reptech_monitor", "post", "/projects/{rid}/reptech/monitor/evaluate",
     {"files": {"file": ("t.xlsx", _xlsx([("Testo", "sentiment"), ("@bancaxyz truffa", "negativo")]),
                         "application/octet-stream")}}),
    ("rt_bias", "reptech_monitor", "post", "/projects/{rid}/reptech/monitor/bias",
     {"files": {"file": ("t.xlsx", _xlsx([("Testo",), ("@bancaxyz truffa",)]), "application/octet-stream")}}),
]


def _threaded(target):
    """I job girano DAVVERO in un altro thread: la ContextVar dell'endpoint non arriva lì."""
    t = threading.Thread(target=target)
    t.start()
    t.join()


@pytest.mark.parametrize("name,feature,method,path,kw", _FEATURE_ENDPOINTS, ids=[e[0] for e in _FEATURE_ENDPOINTS])
def test_every_ai_endpoint_sets_feature(name, feature, method, path, kw, client, db, db_engine, db_org_id,
                                        org_key, hermetic, monkeypatch):
    from app.ai.age_estimator import get_age_estimator
    from app.ai.brand_suggest import get_brand_suggester
    from app.ai.peak_summary import get_peak_summary_generator
    from app.ai.sentiment import get_sentiment_scorer
    from app.api import age_llm as age_llm_api
    from app.api import reptech_jobs
    from app.api import sentiment as sentiment_api
    from app.api.ask import get_ask_generator
    from app.api.ingest import get_mapping_suggester
    from app.api.output import get_insight_generator
    from app.api.themes import get_theme_generator
    from app.main import app
    from app.models import AiUsage
    from app.reptech import pipeline
    from app.reptech.classifier import LiteLLMReptechClassifier
    from app.reptech.pipeline import run_entities
    from tests.reptech_helpers import ENTI, make_project, upload

    org_key("anthropic")
    _fake_litellm(monkeypatch, usage=(50, 10), content="[]")
    # generatori VERI (LiteLLM*): passano da complete() → registro
    for dep in (get_mapping_suggester, get_insight_generator, get_ask_generator, get_theme_generator,
                get_peak_summary_generator, get_sentiment_scorer, get_age_estimator, get_brand_suggester):
        app.dependency_overrides.pop(dep, None)
    S = sessionmaker(bind=db_engine)
    for mod in (sentiment_api, age_llm_api, reptech_jobs):
        monkeypatch.setattr(mod, "_spawn", _threaded)
        monkeypatch.setattr(mod, "_SESSION_FACTORY", S)
    monkeypatch.setattr(pipeline, "CLASSIFIER_FACTORY", lambda: LiteLLMReptechClassifier(model=MODEL))

    p = Project(name="Feat", org_id=db_org_id); db.add(p); db.flush(); pid = p.id
    for i in range(4):
        db.add(Mention(project_id=pid, text=f"colazione buonissima marca{i}", channel="instagram",
                       author_handle=f"@autore{i}", likes=i,
                       published_at=datetime(2026, 1, 7, 12, i, tzinfo=timezone.utc)))
    db.commit()
    rid, ds = make_project(db, db_org_id)
    upload(db, rid, ENTI)
    db.add(Mention(project_id=rid, dataset_id=ds, channel="twitter", author_handle="@u1",
                   text="@bancaxyz problema col conto",
                   published_at=datetime(2026, 2, 1, 12, tzinfo=timezone.utc)))
    db.commit()
    run_entities(db, rid, {})

    if name == "mapping":
        r = client.post(f"/projects/{pid}/ingest/preview",
                        files={"files": ("export.csv", io.BytesIO(b"Colx,Coly\nciao,@joe\n"), "text/csv")})
        assert r.status_code == 200, r.text
        fp = r.json()["files"][0]
        mapping = {c["column"]: c["canonical_field"] for c in fp["proposed_mapping"]}
        path, kw = f"/projects/{pid}/ingest/datasets/{fp['dataset_id']}/ai-mapping", {"json": {"mapping": mapping}}
        method = "post"
    before = len(_rows(db_engine))
    r = getattr(client, method)(path.format(pid=pid, rid=rid), **kw)
    assert r.status_code < 500 or r.status_code == 502, (r.status_code, r.text)
    new = _rows(db_engine)[before:]
    assert new, f"{name}: nessuna riga ai_usage ({r.status_code} {r.text[:200]})"
    assert {u.feature for u in new} == {feature}, [u.feature for u in new]
    if feature != "key_test":
        expected_pid = rid if path.startswith("/projects/{rid}") or "/reptech/" in path else pid
        assert {u.project_id for u in new} == {expected_pid}
        assert all(u.user_id is not None for u in new)
    assert all(isinstance(u, AiUsage) for u in new)
