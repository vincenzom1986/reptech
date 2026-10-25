"""AI opzionale F2 (Task 10): stima PRIMA dell'azione (`POST /projects/{id}/ai/estimate`).

Il cuore è `test_estimate_matches_real_calls`: per ogni funzione AI la stima (fatta prima, senza
nessuna chiamata LLM) deve coincidere con le chiamate VERE registrate subito dopo — stesso numero di
chiamate e `tokens_in == ceil(caratteri dei messaggi / 4)`. Funziona solo se stima e azione
costruiscono i messaggi con lo STESSO codice (pianificatori pubblici).

Nessuna chiamata reale: `complete` è sostituito ovunque da un registratore."""
import io
import json
import math
import re
import sys
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.models import Mention, Project

MODEL = "anthropic/claude-sonnet-4-6"
UTC = timezone.utc


def _n_lines(messages) -> int:
    return len([ln for ln in messages[-1]["content"].split("\n") if re.match(r"^\d+\. ", ln)])


def _reply(messages) -> str:
    """Risposta minima VALIDA per la funzione che ha costruito i messaggi."""
    sys_txt = messages[0]["content"] if messages else ""
    if "array JSON di" in sys_txt and "numeri" in sys_txt:                 # sentiment
        return json.dumps([0.1] * _n_lines(messages))
    if "fascia d'età" in sys_txt:                                        # età
        return json.dumps([{"band": "25-34", "confidence": 0.5}] * _n_lines(messages))
    if "TEMI di business" in sys_txt:                                    # temi
        return json.dumps({"themes": [{"id": "consegne", "name": "Consegne", "description": "",
                                       "keywords": ["consegna", "spedizione"]}]})
    if "report in ITALIANO" in sys_txt:                                  # insight
        return json.dumps({"summary": "ok"})
    if "brand" in sys_txt and "array JSON" in sys_txt:                   # suggerimento brand
        return "[]"
    if "Estrai un filtro" in sys_txt:                                    # ask (filtro)
        return "{}"
    if "schema canonico" in sys_txt:                                     # mapping
        return "{}"
    if "vigilanza di tutela" in sys_txt:                                 # RepTech
        return "[]"
    return "ok"


@pytest.fixture
def recorder(monkeypatch):
    """Sostituisce `complete` ovunque sia importato (helper del Task 7) con un registratore."""
    import app.ingest.ai.llm as llm
    original = llm.complete
    calls: list[list[dict]] = []

    def _rec(messages, **kw):
        calls.append([dict(m) for m in messages])
        return _reply(messages)

    for name, mod in list(sys.modules.items()):
        if (name == "app" or name.startswith("app.")) and getattr(mod, "complete", None) is original:
            monkeypatch.setattr(mod, "complete", _rec)
    monkeypatch.setattr(llm, "complete", _rec)
    return calls


@pytest.fixture
def real_ai(client, db_engine, monkeypatch, org_key):
    """Generatori VERI (LiteLLM*), job inline, chiave dell'org, modello di default fisso."""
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
    from app.reptech import pipeline
    from app.reptech.classifier import LiteLLMReptechClassifier

    for k in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "OPENROUTER_API_KEY", "GEMINI_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(settings, "llm_model", MODEL)
    org_key("anthropic")
    for dep in (get_mapping_suggester, get_insight_generator, get_ask_generator, get_theme_generator,
                get_peak_summary_generator, get_sentiment_scorer, get_age_estimator, get_brand_suggester):
        app.dependency_overrides.pop(dep, None)
    S = sessionmaker(bind=db_engine)
    for mod in (sentiment_api, age_llm_api, reptech_jobs):
        monkeypatch.setattr(mod, "_spawn", lambda target: target())
        monkeypatch.setattr(mod, "_SESSION_FACTORY", S)
    monkeypatch.setattr(pipeline, "CLASSIFIER_FACTORY", lambda: LiteLLMReptechClassifier(model=MODEL))
    return client


