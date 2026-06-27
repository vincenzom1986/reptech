from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.api.analytics import _MENTION_COLUMNS, _fetch_rows
from app.models import Mention, Project


def _seed(db_engine, db_org_id):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P", org_id=db_org_id)
        s.add(p)
        s.flush()
        s.add(Mention(
            project_id=p.id, author_handle="@joe", text="love", channel="instagram",
            sentiment=1.0, reach=100, engagement=5.0,
            published_at=datetime(2026, 5, 1, tzinfo=timezone.utc),
            raw={"huge": "x" * 10000},
        ))
        s.commit()
        return p.id


def test_fetch_rows_excludes_raw_and_keeps_values(db_engine, db_org_id):
    Session = sessionmaker(bind=db_engine)
    pid = _seed(db_engine, db_org_id)
    with Session() as db:
        rows = _fetch_rows(db, pid, None, None, None)
    assert len(rows) == 1
    row = rows[0]
    assert "raw" not in row
    assert set(row.keys()) == set(_MENTION_COLUMNS)
    assert row["author_handle"] == "@joe"
    assert row["channel"] == "instagram"
    assert row["reach"] == 100
    assert row["published_at"] == "2026-05-01T00:00:00"
