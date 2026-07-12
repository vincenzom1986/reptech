"""Dieta text: momentum e theme-network senza fetch della colonna text (353MB).

Parita' full-body: colonne snelle == colonne piene, perche' il matching e'
materializzato (mention_theme) e la diversita' non entra nei movers/nodi."""
from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.models import Mention, Project


def _seed_project(client, db_engine, db_org_id):
    """Copia di test_theme_store_parity._seed_project: Project + 6 Mention con
    testi che matchano il FakeThemeGenerator (conftest.client) + POST /themes/generate."""
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="Parity", org_id=db_org_id)
        s.add(p); s.flush()
        texts = ["la consegna e' in ritardo", "spedizione veloce", "prezzo troppo caro",
                 "costo giusto", "nulla di che", "consegna e prezzo entrambi male"]
        for i, t in enumerate(texts):
            s.add(Mention(project_id=p.id, text=t, author_handle=f"@u{i}", url=f"http://x/{i}",
                          sentiment=[0.9, 0.5, -0.9, 0.2, 0.0, -0.5][i], channel="tw",
                          likes=i, reach=10 * i,
                          published_at=datetime(2026, 1, 5 + i, tzinfo=timezone.utc)))
        s.commit()
        pid = p.id
    assert client.post(f"/projects/{pid}/themes/generate").status_code == 200
    return pid


def test_themes_parity_slim_vs_full_columns(client, db_engine, db_org_id, monkeypatch):
    """Dieta colonne di _cached_themes: fetch a 8 colonne == fetch pieno
    (_MENTION_COLUMNS). theme_breakdown legge solo id/text/author_handle/
    sentiment/reach/engagement/channel/published_at → l'output /themes non cambia."""
    from app.api import analytics
    from app.api import themes as themes_api
    from app.metrics import graph_cache
    pid = _seed_project(client, db_engine, db_org_id)
    url = f"/projects/{pid}/themes"
    slim = client.get(url).json()
    graph_cache.panels.clear(); graph_cache.clear(); graph_cache.brand_ids.clear()
    monkeypatch.setattr(themes_api, "_THEMES_COLUMNS", analytics._MENTION_COLUMNS)
    full = client.get(url).json()
    assert slim == full


def test_breakdown_include_diversity_false_neutral_fields(db_engine, db_org_id, client):
    """Unit: con include_diversity=False l'output e' identico tranne
    low_diversity=False/diversity_reason='' e NON tocca row['text']."""
    from app.metrics.sql_summary import _load_taxonomy
    from app.metrics.theme_store import load_theme_assignments
    from app.metrics.themes import theme_breakdown

    pid = _seed_project(client, db_engine, db_org_id)
    S = sessionmaker(bind=db_engine)
    with S() as db:
        taxonomy, _ = _load_taxonomy(db, pid)
        assignments = load_theme_assignments(db, pid)
        mentions = db.query(Mention).filter(Mention.project_id == pid).order_by(Mention.id).all()
        rows = [{
            "id": m.id, "text": m.text, "author_handle": m.author_handle,
            "channel": m.channel, "sentiment": m.sentiment, "reach": m.reach,
            "engagement": m.engagement,
            "published_at": m.published_at.isoformat() if m.published_at else None,
        } for m in mentions]

        # full = include_diversity=True (default), diet = False, sulle stesse rows (con text).
        full = theme_breakdown(rows, None, taxonomy, {}, assignments=assignments, include_diversity=True)
        diet = theme_breakdown(rows, None, taxonomy, {}, assignments=assignments, include_diversity=False)

    full_by_id = {t["id"]: t for t in full["themes"]}
    diet_by_id = {t["id"]: t for t in diet["themes"]}
    assert full_by_id.keys() == diet_by_id.keys()
    for tid, full_theme in full_by_id.items():
        diet_theme = diet_by_id[tid]
        stripped_full = {k: v for k, v in full_theme.items()
                         if k not in ("low_diversity", "diversity_reason")}
        stripped_diet = {k: v for k, v in diet_theme.items()
                         if k not in ("low_diversity", "diversity_reason")}
        assert stripped_full == stripped_diet
        assert diet_theme["low_diversity"] is False
        assert diet_theme["diversity_reason"] == ""
    # top-level counters (classified/unclassified/total) identical too.
    assert {k: v for k, v in full.items() if k != "themes"} == {k: v for k, v in diet.items() if k != "themes"}

    # Ri-chiama diet su rows SENZA la chiave "text" (ma con "id" e assignments):
    # nessuna eccezione, stesso risultato (fast-path assign_from_store non legge text;
    # include_diversity=False non legge text).
    rows_no_text = [{k: v for k, v in r.items() if k != "text"} for r in rows]
    diet_no_text = theme_breakdown(rows_no_text, None, taxonomy, {}, assignments=assignments,
                                   include_diversity=False)
    assert diet_no_text == diet


def test_momentum_parity_slim_vs_full_columns(client, db_engine, db_org_id, monkeypatch):
    """Full-body: risposta momentum con _MOMENTUM_COLUMNS == con _MENTION_COLUMNS."""
    from app.api import analytics
    from app.metrics import graph_cache
    pid = _seed_project(client, db_engine, db_org_id)
    url = f"/projects/{pid}/analytics/momentum?from=2026-01-01&to=2026-01-31"
    slim = client.get(url).json()
    graph_cache.panels.clear()
    graph_cache.clear()          # TRAPPOLA nota: senza clear il 2o GET e' un hit
    graph_cache.brand_ids.clear()
    monkeypatch.setattr(analytics, "_MOMENTUM_COLUMNS", analytics._MENTION_COLUMNS)
    full = client.get(url).json()
    assert slim == full
    assert slim["needs_generation"] is False
    assert slim["movers"]["rising"] or slim["movers"]["falling"] or slim["kpis"]


def test_network_parity_slim_vs_full_columns(client, db_engine, db_org_id, monkeypatch):
    """Full-body: theme-network default (subnodes=false) senza text == con text."""
    from app.api import analytics
    from app.metrics import graph_cache
    pid = _seed_project(client, db_engine, db_org_id)
    url = f"/projects/{pid}/analytics/theme-network"
    slim = client.get(url).json()
    graph_cache.clear()
    graph_cache.panels.clear()
    graph_cache.brand_ids.clear()
    monkeypatch.setattr(analytics, "_NETWORK_COLUMNS_NOTEXT", analytics._NETWORK_COLUMNS)
    full = client.get(url).json()
    assert slim == full
    assert slim["needs_generation"] is False
    assert slim["nodes"]
    # subnodes=false di default -> nessun sotto-nodo calcolato (dieta non lo tocca).
    assert slim["subnodes"] == []


def test_network_subnodes_still_has_text(client, db_engine, db_org_id):
    """subnodes=1 continua a fetchare text: i sotto-nodi keyword esistono."""
    pid = _seed_project(client, db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/analytics/theme-network?subnodes=1").json()
    assert "subnodes" in r  # shape attuale del payload con sottotemi
    assert len(r["subnodes"]) > 0