_TEXTS = ["la consegna è in ritardo da giorni", "prezzo troppo caro per quello che offrono",
          "spedizione veloce, prodotto ottimo", "servizio clienti assente!!", "nulla di che",
          "colazione buonissima stamattina", "pessima esperienza con il corriere", "tutto perfetto"]


def _seed_listening(db, org_id) -> int:
    p = Project(name="Stima", org_id=org_id)
    db.add(p); db.flush()
    for i in range(46):                       # 41 righe senza sentiment → lotti 20+20+1
        db.add(Mention(project_id=p.id, text=f"{_TEXTS[i % len(_TEXTS)]} #{i}", channel="instagram",
                       author_handle=f"@autore{i % 13}", likes=i, reach=100 + i,
                       sentiment=None if i % 11 else (0.8 if i % 2 else -0.7),
                       published_at=datetime(2026, 1, 5 + (i % 6), 12, i, tzinfo=UTC)))
    db.commit()
    return p.id


def _seed_reptech(db, org_id) -> int:
    from app.reptech.pipeline import run_entities
    from tests.reptech_helpers import ENTI, TEMATICO, make_project, upload
    rid, ds = make_project(db, org_id)
    upload(db, rid, ENTI)
    upload(db, rid, TEMATICO, kind="tematico")
    for i, t in enumerate(["@bancaxyz problema col conto bloccato", "@banca_abc mi hanno truffato con un sms falso",
                           "@bancaxyz app che non funziona, otp mai arrivato", "grazie @banca_abc tutto risolto"] * 6):
        db.add(Mention(project_id=rid, dataset_id=ds, channel="twitter", author_handle=f"@u{i}",
                       text=f"{t} ({i})", published_at=datetime(2026, 2, 1, 12, i, tzinfo=UTC)))
    db.commit()
    run_entities(db, rid, {})
    return rid


def _xlsx(rows) -> bytes:
    from openpyxl import Workbook
    wb = Workbook()
    for r in rows:
        wb.active.append(list(r))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _chars(calls) -> int:
    return sum(len(m.get("content") or "") for msgs in calls for m in msgs)


_PLAY = {"text": "@bancaxyz mi hanno truffato, il conto è bloccato", "analysis": "all"}
_BATCH_ROWS = [("Testo",), ("@bancaxyz truffa sul conto",), ("@banca_abc app lenta",)]

# (id, feature, params, real call, comparison: "eq" esatto | "ge" tetto superiore dichiarato)
CASES = [
    ("mapping", "mapping", None, None, "eq"),
    ("themes", "themes", {}, ("post", "/projects/{pid}/themes/generate", {}), "eq"),
    ("insight", "insight", {}, ("post", "/projects/{pid}/insight", {}), "eq"),
    ("insight_filtered", "insight", {"from": "2026-01-06", "to": "2026-01-08", "channel": "instagram"},
     ("post", "/projects/{pid}/insight", {"params": {"from": "2026-01-06", "to": "2026-01-08",
                                                     "channel": "instagram"}}), "eq"),
    ("ask", "ask", {"question": "cosa dicono del prezzo?"},
     ("post", "/projects/{pid}/ask", {"json": {"question": "cosa dicono del prezzo?"}}), "ge"),
    ("peak_summary", "peak_summary", {"week_start": "2026-01-05"},
     ("get", "/projects/{pid}/analytics/peak-summary", {"params": {"week_start": "2026-01-05"}}), "eq"),
    ("peak_summary_neg", "peak_summary", {"week_start": "2026-01-05", "polarity": "negative"},
     ("get", "/projects/{pid}/analytics/peak-summary",
      {"params": {"week_start": "2026-01-05", "polarity": "negative"}}), "eq"),
    ("sentiment", "sentiment", {}, ("post", "/projects/{pid}/sentiment/enrich", {}), "eq"),
    ("age_refine", "age_refine", {"top_n": 12},
     ("post", "/projects/{pid}/age/refine", {"params": {"top_n": 12}}), "eq"),
    ("brand_suggest", "brand_suggest", {}, ("post", "/projects/{pid}/brands/suggest", {"json": {}}), "eq"),
    ("rt_run", "reptech_model_run", {"backend": "llm", "llm_model": MODEL},
     ("post", "/projects/{rid}/reptech/models/run", {"json": {"backend": "llm", "llm_model": MODEL}}), "eq"),
    ("rt_play", "reptech_monitor", {"action": "analyze", **_PLAY},
     ("post", "/projects/{rid}/reptech/playground/analyze", {"json": _PLAY}), "eq"),
    ("rt_batch", "reptech_monitor", {"action": "batch", "analysis": "sentiment", "rows": 2},
     ("post", "/projects/{rid}/reptech/playground/batch",
      {"files": {"file": ("t.xlsx", _xlsx(_BATCH_ROWS), "application/octet-stream")},
       "data": {"analysis": "sentiment"}}), "ge"),
]


