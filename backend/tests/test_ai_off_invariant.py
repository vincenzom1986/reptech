"""Invariante «AI spenta ⇒ zero chiamate LLM» (AI opzionale, chiusura F1).

L'org ha una chiave salvata ma l'AI è spenta: percorriamo i flussi principali del tool
(import, dashboard, lens, temi, Dati, export, RepTech con arricchimento e report, fonti
automatiche, warmer) e verifichiamo che l'imbuto `complete()` e `litellm.completion`
non vengano MAI chiamati. Le chiamate vengono contate (non solo fatte fallire), perché
diversi passaggi (warmer, job, after_ingest) catturano le eccezioni e le scrivono nel log.
"""
import io
import json
import pathlib
import re
import sys

import pytest
from sqlalchemy.orm import sessionmaker

from app.ai.age_estimator import get_age_estimator
from app.ai.sentiment import get_sentiment_scorer
from app.api import reptech_jobs
from app.api.ask import get_ask_generator
from app.api.ingest import get_mapping_suggester
from app.api.output import get_insight_generator
from app.api.themes import get_theme_generator
from app.config import settings
from app.main import app
from app.models import AiUsage, DataSource, Mention, ProjectThemes, ReptechModel
from tests.reptech_helpers import ENTI, TEMATICO
from tests.test_reptech_job import CSV as RT_CSV
from tests.test_reptech_job import _dict, _ingest

# Colonne riconoscibili solo in parte: mancano canale e sentiment (campi chiave) e ci sono
# colonne senza alias → in passato era proprio il caso che faceva partire il mapping AI.
LISTENING_CSV = (
    "Message,Date,Author,Colonna strana\n"
    "la consegna e' in ritardo,2026-05-04 09:00,@anna,x\n"
    "prezzo troppo caro,2026-05-05 10:00,@bruno,y\n"
    "spedizione veloce e prezzo giusto,2026-05-12 11:00,@carla,z\n"
    "nulla di che,2026-05-13 12:00,@dario,w\n"
).encode()

_AI_OVERRIDES = (get_mapping_suggester, get_insight_generator, get_theme_generator,
                 get_ask_generator, get_sentiment_scorer, get_age_estimator)


@pytest.fixture
def llm_tripwire(monkeypatch):
    """Sostituisce `complete` ovunque sia stato importato (+ litellm.completion) con una
    funzione che registra la chiamata e solleva AssertionError("LLM chiamato")."""
    import app.ingest.ai.llm as llm
    original = llm.complete
    calls: list[str] = []

    def _boom(*a, **k):
        calls.append("complete")
        raise AssertionError("LLM chiamato")

    for name, mod in list(sys.modules.items()):
        if (name == "app" or name.startswith("app.")) and getattr(mod, "complete", None) is original:
            monkeypatch.setattr(mod, "complete", _boom)
    monkeypatch.setattr(llm, "complete", _boom)
    try:
        import litellm
    except ImportError:  # pragma: no cover - litellm è nei requirements
        litellm = None
    if litellm is not None:
        def _boom_litellm(*a, **k):
            calls.append("litellm.completion")
            raise AssertionError("LLM chiamato")
        monkeypatch.setattr(litellm, "completion", _boom_litellm)
    return calls


@pytest.fixture
def real_generators():
    """Toglie i generatori Fake del fixture `client`: se un flusso arrivasse a un
    generatore AI, userebbe quello vero (LiteLLM) e farebbe scattare il tripwire."""
    for dep in _AI_OVERRIDES:
        app.dependency_overrides.pop(dep, None)
    yield


@pytest.fixture
def inline_reptech(monkeypatch, db_engine):
    # NB: CLASSIFIER_FACTORY NON viene sostituito: la pipeline usa il suo default reale.
    monkeypatch.setattr(reptech_jobs, "_spawn", lambda target: target())
    monkeypatch.setattr(reptech_jobs, "_SESSION_FACTORY", sessionmaker(bind=db_engine))


def _ok(r):
    assert 200 <= r.status_code < 300, (r.request.url, r.status_code, r.text[:300])
    return r


