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
