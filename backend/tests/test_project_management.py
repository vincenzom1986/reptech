from sqlalchemy.orm import sessionmaker

from app.models import (AiInsight, Dataset, IndexConfig, Mention, MentionBrand,
                        MentionTheme, MetricsDaily, Project, ProjectThemes)


def _seed_two_projects(db_engine, db_org_id):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        a = Project(name="A", org_id=db_org_id); b = Project(name="B", org_id=db_org_id); s.add_all([a, b]); s.flush()
        ds = Dataset(project_id=a.id, filename="f.csv"); s.add(ds); s.flush()
        ma = Mention(project_id=a.id, dataset_id=ds.id, text="x"); s.add(ma); s.flush()
        s.add_all([
            IndexConfig(project_id=a.id, config={}),
            AiInsight(project_id=a.id, content={}),
            ProjectThemes(project_id=a.id, themes=[]),
            # Tabelle materializzate che referenziano projects (metrics_daily via project_id
            # senza cascade; mention_theme/brand via mention_id CASCADE — ma su SQLite le FK
            # non sono applicate, quindi vanno cancellate esplicitamente dal cascade).
            MetricsDaily(project_id=a.id, day="2026-05-01", channel=None, mention_count=1,
                         pos_count=1, neu_count=0, neg_count=0, unk_count=0,
                         sent_sum=1.0, sent_cnt=1, reach_sum=0, engagement_sum=0.0,
                         interactions_sum=0.0),
            MentionBrand(project_id=a.id, mention_id=ma.id, brand_key="b"),
            MentionTheme(project_id=a.id, mention_id=ma.id, theme_id="t", tax_ref=1),
            Mention(project_id=b.id, text="y"),
        ])
        s.commit()
        return a.id, b.id


def test_delete_project_cascades_children_and_spares_others(client, db_engine, db_org_id):
    aid, bid = _seed_two_projects(db_engine, db_org_id)
    r = client.delete(f"/projects/{aid}")
    assert r.status_code == 204
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        assert s.get(Project, aid) is None
        for Model in (Mention, Dataset, IndexConfig, AiInsight, ProjectThemes,
                      MetricsDaily, MentionBrand, MentionTheme):
            assert s.query(Model).filter(Model.project_id == aid).count() == 0
        assert s.get(Project, bid) is not None
        assert s.query(Mention).filter(Mention.project_id == bid).count() == 1


def test_rename_project(client, db_engine, db_org_id):
    aid, _ = _seed_two_projects(db_engine, db_org_id)
    r = client.patch(f"/projects/{aid}", json={"name": "Nuovo Nome"})
    assert r.status_code == 200
    assert r.json()["name"] == "Nuovo Nome"


def test_rename_missing_project_404(client):
    assert client.patch("/projects/99999", json={"name": "x"}).status_code == 404


def test_delete_missing_project_404(client):
    assert client.delete("/projects/99999").status_code == 404


def test_list_datasets(client, db_engine, db_org_id):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P", org_id=db_org_id); s.add(p); s.flush()
        s.add_all([Dataset(project_id=p.id, filename="a.csv"), Dataset(project_id=p.id, filename="b.csv")])
        s.commit(); pid = p.id
    body = client.get(f"/projects/{pid}/datasets").json()
    assert {d["filename"] for d in body} == {"a.csv", "b.csv"}


def test_delete_dataset_cascades_only_its_mentions(client, db_engine, db_org_id):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P", org_id=db_org_id); s.add(p); s.flush()
        d1 = Dataset(project_id=p.id, filename="d1.csv"); d2 = Dataset(project_id=p.id, filename="d2.csv")
        s.add_all([d1, d2]); s.flush()
        s.add_all([
            Mention(project_id=p.id, dataset_id=d1.id, text="a"),
            Mention(project_id=p.id, dataset_id=d1.id, text="b"),
            Mention(project_id=p.id, dataset_id=d2.id, text="c"),
        ])
        s.commit(); pid, d1id, d2id = p.id, d1.id, d2.id
    r = client.delete(f"/projects/{pid}/datasets/{d1id}")
    assert r.status_code == 204
    with Session() as s:
        assert s.get(Dataset, d1id) is None
        assert s.query(Mention).filter(Mention.dataset_id == d1id).count() == 0
        assert s.get(Dataset, d2id) is not None
        assert s.query(Mention).filter(Mention.dataset_id == d2id).count() == 1


def test_delete_dataset_wrong_project_404(client, db_engine, db_org_id):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        a = Project(name="A", org_id=db_org_id); b = Project(name="B", org_id=db_org_id); s.add_all([a, b]); s.flush()
        d = Dataset(project_id=a.id, filename="x.csv"); s.add(d); s.commit()
        bid, did = b.id, d.id
    assert client.delete(f"/projects/{bid}/datasets/{did}").status_code == 404


def test_delete_dataset_is_recorded_in_audit_log(client, db_engine, db_org_id):
    from app.models.audit import AuditEvent
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P", org_id=db_org_id); s.add(p); s.flush()
        d = Dataset(project_id=p.id, filename="brandwatch:1:2026-09-01:2026-09-30"); s.add(d); s.flush()
        s.add_all([Mention(project_id=p.id, dataset_id=d.id, text="secret post text a"),
                   Mention(project_id=p.id, dataset_id=d.id, text="secret post text b")])
        s.commit(); pid, did = p.id, d.id
    assert client.delete(f"/projects/{pid}/datasets/{did}").status_code == 204
    with Session() as s:
        ev = s.query(AuditEvent).filter(AuditEvent.event == "dataset.delete").one()
        assert ev.outcome == "ok"
        assert ev.detail["project_id"] == pid
        assert ev.detail["dataset_id"] == did
        assert ev.detail["filename"] == "brandwatch:1:2026-09-01:2026-09-30"
        assert ev.detail["mentions"] == 2
        assert "secret post text" not in str(ev.detail)
