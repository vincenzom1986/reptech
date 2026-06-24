from sqlalchemy.orm import sessionmaker

from app.models import Project, ProjectThemes


def test_project_themes_roundtrip(db_engine):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P"); s.add(p); s.flush()
        s.add(ProjectThemes(
            project_id=p.id,
            themes=[{"id": "a", "name": "A", "description": "", "keywords": ["x"]}],
            sample_size=3, model="m",
        ))
        s.commit()
        row = s.query(ProjectThemes).filter_by(project_id=p.id).one()
        assert row.themes[0]["name"] == "A"
        assert row.sample_size == 3
