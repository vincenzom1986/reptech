from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.models import Mention, Project
from app.metrics.aggregate import daily_visibility_components
from app.metrics.sql_summary import _summary_where
from app.metrics.sql_indices import visibility_components


def _seed(db_engine):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P"); s.add(p); s.flush()
        s.add_all([
            Mention(project_id=p.id, channel="x", sentiment=1.0, reach=100, author_followers=50, shares=4,
                    published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)),
            Mention(project_id=p.id, channel="x", sentiment=-1.0, reach=50, author_followers=0, shares=0,
                    published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)),
            Mention(project_id=p.id, channel="x", sentiment=0.0, reach=None, engagement=7.0, author_followers=None, shares=2,
                    published_at=datetime(2026, 5, 2, tzinfo=timezone.utc)),
            Mention(project_id=p.id, channel="x", sentiment=None, reach=10, author_followers=10,
                    published_at=datetime(2026, 5, 3, tzinfo=timezone.utc)),
        ])
        s.commit(); return p.id


def _session(db_engine):
    return sessionmaker(bind=db_engine)()


def test_visibility_components_parity(db_engine):
    pid = _seed(db_engine)
    db = _session(db_engine)
    from app.api.analytics import _fetch_rows
    rows = _fetch_rows(db, pid, None, None, None)
    oracle = daily_visibility_components(rows)
    got = visibility_components(db, _summary_where(pid, None, None, None))
    assert got == oracle
    db.close()


def _rep_oracle(db, pid, frm, to, ch, config):
    from app.api.analytics import _fetch_rows
    from app.metrics.indices import reputational_impact_index
    return reputational_impact_index(_fetch_rows(db, pid, frm, to, ch), config)


def test_reputational_parity_default(db_engine):
    pid = _seed(db_engine)
    db = _session(db_engine)
    from app.metrics.indices import DEFAULT_INDEX_CONFIG
    from app.metrics.sql_indices import reputational
    conds = _summary_where(pid, None, None, None)
    assert reputational(db, conds, DEFAULT_INDEX_CONFIG) == _rep_oracle(db, pid, None, None, None, DEFAULT_INDEX_CONFIG)
    db.close()


def test_reputational_parity_no_authority_no_engagement(db_engine):
    pid = _seed(db_engine)
    db = _session(db_engine)
    from app.metrics.sql_indices import reputational
    cfg = {"use_engagement_fallback": False, "authority_weighting": False}
    conds = _summary_where(pid, None, None, None)
    assert reputational(db, conds, cfg) == _rep_oracle(db, pid, None, None, None, cfg)
    db.close()


def test_reputational_no_sentiment_rows(db_engine):
    from sqlalchemy.orm import sessionmaker
    from app.models import Mention, Project
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="NS"); s.add(p); s.flush()
        s.add(Mention(project_id=p.id, channel="x", sentiment=None, reach=10,
                      published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)))
        s.commit(); pid = p.id
    from app.metrics.indices import DEFAULT_INDEX_CONFIG
    from app.metrics.sql_indices import reputational
    db = _session(db_engine)
    got = reputational(db, _summary_where(pid, None, None, None), DEFAULT_INDEX_CONFIG)
    assert got == _rep_oracle(db, pid, None, None, None, DEFAULT_INDEX_CONFIG)
    assert got["fallbacks"] == ["nessuna mention con sentiment"]
    db.close()
