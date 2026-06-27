from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.metrics.sql_summary import sql_summary
from app.metrics.indices import DEFAULT_INDEX_CONFIG
from app.models import Mention, Project, ProjectThemes


def _seed(db_engine, db_org_id):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P", org_id=db_org_id); s.add(p); s.flush()
        s.add(ProjectThemes(project_id=p.id, themes=[
            {"id": "energia", "name": "Energia", "description": "", "keywords": ["eni"]},
        ]))
        # settimana A (volume alto, molti positivi) vs settimana B (volume basso, molti negativi)
        rows = []
        for _ in range(6):
            rows.append(Mention(project_id=p.id, channel="x", text="eni bene", sentiment=1.0,
                                published_at=datetime(2026, 5, 4, tzinfo=timezone.utc)))   # lun settimana A
        for _ in range(2):
            rows.append(Mention(project_id=p.id, channel="x", text="protesta eni", sentiment=-1.0,
                                published_at=datetime(2026, 5, 11, tzinfo=timezone.utc)))  # lun settimana B
        s.add_all(rows); s.commit()
        return p.id


def test_weekly_and_sentiment_extremes(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        out = sql_summary(s, pid, None, None, None, DEFAULT_INDEX_CONFIG)
    we = out["weekly_extremes"]
    assert we["max"]["volume"] == 6 and we["min"]["volume"] == 2
    assert we["max"]["theme"] == "Energia"  # 'eni' → tassonomia
    se = out["sentiment_extremes"]
    assert se["positive"]["count"] == 6 and se["negative"]["count"] == 2
    assert "week_start" in se["positive"] and se["positive"]["theme"] == "Energia"


def test_extremes_null_when_empty(db_engine, db_org_id):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="E", org_id=db_org_id); s.add(p); s.commit(); pid = p.id
        out = sql_summary(s, pid, None, None, None, DEFAULT_INDEX_CONFIG)
    assert out["weekly_extremes"] is None and out["sentiment_extremes"] is None
