from datetime import datetime, timezone
from sqlalchemy.orm import sessionmaker
from app.models import Mention, Project
from app.metrics.sql_summary import sql_summary
from app.metrics.indices import DEFAULT_INDEX_CONFIG


def _seed(db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="P", org_id=db_org_id); s.add(p); s.flush()
        s.add_all([
            Mention(project_id=p.id, channel="x", sentiment=1.0, is_duplicate=False, text="vero", published_at=datetime(2026,5,1,tzinfo=timezone.utc)),
            Mention(project_id=p.id, channel="x", sentiment=1.0, is_duplicate=True, text="promo", published_at=datetime(2026,5,1,tzinfo=timezone.utc)),
            Mention(project_id=p.id, channel="x", sentiment=0.0, is_duplicate=None, text="nullo", published_at=datetime(2026,5,1,tzinfo=timezone.utc)),
        ]); s.commit(); return p.id


def test_exclude_duplicates_default_drops_dup_keeps_null(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    db = sessionmaker(bind=db_engine)()
    on = sql_summary(db, pid, None, None, None, DEFAULT_INDEX_CONFIG, exclude_duplicates=True)
    off = sql_summary(db, pid, None, None, None, DEFAULT_INDEX_CONFIG, exclude_duplicates=False)
    assert on["total_mentions"] == 2   # duplicato escluso, NULL tenuto
    assert off["total_mentions"] == 3
    db.close()
