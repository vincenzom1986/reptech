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
        {"estimated_age_band": "18-24", "age_confidence": 0.55, "channel": "TikTok"},
        {"estimated_age_band": "18-24", "age_confidence": 0.55, "channel": "TikTok"},
        {"estimated_age_band": "35-44", "age_confidence": 0.45, "channel": "LinkedIn"},
        {"estimated_age_band": None, "age_confidence": None, "channel": "WEB"},      # web, no età → NON eligible
        {"estimated_age_band": None, "age_confidence": None, "channel": "Twitter"},  # social senza età → eligible
    ]
    b = age_breakdown(rows)
    assert b["total"] == 5 and b["known"] == 3
    # eligible = 3 social+età + 1 social-senza-età; la riga WEB (non persona) è esclusa.
    assert b["eligible"] == 4
    assert b["items"] == [{"label": "18-24", "volume": 2}, {"label": "35-44", "volume": 1}]
    assert b["avg_confidence"] == round((0.55 + 0.55 + 0.45) / 3, 3)


def test_age_breakdown_parity_pure_vs_sql(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    db = sessionmaker(bind=db_engine)()
    conds = [Mention.project_id == pid]
    sql = sql_age_breakdown(db, conds)
    rows = [{"estimated_age_band": m.estimated_age_band, "age_confidence": m.age_confidence,
             "channel": m.channel}
            for m in db.execute(select(Mention).where(Mention.project_id == pid)).scalars()]
    pure = age_breakdown(rows)
    assert sql == pure
    # eligible = 3 social (2 TikTok + 1 LinkedIn); la riga WEB è esclusa.
    assert sql["eligible"] == 3 and sql["total"] == 4
    db.close()


def test_age_breakdown_llm_count_parity(db_engine, db_org_id):
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy import select
    from app.models import Mention, Project
    from app.metrics.insights import age_breakdown
    from app.metrics.sql_summary import sql_age_breakdown
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="P", org_id=db_org_id); s.add(p); s.flush(); pid = p.id
        s.add_all([
            Mention(project_id=pid, author_handle="@a", channel="TikTok",
                    estimated_age_band="18-24", age_confidence=0.9, age_source="llm"),
            Mention(project_id=pid, author_handle="@b", channel="LinkedIn",
                    estimated_age_band="35-44", age_confidence=0.45, age_source="heuristic"),
        ])
        s.commit()
    db = S()
    sql = sql_age_breakdown(db, [Mention.project_id == pid])
    rows = [{"estimated_age_band": m.estimated_age_band, "age_confidence": m.age_confidence,
             "age_source": m.age_source, "channel": m.channel}
            for m in db.execute(select(Mention).where(Mention.project_id == pid)).scalars()]
    pure = age_breakdown(rows)
    assert sql["llm_count"] == 1 and pure["llm_count"] == 1
    assert sql == pure
    db.close()