@pytest.mark.parametrize("case,feature,params,real,cmp", CASES, ids=[c[0] for c in CASES])
def test_estimate_matches_real_calls(case, feature, params, real, cmp, real_ai, db, db_org_id, recorder):
    client = real_ai
    pid = _seed_listening(db, db_org_id)
    rid = _seed_reptech(db, db_org_id) if feature.startswith("reptech") else None
    target = rid or pid
    if case == "mapping":
        r = client.post(f"/projects/{pid}/ingest/preview",
                        files={"files": ("export.csv", io.BytesIO(b"Colx,Coly,Message\nciao,@joe,testo uno\n"
                                                                  b"ola,@ann,testo due\n"), "text/csv")})
        assert r.status_code == 200, r.text
        fp = r.json()["files"][0]
        mapping = {c["column"]: c["canonical_field"] for c in fp["proposed_mapping"]}
        assert None in mapping.values()
        params = {"dataset_id": fp["dataset_id"], "mapping": mapping}
        real = ("post", f"/projects/{pid}/ingest/datasets/{fp['dataset_id']}/ai-mapping", {"json": {"mapping": mapping}})
    assert recorder == []

    r = client.post(f"/projects/{target}/ai/estimate", json={"feature": feature, "model": None, "params": params})
    assert r.status_code == 200, r.text
    est = r.json()
    assert recorder == [], "la stima non deve MAI chiamare l'LLM"
    assert est["feature"] == feature and est["model"] == MODEL
    assert est["tokens_out_max"] >= est["calls"]

    method, path, kw = real
    rr = getattr(client, method)(path.format(pid=pid, rid=rid), **kw)
    assert rr.status_code < 300, (rr.status_code, rr.text[:300])
    assert recorder, f"{case}: l'azione vera non ha chiamato l'LLM"
    tokens = math.ceil(_chars(recorder) / 4)
    if cmp == "eq":
        assert est["calls"] == len(recorder), (est, len(recorder))
        assert est["tokens_in"] == tokens, (est["tokens_in"], tokens)
        assert est["approx"] is False
    else:
        assert est["calls"] >= len(recorder)
        assert est["tokens_in"] >= tokens, (est["tokens_in"], tokens)
        assert est["approx"] is True


def test_estimate_zero_calls_when_nothing_to_do(real_ai, db, db_org_id, recorder):
    """Nessun dato nella finestra → l'azione non chiamerebbe l'LLM: la stima dice 0 chiamate."""
    pid = _seed_listening(db, db_org_id)
    r = real_ai.post(f"/projects/{pid}/ai/estimate",
                     json={"feature": "peak_summary", "params": {"week_start": "2030-01-07"}})
    assert r.status_code == 200, r.text
    assert (r.json()["calls"], r.json()["tokens_in"], r.json()["tokens_out_max"]) == (0, 0, 0)
    assert recorder == []


def test_estimate_param_validation_same_as_real(real_ai, db, db_org_id, recorder):
    pid = _seed_listening(db, db_org_id)
    for params in ({"week_start": "non-data"}, {"week_start": "2026-01-05", "polarity": "boh"}):
        est = real_ai.post(f"/projects/{pid}/ai/estimate", json={"feature": "peak_summary", "params": params})
        real = real_ai.get(f"/projects/{pid}/analytics/peak-summary", params=params)
        assert est.status_code == real.status_code == 422
        assert est.json()["detail"] == real.json()["detail"]
    assert real_ai.post(f"/projects/{pid}/ai/estimate",
                        json={"feature": "age_refine", "params": {"top_n": 0}}).status_code == 422
    assert recorder == []