def test_ai_off_walks_main_flows(client, ai_off, org_key, db, db_engine, db_org_id,
                                 llm_tripwire, real_generators, inline_reptech, monkeypatch):
    org_key("anthropic")          # la chiave c'è: è l'interruttore a fermare tutto
    assert _ok(client.get("/ai/status")).json()["enabled"] is False

    # --- listening: preview + confirm con campi chiave mancanti -------------------------
    pid = _ok(client.post("/projects", json={"name": "L"})).json()["id"]
    prev = _ok(client.post(f"/projects/{pid}/ingest/preview",
                           files={"files": ("export.csv", io.BytesIO(LISTENING_CSV), "text/csv")})).json()
    fp = prev["files"][0]
    unmapped = [c["column"] for c in fp["proposed_mapping"] if not c["canonical_field"]]
    assert unmapped, "il CSV deve lasciare colonne non mappate (caso che prima chiamava l'AI)"
    assert all(c["source"] != "ai" for c in fp["proposed_mapping"])
    mapping = {c["column"]: c["canonical_field"] for c in fp["proposed_mapping"] if c["canonical_field"]}
    res = _ok(client.post(f"/projects/{pid}/ingest/confirm", json={
        "upload_id": prev["upload_id"], "files": [{"dataset_id": fp["dataset_id"], "mapping": mapping}]})).json()
    assert res["results"][0]["rows_ok"] == 4

    # tassonomia già esistente (generata quando l'AI era accesa): i temi si calcolano senza LLM
    db.add(ProjectThemes(project_id=pid, model="x", sample_size=4, themes=[
        {"id": "consegne", "name": "Consegne", "description": "", "keywords": ["consegna", "spedizione"]},
        {"id": "prezzi", "name": "Prezzi", "description": "", "keywords": ["prezzo", "caro"]},
    ]))
    db.commit()

    base = f"/projects/{pid}"
    _ok(client.get(f"{base}/analytics/overview"))
    _ok(client.get(f"{base}/analytics/summary", params={"lite": "true"}))
    _ok(client.get(f"{base}/analytics/summary"))
    _ok(client.get(f"{base}/analytics/indices"))
    _ok(client.get(f"{base}/lens/rows"))
    ids = [m.id for m in db.query(Mention).filter_by(project_id=pid).all()]
    assert len(_ok(client.post(f"{base}/lens/posts", json={"ids": ids})).json()) == 4
    themes = _ok(client.get(f"{base}/themes")).json()
    assert not themes.get("needs_generation")
    assert len(_ok(client.get(f"{base}/mentions")).json()) == 4
    for ext in ("csv", "xlsx", "pptx"):
        _ok(client.get(f"{base}/export.{ext}"))

    # --- fonte automatica: feed RSS locale ------------------------------------------------
    from app.ingest.sources import runner
    from tests.test_sources import RSS, _client
    monkeypatch.setattr(settings, "sources_allow_private_hosts", True)
    monkeypatch.setattr(runner, "HTTP_FACTORY", _client(lambda r: __import__("httpx").Response(200, content=RSS)))
    src = DataSource(project_id=pid, kind="rss", name="Quotidiano", config={"url": "http://feed.local/rss"})
    db.add(src)
    db.commit()
    out = runner.run_source(db, src, org_id=db_org_id)
    assert (out["status"], out["new"]) == ("ok", 2), out

    # --- warmer eseguito in modo sincrono -------------------------------------------------
    from app.metrics import graph_cache, warmer
    graph_cache.panels.clear()
    with sessionmaker(bind=db_engine)() as s:
        warm = warmer.warm_project(s, pid)
    assert warm and "error" not in warm.values(), warm
    assert llm_tripwire == [], f"LLM chiamato dai flussi listening: {llm_tripwire}"

    # --- RepTech: dizionari + preview/confirm con arricchimento inline -------------------
    rid = _ok(client.post("/projects", json={"name": "RT", "kind": "reptech"})).json()["id"]
    # anche con un modello LLM attivo nel registro, la pipeline non deve chiamarlo
    db.add(ReptechModel(project_id=rid, version="llm:anthropic/claude-sonnet-4-6@v2", backend="llm",
                        params={"llm_model": "anthropic/claude-sonnet-4-6"}, label="x", active=True))
    db.commit()
    assert _dict(client, rid, ENTI, "enti").status_code == 201
    assert _dict(client, rid, TEMATICO, "tematico").status_code == 201
    assert _ok(_ingest(client, rid, RT_CSV)).json()["results"][0]["rows_ok"] == 3
    assert llm_tripwire == [], f"LLM chiamato dall'arricchimento RepTech: {llm_tripwire}"
    st =_ok(client.get(f"/projects/{rid}/reptech/enrich/status")).json()
    assert st["status"] == "done" and st["classified"] >= 1, st
    pdf = _ok(client.get(f"/projects/{rid}/reptech/reports/periodico", params={"format": "pdf"}))
    assert pdf.content[:4] == b"%PDF"

    assert llm_tripwire == [], f"LLM chiamato con AI spenta: {llm_tripwire}"
    # F2: nessuna chiamata ⇒ nessuna riga nel registro dei consumi
    db.expire_all()
    assert db.query(AiUsage).count() == 0, "con AI spenta i flussi non devono scrivere ai_usage"


