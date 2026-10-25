"""Job affinamento eta' LLM (Fase 2): top-N autori per interazioni, 409 pre-flight, status."""
import pytest
from sqlalchemy.orm import sessionmaker

from app.ai.age_estimator import get_age_estimator, FakeAgeEstimator
from app.api import age_llm as age_llm_api
from app.main import app
from app.models import Mention, Project

_ENV_KEYS = ["ANTHROPIC_API_KEY", "OPENAI_API_KEY", "OPENROUTER_API_KEY", "GEMINI_API_KEY"]


@pytest.fixture(autouse=True)
def _llm_key(org_key):
    # il pre-flight resolve_default_model richiede una chiave salvata dall'org
    # (l'env del server non vale per le richieste di un'org): ne salviamo una.
    org_key("anthropic")


def _seed(db_engine, org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="P", org_id=org_id); s.add(p); s.flush(); pid = p.id
        # @hi con molte interazioni, @lo con poche; @news non-social
        for _ in range(2):
            s.add(Mention(project_id=pid, author_handle="@hi", channel="TikTok", text="raga",
                          likes=500))
        s.add(Mention(project_id=pid, author_handle="@lo", channel="Instagram", text="foto", likes=1))
        s.add(Mention(project_id=pid, author_handle="@news", channel="WEB", text="cronaca", likes=999))
        s.commit(); return pid


def _seed_tied(db_engine, org_id):
    """Due autori social a ZERO interazioni (nessun like/comment/share/engagement).

    Inserito PRIMA "@zzz" e poi "@aaa": l'ordine di inserimento e' avverso al
    tie-break, cosi' il test discrimina davvero l'ORDER BY author_handle."""
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="P-tie", org_id=org_id); s.add(p); s.flush(); pid = p.id
        s.add(Mention(project_id=pid, author_handle="@zzz", channel="TikTok", text="zeta"))
        s.add(Mention(project_id=pid, author_handle="@aaa", channel="TikTok", text="alfa"))
        s.commit(); return pid


def test_top_authors_tie_break_is_deterministic(client, db_engine, db_org_id, monkeypatch):
    """PIN — il top-N deve restare riproducibile a parita' di interazioni.

    `_INTERACTIONS` usa coalesce -> 0.0 (non NULL): sui dati reali (interazioni
    valorizzate solo ~36%) moltissimi autori pareggiano a 0, quindi senza il
    secondo criterio `author_handle` l'ordine tra i pari — e con esso il top-N —
    non e' riproducibile tra run. Vedi
    docs/superpowers/specs/2026-07-15-debito-export-design.md §7.
    """
    pid = _seed_tied(db_engine, db_org_id)
    app.dependency_overrides[get_age_estimator] = lambda: FakeAgeEstimator(band="45-54", confidence=0.9)
    monkeypatch.setattr(age_llm_api, "_spawn", lambda t: t())   # job sincrono: esito gia' in DB
    monkeypatch.setattr(age_llm_api, "_SESSION_FACTORY", sessionmaker(bind=db_engine))
    r = client.post(f"/projects/{pid}/age/refine?top_n=1")
    assert r.status_code == 202 and r.json()["total"] == 1
    S = sessionmaker(bind=db_engine)
    with S() as s:
        aaa = s.query(Mention).filter(Mention.author_handle == "@aaa").first()
        zzz = s.query(Mention).filter(Mention.author_handle == "@zzz").first()
    assert aaa.age_source == "llm" and aaa.estimated_age_band == "45-54"  # primo per author_handle
    assert zzz.age_source is None                                          # fuori dal top-1
    app.dependency_overrides.pop(get_age_estimator, None)


def test_refine_top_n_by_interactions(client, db_engine, db_org_id, monkeypatch):
    pid = _seed(db_engine, db_org_id)
    app.dependency_overrides[get_age_estimator] = lambda: FakeAgeEstimator(band="45-54", confidence=0.9)
    monkeypatch.setattr(age_llm_api, "_spawn", lambda t: t())
    monkeypatch.setattr(age_llm_api, "_SESSION_FACTORY", sessionmaker(bind=db_engine))
    r = client.post(f"/projects/{pid}/age/refine?top_n=1")   # solo il top-1 autore
    assert r.status_code == 202 and r.json()["total"] == 1
    S = sessionmaker(bind=db_engine)
    with S() as s:
        hi = s.query(Mention).filter(Mention.author_handle == "@hi").all()
        lo = s.query(Mention).filter(Mention.author_handle == "@lo").first()
        news = s.query(Mention).filter(Mention.author_handle == "@news").first()
    assert all(m.estimated_age_band == "45-54" and m.age_source == "llm" for m in hi)  # top-1 affinato
    assert lo.age_source is None    # non nel top-1
    assert news.age_source is None  # non-social
    app.dependency_overrides.pop(get_age_estimator, None)


def test_refine_upgrades_heuristic_author_to_llm(client, db_engine, db_org_id, monkeypatch):
    """Ragion d'essere della feature: un autore già stimato dall'euristica
    (age_source='heuristic') è ELEGGIBILE al refine LLM (solo 'llm' è escluso da
    _eligible_authors_q) e viene sovrascritto con la stima del generatore."""
    pid = _seed(db_engine, db_org_id)
    S = sessionmaker(bind=db_engine)
    with S() as s:
        s.query(Mention).filter(Mention.author_handle == "@hi").update(
            {"estimated_age_band": "35-44", "age_confidence": 0.45, "age_source": "heuristic"},
            synchronize_session=False)
        s.commit()
    app.dependency_overrides[get_age_estimator] = lambda: FakeAgeEstimator(band="45-54", confidence=0.9)
    monkeypatch.setattr(age_llm_api, "_spawn", lambda t: t())
    monkeypatch.setattr(age_llm_api, "_SESSION_FACTORY", sessionmaker(bind=db_engine))
    r = client.post(f"/projects/{pid}/age/refine?top_n=1")
    assert r.status_code == 202 and r.json()["total"] == 1
    with S() as s:
        hi = s.query(Mention).filter(Mention.author_handle == "@hi").all()
    assert all(m.estimated_age_band == "45-54" and m.age_source == "llm" for m in hi)
    app.dependency_overrides.pop(get_age_estimator, None)


def test_refine_no_llm_key_409(raw_client, db_engine, auth_org, monkeypatch):
    """Org reale (via sessione) senza ProviderKey e senza env -> resolve_default_model
    solleva -> 409 pre-flight, PRIMA di registrare il job. Il progetto va seedato
    sotto la STESSA org dell'utente autenticato, altrimenti _require_project
    risponderebbe 404 (cross-org) invece di 409 (pattern test_sentiment_enrich.py)."""
    pid = _seed(db_engine, auth_org["org_id"])
    raw_client.cookies.set("ri_session", auth_org["cookie"])
    for k in _ENV_KEYS:
        monkeypatch.delenv(k, raising=False)
    r = raw_client.post(f"/projects/{pid}/age/refine")
    assert r.status_code == 409
    assert r.json()["code"] == "ai_disabled"  # org reale senza riga org_ai_settings = AI spenta