def test_estimate_cost_null_without_price(real_ai, db, db_org_id, recorder):
    """Review Focus 4: modello senza prezzo → token sì, costo null, mai 0 €."""
    pid = _seed_listening(db, db_org_id)
    r = real_ai.post(f"/projects/{pid}/ai/estimate",
                     json={"feature": "insight", "model": "openai/modello-libero", "params": {}})
    assert r.status_code == 200, r.text
    e = r.json()
    assert e["model"] == "openai/modello-libero"
    assert e["cost_eur"] is None and e["priced"] is False
    assert e["tokens_in"] > 0 and e["calls"] == 1


def test_estimate_cost_with_price(real_ai, db, db_org_id, recorder):
    from app.ai.usage import cost_eur
    from app.models import AiModelPrice
    pid = _seed_listening(db, db_org_id)
    db.add(AiModelPrice(org_id=db_org_id, model=MODEL, input_eur_per_mtok=Decimal("3"),
                        output_eur_per_mtok=Decimal("15")))
    db.commit()
    e = real_ai.post(f"/projects/{pid}/ai/estimate", json={"feature": "insight", "params": {}}).json()
    assert e["priced"] is True
    assert e["cost_eur"] == pytest.approx(cost_eur(e["tokens_in"], e["tokens_out_max"], (3.0, 15.0)))
    assert e["cap_eur"] is None and e["cap_warning"] is False and e["spent_month_eur"] == 0


def test_estimate_cap_warning(real_ai, db, db_org_id, recorder):
    from app.models import AiModelPrice, AiUsage, OrgAiSettings
    pid = _seed_listening(db, db_org_id)
    db.add(AiModelPrice(org_id=db_org_id, model=MODEL, input_eur_per_mtok=Decimal("3"),
                        output_eur_per_mtok=Decimal("15")))
    row = db.get(OrgAiSettings, db_org_id)
    row.monthly_cap_eur, row.cap_mode = Decimal("1.00"), "warn"
    db.add(AiUsage(org_id=db_org_id, project_id=pid, user_id=1, feature="insight", model=MODEL,
                   tokens_in=10, tokens_out=5, tokens_estimated=False, cost_eur=Decimal("0.999990"),
                   status="ok", created_at=datetime.now(UTC).replace(tzinfo=None)))
    db.commit()
    e = real_ai.post(f"/projects/{pid}/ai/estimate", json={"feature": "insight", "params": {}}).json()
    assert e["cap_eur"] == 1.0 and e["spent_month_eur"] == pytest.approx(0.99999)
    assert e["cost_eur"] > 0.00001 and e["cap_warning"] is True
    # lontani dal tetto → nessun avviso
    row.monthly_cap_eur = Decimal("100")
    db.commit()
    e = real_ai.post(f"/projects/{pid}/ai/estimate", json={"feature": "insight", "params": {}}).json()
    assert e["cap_warning"] is False


def test_estimate_unknown_feature_422(real_ai, db, db_org_id, recorder):
    pid = _seed_listening(db, db_org_id)
    for feature in ("boh", "key_test"):
        r = real_ai.post(f"/projects/{pid}/ai/estimate", json={"feature": feature, "params": {}})
        assert r.status_code == 422, (feature, r.text)


def test_estimate_never_calls_llm(real_ai, db, db_org_id, recorder):
    """Tutte le funzioni, una dopo l'altra: il registratore resta vuoto."""
    pid = _seed_listening(db, db_org_id)
    rid = _seed_reptech(db, db_org_id)
    for feature, params in [("themes", {}), ("insight", {}), ("ask", {"question": "come va?"}),
                            ("peak_summary", {"week_start": "2026-01-05"}), ("sentiment", {}),
                            ("age_refine", {}), ("brand_suggest", {})]:
        assert real_ai.post(f"/projects/{pid}/ai/estimate",
                            json={"feature": feature, "params": params}).status_code == 200, feature
    for params in ({"backend": "llm"}, {"action": "analyze", **_PLAY}, {"action": "evaluate"},
                   {"action": "bias", "rows": 3}):
        feature = "reptech_model_run" if "backend" in params else "reptech_monitor"
        r = real_ai.post(f"/projects/{rid}/ai/estimate", json={"feature": feature, "params": params})
        assert r.status_code == 200, (params, r.text)
    assert recorder == []


