"""Theme diversity without fetching `text`: a per-row signature (`mentions.text_sig`) gives the
same distinct-text count as the lowered/stripped text, so /themes can read 8 small columns."""
import io
from datetime import datetime, timezone

from sqlalchemy import text as sa_text
from sqlalchemy.orm import sessionmaker

from app.api import themes as themes_api
from app.metrics.themes import _theme_metrics, text_signature, theme_breakdown
from app.metrics.theme_store import load_theme_assignments
from app.migrations_support import backfill_text_sig
from app.models import Mention, Project, ProjectThemes

THEME = {"id": "t", "name": "T", "description": "", "keywords": ["promo"]}
TAX = [THEME]


def test_text_signature_normalizes_like_diversity():
    assert text_signature("  Stessa Frase ") == text_signature("stessa frase")
    assert text_signature(None) == text_signature("")
    assert text_signature("a") != text_signature("b")
    assert len(text_signature("x")) == 32


def _rows(promo: bool, n=30):
    if promo:
        return [{"text": "Stessa frase promo", "author_handle": "brand", "reach": 1, "sentiment": 1.0}] * n
    return [{"text": f"discussione varia {i}", "author_handle": f"u{i}", "reach": 1, "sentiment": 0.0} for i in range(n)]


def _sig_only(rows):
    return [{**{k: v for k, v in r.items() if k != "text"}, "text_sig": text_signature(r["text"])} for r in rows]


def test_metrics_from_signature_match_metrics_from_text():
    for promo in (True, False):
        rows = _rows(promo)
        a = _theme_metrics(THEME, rows, classified=len(rows))
        b = _theme_metrics(THEME, _sig_only(rows), classified=len(rows))
        assert (a["low_diversity"], a["diversity_reason"]) == (b["low_diversity"], b["diversity_reason"])
        assert a["low_diversity"] is promo


def _seed(db_engine, org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="P", org_id=org_id)
        s.add(p)
        s.flush()
        s.add(ProjectThemes(project_id=p.id, themes=TAX))
        s.add_all([Mention(project_id=p.id, channel="x", text="promo uguale per tutti", text_sig=text_signature("promo uguale per tutti"),
                           author_handle="brand", sentiment=0.5,
                           published_at=datetime(2026, 5, 1 + i % 20, 12, tzinfo=timezone.utc)) for i in range(40)])
        s.commit()
        return p.id


def test_cached_themes_skips_text_when_store_valid(db_engine, db_org_id, monkeypatch):
    pid = _seed(db_engine, db_org_id)
    S = sessionmaker(bind=db_engine)
    with S() as db:
        load_theme_assignments(db, pid)  # populate the store
        seen: list[tuple] = []
        real = themes_api._fetch_rows

        def spy(*a, **kw):
            seen.append(kw.get("columns"))
            return real(*a, **kw)

        monkeypatch.setattr(themes_api, "_fetch_rows", spy)
        tax_row = themes_api._latest_taxonomy(db, pid)
        out = themes_api._cached_themes(db, pid, tax_row, {}, None, None, None, True, True)
        assert seen and all("text" not in c and "text_sig" in c for c in seen)
        live = theme_breakdown(real(db, pid, None, None, None, columns=themes_api._THEMES_COLUMNS), None, TAX, {})
        assert out["themes"][0]["low_diversity"] is True
        assert [(t["low_diversity"], t["diversity_reason"], t["volume"]) for t in out["themes"]] == \
               [(t["low_diversity"], t["diversity_reason"], t["volume"]) for t in live["themes"]]


def test_cached_themes_keeps_text_when_store_missing(db_engine, db_org_id, monkeypatch):
    pid = _seed(db_engine, db_org_id)
    S = sessionmaker(bind=db_engine)
    with S() as db:
        monkeypatch.setattr(themes_api, "load_theme_assignments", lambda *a, **k: None)
        seen: list[tuple] = []
        real = themes_api._fetch_rows
        monkeypatch.setattr(themes_api, "_fetch_rows", lambda *a, **kw: (seen.append(kw.get("columns")), real(*a, **kw))[1])
        tax_row = themes_api._latest_taxonomy(db, pid)
        out = themes_api._cached_themes(db, pid, tax_row, {}, None, None, None, True, True)
        assert seen and all("text" in c for c in seen)
        assert out["themes"][0]["low_diversity"] is True


def test_backfill_fills_missing_signatures(db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="B", org_id=db_org_id)
        s.add(p)
        s.flush()
        s.add_all([Mention(project_id=p.id, text=" Ciao "), Mention(project_id=p.id, text=None),
                   Mention(project_id=p.id, text="x", text_sig="già")])
        s.commit()
        pid = p.id
    with db_engine.begin() as conn:
        assert backfill_text_sig(conn, batch=2) == 2
        assert backfill_text_sig(conn, batch=2) == 0
        got = dict(conn.execute(sa_text("SELECT text, text_sig FROM mentions WHERE project_id=:p"), {"p": pid}).fetchall())
    assert got[" Ciao "] == text_signature("ciao") and got[None] == text_signature("") and got["x"] == "già"


def test_ingest_confirm_sets_signature(client, db_engine):
    p = client.post("/projects", json={"name": "S"}).json()
    content = "Id,Author,Message,Date\n1,@a,Ciao Mondo,2026-05-01\n2,@b, ciao mondo ,2026-05-01\n".encode()
    prev = client.post(f"/projects/{p['id']}/ingest/preview",
                       files={"files": ("t.csv", io.BytesIO(content), "text/csv")}).json()
    fp = prev["files"][0]
    mapping = {c["column"]: c["canonical_field"] for c in fp["proposed_mapping"] if c["canonical_field"]}
    r = client.post(f"/projects/{p['id']}/ingest/confirm",
                    json={"upload_id": prev["upload_id"], "files": [{"dataset_id": fp["dataset_id"], "mapping": mapping}]})
    assert r.json()["results"][0]["rows_ok"] == 2
    S = sessionmaker(bind=db_engine)
    with S() as s:
        sigs = {m.text_sig for m in s.query(Mention).filter(Mention.project_id == p["id"])}
    assert sigs == {text_signature("ciao mondo")}
