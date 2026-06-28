from datetime import datetime, timezone
from sqlalchemy.orm import sessionmaker
from app.models import Mention, Project
from app.metrics.sql_summary import sql_summary, _summary_where
from app.metrics.indices import DEFAULT_INDEX_CONFIG


def _seed(db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="P", org_id=db_org_id); s.add(p); s.flush()
        s.add_all([
            Mention(project_id=p.id, channel="x", sentiment=1.0, reach=10, spam=False, text="vero",
                    published_at=datetime(2026,5,1,tzinfo=timezone.utc)),
            Mention(project_id=p.id, channel="x", sentiment=-1.0, reach=10, spam=True, text="spammm",
                    published_at=datetime(2026,5,1,tzinfo=timezone.utc)),
            Mention(project_id=p.id, channel="x", sentiment=0.0, reach=10, spam=None, text="nullo",
                    published_at=datetime(2026,5,1,tzinfo=timezone.utc)),
        ]); s.commit(); return p.id


def test_exclude_spam_default_drops_spam_keeps_null(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    db = sessionmaker(bind=db_engine)()
    on = sql_summary(db, pid, None, None, None, DEFAULT_INDEX_CONFIG, exclude_spam=True)
    off = sql_summary(db, pid, None, None, None, DEFAULT_INDEX_CONFIG, exclude_spam=False)
    assert on["total_mentions"] == 2   # spam escluso, NULL tenuto
    assert off["total_mentions"] == 3
    db.close()