def test_estimate_409_when_off(real_ai, db, db_org_id, ai_off, recorder):
    pid = _seed_listening(db, db_org_id)
    r = real_ai.post(f"/projects/{pid}/ai/estimate", json={"feature": "insight", "params": {}})
    assert r.status_code == 409 and r.json()["code"] == "ai_disabled"
    assert recorder == []


def test_estimate_other_org_project_404(real_ai, db, recorder):
    from app.models import Organization
    other = Organization(name="Altra"); db.add(other); db.flush()
    p = Project(name="Loro", org_id=other.id); db.add(p); db.commit()
    r = real_ai.post(f"/projects/{p.id}/ai/estimate", json={"feature": "insight", "params": {}})
    assert r.status_code == 404


# --- Fix round 1: progetti grandi → lavoro limitato, cache, flag approx ----------------------------

@pytest.fixture
def fetch_spy(monkeypatch):
    """Conta le chiamate a `_fetch_rows` (il fetch completo, testo incluso) in ogni modulo app."""
    import app.api.analytics as an
    original = an._fetch_rows
    calls: list[tuple] = []

    def _spy(*a, **k):
        calls.append(k.get("columns", "ALL"))
        return original(*a, **k)

    for name, mod in list(sys.modules.items()):
        if (name == "app" or name.startswith("app.")) and getattr(mod, "_fetch_rows", None) is original:
            monkeypatch.setattr(mod, "_fetch_rows", _spy)
    return calls


@pytest.fixture
def small_limits(monkeypatch):
    """Soglie piccole: il progetto di test (46 righe) diventa «grande» per gli stimatori."""
    from app.ai import estimate
    monkeypatch.setattr(estimate, "LARGE_ROWS", 10)
    monkeypatch.setattr(estimate, "SUBSET_ROWS", 12)
    monkeypatch.setattr(estimate, "SAMPLE_ROWS", 10)
    monkeypatch.setattr(estimate, "THEME_CANDIDATES", 50)   # ≥ righe per fascia: come i 1000 reali vs cap 400
    return estimate


def _est(client, pid, feature, params):
    r = client.post(f"/projects/{pid}/ai/estimate", json={"feature": feature, "params": params})
    assert r.status_code == 200, r.text
    return r.json()


def _real_tokens(client, recorder, method, path, **kw):
    recorder.clear()
    rr = getattr(client, method)(path, **kw)
    assert rr.status_code < 300, rr.text[:300]
    return len(recorder), math.ceil(_chars(recorder) / 4)


@pytest.mark.parametrize("feature,params,method,path,kw", [
    ("ask", {"question": "come va?"}, "post", "/projects/{pid}/ask", {"json": {"question": "come va?"}}),
    ("insight", {}, "post", "/projects/{pid}/insight", {}),
    ("themes", {}, "post", "/projects/{pid}/themes/generate", {}),
], ids=["ask", "insight", "themes"])
def test_large_project_never_full_fetch(feature, params, method, path, kw, real_ai, db, db_org_id,
                                        recorder, fetch_spy, small_limits):
    """Sopra la soglia la stima NON rifà il fetch completo dell'azione vera: legge un sottoinsieme
    limitato, è marcata approx e resta nell'ordine di grandezza della chiamata vera."""
    pid = _seed_listening(db, db_org_id)
    est = _est(real_ai, pid, feature, params)
    assert fetch_spy == [], f"la stima di {feature} ha fatto il fetch completo: {fetch_spy}"
    assert est["approx"] is True
    assert recorder == []
    calls, tokens = _real_tokens(real_ai, recorder, method, path.format(pid=pid), **kw)
    assert est["calls"] == calls
    assert 0.8 * tokens <= est["tokens_in"] <= 1.5 * tokens, (est["tokens_in"], tokens)


