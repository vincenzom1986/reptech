from datetime import datetime, timezone
from sqlalchemy.orm import sessionmaker
from app.models import Mention, Project
from app.metrics.sql_summary import sql_summary
from app.metrics.insights import top_influencers, domain_breakdown, media_type_breakdown
from app.metrics.indices import DEFAULT_INDEX_CONFIG
from app.api.analytics import _fetch_rows


def _seed(db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="P", org_id=db_org_id); s.add(p); s.flush()
        s.add_all([
            Mention(project_id=p.id, author_handle="a", sentiment=1.0, influencer_score=80, domain="x.com", media_type="post", reach=1, published_at=datetime(2026,5,1,tzinfo=timezone.utc)),
            Mention(project_id=p.id, author_handle="a", sentiment=-1.0, influencer_score=60, domain="x.com", media_type="post", reach=1, published_at=datetime(2026,5,1,tzinfo=timezone.utc)),
            Mention(project_id=p.id, author_handle="b", sentiment=0.0, influencer_score=90, domain="y.com", media_type="news", reach=1, published_at=datetime(2026,5,1,tzinfo=timezone.utc)),
            Mention(project_id=p.id, author_handle="c", sentiment=0.0, influencer_score=None, domain=None, media_type=None, reach=1, published_at=datetime(2026,5,1,tzinfo=timezone.utc)),
            # valori paddati: devono collassare con 'x.com' / 'news' (strip PRIMA del group → parità)
            Mention(project_id=p.id, author_handle="d", sentiment=0.0, influencer_score=70, domain=" x.com ", media_type="\tnews\t", reach=1, published_at=datetime(2026,5,1,tzinfo=timezone.utc)),
            # score valorizzato + sentiment=None: "unknown" NON deve contare in pos/neg/neu (parità con SQL)
            Mention(project_id=p.id, author_handle="e", sentiment=None, influencer_score=55, domain="z.com", media_type="post", reach=1, published_at=datetime(2026,5,1,tzinfo=timezone.utc)),
        ]); s.commit(); return p.id


def test_summary_enrichment_parity(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    db = sessionmaker(bind=db_engine)()
    rows = _fetch_rows(db, pid, None, None, None)
    got = sql_summary(db, pid, None, None, None, DEFAULT_INDEX_CONFIG)
    assert got["top_influencers"] == top_influencers(rows)
    assert got["domain_breakdown"] == domain_breakdown(rows)
    assert got["media_type_breakdown"] == media_type_breakdown(rows)
    db.close()
