from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.api.analytics import _fetch_rows
from app.metrics.insights import weekly_interactions
from app.metrics.sql_summary import sql_summary
from app.models import Project, Mention


def _seed(db_engine, org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="WI", org_id=org_id); s.add(p); s.flush()
        s.add(Mention(project_id=p.id, text="a", channel="tw", likes=5, comments=2, shares=1,
                      published_at=datetime(2026, 5, 4, tzinfo=timezone.utc)))   # 05-04 → 8
        s.add(Mention(project_id=p.id, text="b", channel="tw", likes=3, comments=0, shares=0,
                      published_at=datetime(2026, 5, 6, tzinfo=timezone.utc)))   # 05-04 → 3
        s.add(Mention(project_id=p.id, text="c", channel="tw", likes=10, comments=0, shares=0,
                      published_at=datetime(2026, 5, 11, tzinfo=timezone.utc)))  # 05-11 → 10
        s.commit()
        return p.id


def test_weekly_interactions_parity(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    with sessionmaker(bind=db_engine)() as db:
        got = sql_summary(db, pid, None, None, None, {"peak_sensitivity": 2.0})["weekly_interactions"]
        rows = _fetch_rows(db, pid, None, None, None)
        expected = weekly_interactions(rows)
    assert got == expected
    assert got == [{"week_start": "2026-05-04", "interactions": 11},
                   {"week_start": "2026-05-11", "interactions": 10}]