def test_bounded_rows_cap(real_ai, db, db_org_id, small_limits, monkeypatch):
    """Il sottoinsieme del contesto (ask/insight) tocca al più SUBSET_ROWS righe + i top post, e
    tiene tutti i giorni (le serie giornaliere del contesto non perdono date)."""
    seen: list[list[dict]] = []
    original = small_limits._bounded_rows

    def _spy(*a, **k):
        rows = original(*a, **k)
        seen.append(rows)
        return rows
    monkeypatch.setattr(small_limits, "_bounded_rows", _spy)
    pid = _seed_listening(db, db_org_id)
    _est(real_ai, pid, "insight", {})
    rows = seen[0]
    assert len(rows) <= small_limits.SUBSET_ROWS + small_limits.TOP_POSTS + 6
    all_days = {f"2026-01-{5 + d:02d}" for d in range(6)}
    assert {r["published_at"][:10] for r in rows} == all_days


@pytest.mark.parametrize("feature,params", [
    ("ask", {"question": "come va?"}), ("insight", {}), ("themes", {}), ("sentiment", {}),
    ("age_refine", {}), ("brand_suggest", {})], ids=lambda v: v if isinstance(v, str) else "")
def test_second_estimate_served_from_cache(feature, params, real_ai, db, db_org_id, recorder, monkeypatch):
    from app.ai import estimate
    pid = _seed_listening(db, db_org_id)
    hits: list[str] = []
    original = estimate._chars_of

    def _spy(msgs):
        hits.append("x")
        return original(msgs)
    monkeypatch.setattr(estimate, "_chars_of", _spy)
    import app.api.ask as ask_api
    contexts: list[int] = []
    orig_ctx = ask_api.build_ask_context

    def _ctx_spy(*a, **k):
        contexts.append(1)
        return orig_ctx(*a, **k)
    monkeypatch.setattr(ask_api, "build_ask_context", _ctx_spy)
    first = _est(real_ai, pid, feature, params)
    n = len(hits)
    assert n > 0
    second = _est(real_ai, pid, feature, params)
    assert second == first
    # ask: solo la 1ª chiamata (domanda) si ricostruisce; il contesto pesante viene dalla cache
    assert len(hits) - n == (2 if feature == "ask" else 0)
    if feature == "ask":
        assert len(contexts) == 1, "il contesto della 2ª chiamata va calcolato una volta sola"


def test_sentiment_large_calls_exact_chars_sampled(real_ai, db, db_org_id, recorder, small_limits):
    pid = _seed_listening(db, db_org_id)                  # 41 righe target
    est = _est(real_ai, pid, "sentiment", {})
    assert est["approx"] is True
    calls, tokens = _real_tokens(real_ai, recorder, "post", f"/projects/{pid}/sentiment/enrich")
    assert est["calls"] == calls == 3
    assert 0.7 * tokens <= est["tokens_in"] <= 1.3 * tokens, (est["tokens_in"], tokens)


def test_reptech_run_large_calls_exact_chars_sampled(real_ai, db, db_org_id, recorder, small_limits):
    rid = _seed_reptech(db, db_org_id)                    # 24 righe → 2 lotti da 20
    p = {"backend": "llm", "llm_model": MODEL}
    est = _est(real_ai, rid, "reptech_model_run", p)
    assert est["approx"] is True
    calls, tokens = _real_tokens(real_ai, recorder, "post", f"/projects/{rid}/reptech/models/run", json=p)
    assert est["calls"] == calls == 2
    assert 0.7 * tokens <= est["tokens_in"] <= 1.3 * tokens, (est["tokens_in"], tokens)


def test_small_projects_stay_exact(real_ai, db, db_org_id, recorder):
    pid = _seed_listening(db, db_org_id)
    for feature in ("sentiment", "insight", "themes"):
        assert _est(real_ai, pid, feature, {})["approx"] is False
