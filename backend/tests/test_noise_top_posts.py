"""Top posts and peak representative posts prefer non-noisy posts (CMS signatures,
spam domains); noisy posts remain only when nothing cleaner exists."""
from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.api.analytics import _fetch_rows
from app.metrics.aggregate import summarize
from app.metrics.indices import DEFAULT_INDEX_CONFIG
from app.metrics.sql_summary import sql_summary
from app.metrics.themes import peak_detail
from app.models import Mention, Project

NOISY_ADMIN = {"author_handle": "admin", "domain": "jamma.it", "text": "ADM e i concessionari"}
NOISY_SPAM = {"author_handle": "mario88", "domain": "equip.gtmarine.ru", "text": "bonus casino non aams"}
CLEAN = {"author_handle": "mario", "domain": "twitter.com", "text": "ADM presenta il bilancio"}


def _rows():
    return [
        {**NOISY_ADMIN, "id": 1, "reach": 1000, "engagement": 9.0, "likes": 500, "comments": 0, "shares": 0},
        {**NOISY_SPAM, "id": 2, "reach": 900, "engagement": 8.0, "likes": 400, "comments": 0, "shares": 0},
        {**CLEAN, "id": 3, "reach": 10, "engagement": 1.0, "likes": 5, "comments": 0, "shares": 0},
    ]


def test_pure_top_posts_prefer_clean_and_fall_back_to_noise():
    top = summarize(_rows())["top_posts"]
    assert top[0]["author_handle"] == "mario"
    assert len(top) == 1
    only_noise = summarize(_rows()[:2])["top_posts"]
    assert [p["author_handle"] for p in only_noise] == ["admin", "mario88"]


def test_peak_detail_prefers_clean_post_and_falls_back():
    out = peak_detail(_rows(), [], {})
    assert out["top_post"]["author_handle"] == "mario"
    assert out["top_post"]["interactions"] == 5
    assert out["top_post"]["share_pct"] == round(5 / 905 * 100, 1)
    assert out["n_posts"] == 3
    only_noise = peak_detail(_rows()[:2], [], {})
    assert only_noise["top_post"]["author_handle"] == "admin"


def _seed(db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="P", org_id=db_org_id)
        s.add(p)
        s.flush()
        for i, r in enumerate(_rows()):
            s.add(Mention(project_id=p.id, sentiment=0.0, reach=r["reach"], engagement=r["engagement"],
                          likes=r["likes"], author_handle=r["author_handle"], domain=r["domain"],
                          text=r["text"], published_at=datetime(2026, 5, 1 + i, tzinfo=timezone.utc)))
        s.commit()
        return p.id


def test_sql_top_posts_parity_with_noise_filter(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    db = sessionmaker(bind=db_engine)()
    try:
        rows = _fetch_rows(db, pid, None, None, None)
        got = sql_summary(db, pid, None, None, None, DEFAULT_INDEX_CONFIG)["top_posts"]
        assert got == summarize(rows)["top_posts"]
        assert [p["author_handle"] for p in got] == ["mario"]
    finally:
        db.close()
