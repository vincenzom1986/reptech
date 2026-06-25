from sqlalchemy.orm import sessionmaker

from app.models import AiInsight, Dataset, IndexConfig, Mention, Project, ProjectThemes


def _seed_two_projects(db_engine):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        a = Project(name="A"); b = Project(name="B"); s.add_all([a, b]); s.flush()
        ds = Dataset(project_id=a.id, filename="f.csv"); s.add(ds); s.flush()
        s.add_all([
            Mention(project_id=a.id, dataset_id=ds.id, text="x"),
            IndexConfig(project_id=a.id, config={}),
            AiInsight(project_id=a.id, content={}),
            ProjectThemes(project_id=a.id, themes=[]),
            Mention(project_id=b.id, text="y"),
        ])
        s.commit()
        return a.id, b.id


def test_delete_project_cascades_children_and_spares_others(client, db_engine):
    aid, bid = _seed_two_projects(db_engine)
    r = client.delete(f"/projects/{aid}")
    assert r.status_code == 204
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        assert s.get(Project, aid) is None
        for Model in (Mention, Dataset, IndexConfig, AiInsight, ProjectThemes):
            assert s.query(Model).filter(Model.project_id == aid).count() == 0
        assert s.get(Project, bid) is not None
        assert s.query(Mention).filter(Mention.project_id == bid).count() == 1


def test_rename_project(client, db_engine):
    aid, _ = _seed_two_projects(db_engine)
    r = client.patch(f"/projects/{aid}", json={"name": "Nuovo Nome"})
    assert r.status_code == 200
    assert r.json()["name"] == "Nuovo Nome"


def test_rename_missing_project_404(client):
    assert client.patch("/projects/99999", json={"name": "x"}).status_code == 404


def test_delete_missing_project_404(client):
    assert client.delete("/projects/99999").status_code == 404
