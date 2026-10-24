from sqlalchemy.orm import sessionmaker

from app.migrations_support import backfill_bw_metrics_from_raw
from app.models import Dataset, Mention, Project


def _seed(db_engine, org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="BW", org_id=org_id)
        s.add(p)
        s.flush()
        bw = Dataset(project_id=p.id, filename="brandwatch:1:2026-09-01:2026-09-30")
        csv = Dataset(project_id=p.id, filename="export.csv")
        s.add_all([bw, csv])
        s.flush()
        s.add_all([
            Mention(project_id=p.id, dataset_id=bw.id, text="a",
                    raw={"reachEstimate": 900, "instagramFollowerCount": 300, "likes": 5, "facebookShares": 2}),
            Mention(project_id=p.id, dataset_id=csv.id, text="b", reach=None,
                    raw={"reachEstimate": 123456}),
        ])
        s.commit()
        return p.id


def test_backfill_fills_only_brandwatch_mentions(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    with db_engine.begin() as conn:
        assert backfill_bw_metrics_from_raw(conn) == 1
        assert backfill_bw_metrics_from_raw(conn) == 1  # idempotent

    S = sessionmaker(bind=db_engine)
    with S() as s:
        rows = {m.text: m for m in s.query(Mention).filter(Mention.project_id == pid)}
    bw, csv = rows["a"], rows["b"]
    assert (bw.reach, bw.author_followers, bw.likes, bw.shares, bw.comments) == (900, 300, 5, 2, None)
    assert csv.reach is None
