from sqlalchemy.orm import sessionmaker

from app.models import IndexConfig, Project


def test_index_config_roundtrip(db_engine):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P")
        s.add(p)
        s.flush()
        cfg = IndexConfig(project_id=p.id, config={"visibility_weights": {"reach": 0.4}})
        s.add(cfg)
        s.commit()
        loaded = s.query(IndexConfig).one()
        assert loaded.project_id == p.id
        assert loaded.config["visibility_weights"]["reach"] == 0.4
