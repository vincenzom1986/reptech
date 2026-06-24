from sqlalchemy.orm import sessionmaker

from app.models import Mention, Project


def test_post_type_column_roundtrip(db_engine):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P"); s.add(p); s.flush()
        s.add(Mention(project_id=p.id, text="ciao", post_type="reply"))
        s.commit()
        row = s.query(Mention).filter_by(project_id=p.id).one()
        assert row.post_type == "reply"
