from datetime import datetime, timezone
from sqlalchemy.orm import sessionmaker
from app.models import Mention, Project
from app.metrics.insights import is_placeholder_handle, top_influencers, enriched_top_authors
from app.metrics.sql_summary import sql_summary
from app.metrics.indices import DEFAULT_INDEX_CONFIG
from app.api.analytics import _fetch_rows

def test_is_placeholder_handle():
    for h in ["Instagram User", "instagram user", "Facebook User", "Anonymous", "", None, "(sconosciuto)"]:
        assert is_placeholder_handle(h) is True
    for h in ["GibelliRoberto", "Cookist", "mario.rossi"]:
        assert is_placeholder_handle(h) is False


def test_generic_signatures_are_placeholders():
    # firme generiche di CMS/feed osservate sui dati reali (Test01 / Brandwatch 91)
    generic = [
        "admin", "Admin", "ADMIN", "admin2", "admin3137", "Webkul Admin", "kynose_admin",
        "administrator", "administrador", "root", "Redazione", "REDAZIONE", "Redazione online",
        "Scritto da Redazione", "Redazione Jamma", "Editor", "editor, editor", "staff", "Webmaster",
        "noreply", "no-reply", "newsroom", "moderator", "Service Bot",
        "pointblog.net RSS feed", "onesmablog.com RSS feed", "Chili Wealth | News Feed",
    ]
    for h in generic:
        assert is_placeholder_handle(h) is True, h
    real = [
        "Staffetta Quotidiana", "GAM EDITORI", "Adnkronos", "Mostafa Maher", "davidcisneros",
        "carbonmagazine.co.uk", "Benjamin Von Wong", "Energy Manager", "Rinnovabili", "Jobie Grado",
        "Rootless Crew", "Adminata", "Botanica Verde", "ENEA - Agenzia nazionale",
    ]
    for h in real:
        assert is_placeholder_handle(h) is False, h

def _seed(db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="P", org_id=db_org_id); s.add(p); s.flush()
        s.add_all([
            Mention(project_id=p.id, author_handle="Instagram User", influencer_score=10, sentiment=1.0, reach=5, published_at=datetime(2026,5,1,tzinfo=timezone.utc)),
            Mention(project_id=p.id, author_handle="Cookist", influencer_score=90, sentiment=1.0, reach=5, published_at=datetime(2026,5,1,tzinfo=timezone.utc)),
            Mention(project_id=p.id, author_handle="GibelliRoberto", sentiment=-1.0, reach=5, published_at=datetime(2026,5,1,tzinfo=timezone.utc)),
        ]); s.commit(); return p.id

def test_placeholder_excluded_parity(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    db = sessionmaker(bind=db_engine)()
    rows = _fetch_rows(db, pid, None, None, None)
    got = sql_summary(db, pid, None, None, None, DEFAULT_INDEX_CONFIG)
    assert got["top_influencers"] == top_influencers(rows)
    assert got["top_authors_enriched"] == enriched_top_authors(rows)
    handles = [a["author_handle"] for a in got["top_authors_enriched"]]
    assert "Instagram User" not in handles  # placeholder escluso
    assert "GibelliRoberto" in handles
    # placeholder escluso anche da influencer + ranking legacy top_authors (export/digest)
    assert "Instagram User" not in [a["author_handle"] for a in got["top_influencers"]]
    assert "Instagram User" not in [a["author_handle"] for a in got["top_authors"]]
    db.close()
