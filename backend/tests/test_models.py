from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.models import Project, Dataset, Mention


def test_can_persist_project_dataset_and_mention(db_engine, db_org_id):
    Session = sessionmaker(bind=db_engine)
    with Session() as session:
        project = Project(name="Brand X Q2", org_id=db_org_id)
        session.add(project)
        session.flush()

        dataset = Dataset(project_id=project.id, filename="export.csv", rows_total=1, rows_ok=1)
        session.add(dataset)
        session.flush()

        mention = Mention(
            project_id=project.id,
            dataset_id=dataset.id,
            channel="instagram",
            text="great product",
            sentiment=1.0,
            likes=10,
            published_at=datetime(2026, 5, 1, tzinfo=timezone.utc),
            raw={"Author": "@joe"},
        )
        session.add(mention)
        session.commit()

        loaded = session.query(Mention).one()
        assert loaded.project_id == project.id
        assert loaded.channel == "instagram"
        assert loaded.sentiment == 1.0
        assert loaded.raw == {"Author": "@joe"}
        assert dataset.status == "done"
