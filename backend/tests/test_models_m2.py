from sqlalchemy.orm import sessionmaker

from app.models import Dataset, MappingTemplate, Project


def test_mapping_template_roundtrip(db_engine, db_org_id):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        tpl = MappingTemplate(
            org_id=db_org_id,
            fingerprint="abc123",
            source_tool="Brandwatch",
            mapping={"Author": "author_handle"},
            sample_headers=["author", "message"],
        )
        s.add(tpl)
        s.commit()
        loaded = s.query(MappingTemplate).one()
        assert loaded.fingerprint == "abc123"
        assert loaded.mapping == {"Author": "author_handle"}
        assert loaded.times_used == 0


def test_dataset_has_m2_fields(db_engine, db_org_id):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        project = Project(name="P", org_id=db_org_id)
        s.add(project)
        s.flush()
        ds = Dataset(
            project_id=project.id,
            filename="a.csv",
            status="preview",
            upload_id="u1",
            fingerprint="fp",
            mapping={"A": "text"},
            warnings=["w"],
            file_format="csv",
            encoding="utf-8",
            delimiter=",",
            granularity="mention",
            staging_path="/tmp/u1/a.csv",
        )
        s.add(ds)
        s.commit()
        loaded = s.query(Dataset).one()
        assert loaded.status == "preview"
        assert loaded.upload_id == "u1"
        assert loaded.granularity == "mention"