def test_estimate_endpoint_off_is_409_and_writes_no_usage(client, ai_off, org_key, db, llm_tripwire):
    org_key("anthropic")
    pid = _ok(client.post("/projects", json={"name": "E"})).json()["id"]
    r = client.post(f"/projects/{pid}/ai/estimate", json={"feature": "insight", "params": {}})
    assert r.status_code == 409, r.text
    assert r.json()["code"] == "ai_disabled"
    assert llm_tripwire == []
    db.expire_all()
    assert db.query(AiUsage).count() == 0


def test_litellm_only_in_llm_module():
    root = pathlib.Path(__file__).resolve().parents[1] / "app"
    allowed = root / "ingest" / "ai" / "llm.py"
    pat = re.compile(r"^\s*(import\s+litellm\b|from\s+litellm\b)", re.MULTILINE)
    offenders = [str(p.relative_to(root.parent)) for p in root.rglob("*.py")
                 if p != allowed and pat.search(p.read_text(encoding="utf-8"))]
    assert offenders == [], f"litellm importato fuori da app/ingest/ai/llm.py: {offenders}"
    assert pat.search(allowed.read_text(encoding="utf-8")), "llm.py deve restare l'unico punto d'ingresso"


def test_ai_off_manual_themes(client, ai_off, org_key, db, llm_tripwire, real_generators):
    """F3: con l'AI spenta i temi si creano/modificano a mano senza alcuna chiamata LLM."""
    org_key("anthropic")
    pid = _ok(client.post("/projects", json={"name": "Manuale"})).json()["id"]
    db.add_all([Mention(project_id=pid, text=t) for t in
                ("la consegna e' in ritardo", "prezzo troppo caro", "nulla di che")])
    db.commit()
    st = _ok(client.get(f"/projects/{pid}/themes/status")).json()
    assert st["has_taxonomy"] is False
    saved = _ok(client.put(f"/projects/{pid}/themes/manual", json={"themes": [
        {"name": "Consegne", "keywords": ["consegna", "ritardo"]},
        {"name": "Prezzi", "keywords": ["prezzo"]}]})).json()
    assert saved["tax_id"]
    st = _ok(client.get(f"/projects/{pid}/themes/status")).json()
    assert st["source"] == "manual" and st["store_valid"] is True
    themes = _ok(client.get(f"/projects/{pid}/themes")).json()
    assert {t["name"] for t in themes["themes"]} == {"Consegne", "Prezzi"}
    assert llm_tripwire == [], f"LLM chiamato dai temi manuali: {llm_tripwire}"


def test_ai_off_theme_suggest_and_preview(client, ai_off, org_key, db, llm_tripwire, real_generators):
    """F3 Task 3: parole suggerite e anteprima della copertura funzionano con l'AI spenta."""
    org_key("anthropic")
    pid = _ok(client.post("/projects", json={"name": "Suggerimenti"})).json()["id"]
    db.add_all([Mention(project_id=pid, text=t) for t in
                ["mutuo a tasso fisso", "consegna in ritardo", "rata del mutuo alta"] * 4])
    db.commit()
    sug = _ok(client.get(f"/projects/{pid}/themes/suggest-keywords?seed=mutuo")).json()
    assert sug["sample_size"] == 12 and sug["exact"] is True
    prev = _ok(client.post(f"/projects/{pid}/themes/manual/preview", json={"themes": [
        {"name": "Mutui", "keywords": ["mutuo"]}]})).json()
    assert prev["classified"] == 8
    assert llm_tripwire == [], f"LLM chiamato da suggerimenti/anteprima: {llm_tripwire}"
