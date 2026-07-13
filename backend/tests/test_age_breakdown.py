from sqlalchemy.orm import sessionmaker
from sqlalchemy import select
from app.models import Mention, Project
from app.metrics.insights import age_breakdown
from app.metrics.sql_summary import sql_age_breakdown


def _seed(db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="P", org_id=db_org_id); s.add(p); s.flush()
        s.add_all([
            Mention(project_id=p.id, author_handle="@a", channel="TikTok",
                    estimated_age_band="18-24", age_confidence=0.55),
            Mention(project_id=p.id, author_handle="@a", channel="TikTok",
                    estimated_age_band="18-24", age_confidence=0.55),
            Mention(project_id=p.id, author_handle="@b", channel="LinkedIn",
                    estimated_age_band="35-44", age_confidence=0.45),
            Mention(project_id=p.id, author_handle="@n", channel="WEB",
                    estimated_age_band=None, age_confidence=None),  # news → non stimato
        ])
        s.commit(); return p.id


def test_age_breakdown_pure():
    rows = [
        {"estimated_age_band": "18-24", "age_confidence": 0.55},
        {"estimated_age_band": "18-24", "age_confidence": 0.55},
        {"estimated_age_band": "35-44", "age_confidence": 0.45},
        {"estimated_age_band": None, "age_confidence": None},
    ]
    b = age_breakdown(rows)
    assert b["total"] == 4 and b["known"] == 3
    assert b["items"] == [{"label": "18-24", "volume": 2}, {"label": "35-44", "volume": 1}]
    assert b["avg_confidence"] == round((0.55 + 0.55 + 0.45) / 3, 3)


def test_age_breakdown_parity_pure_vs_sql(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    db = sessionmaker(bind=db_engine)()
    conds = [Mention.project_id == pid]
    sql = sql_age_breakdown(db, conds)
    rows = [{"estimated_age_band": m.estimated_age_band, "age_confidence": m.age_confidence}
            for m in db.execute(select(Mention).where(Mention.project_id == pid)).scalars()]
    pure = age_breakdown(rows)
    assert sql == pure
    db.close()
