from sqlalchemy.orm import sessionmaker

from app.models import AiInsight, Project


def test_ai_insight_roundtrip(db_engine, db_org_id):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P", org_id=db_org_id)
        s.add(p)
        s.flush()
        s.add(AiInsight(project_id=p.id, filters={"channel": "x"}, content={"summary": "s"}))
        s.commit()
        loaded = s.query(AiInsight).one()
        assert loaded.project_id == p.id
        assert loaded.content["summary"] == "s"
        assert loaded.filters["channel"] == "x"
