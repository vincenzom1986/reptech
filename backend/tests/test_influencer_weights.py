from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.api.analytics import _fetch_rows
from app.metrics.insights import top_influencers
from app.metrics.sql_summary import sql_top_influencers, sql_summary, _summary_where
from app.models import Project, Mention


def _seed(db_engine, org_id):
    # A: molti follower / poche interazioni; B: pochi follower / molte interazioni
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="IW", org_id=org_id); s.add(p); s.flush()
        s.add(Mention(project_id=p.id, author_handle="bigfollow", author_followers=1_000_000,
                      likes=0, comments=0, shares=0, text="a", channel="tw",
                      published_at=datetime(2026, 1, 7, tzinfo=timezone.utc)))
        s.add(Mention(project_id=p.id, author_handle="engaged", author_followers=100,
                      likes=5000, comments=0, shares=0, text="b", channel="tw",
                      published_at=datetime(2026, 1, 7, tzinfo=timezone.utc)))
        s.commit()
        return p.id


def test_weights_change_sql_ranking(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    with sessionmaker(bind=db_engine)() as db:
        conds = _summary_where(pid, None, None, None)
        by_follow = sql_top_influencers(db, conds, w_aud=1.0, w_res=0.0)
        by_inter = sql_top_influencers(db, conds, w_aud=0.0, w_res=1.0)
    assert by_follow[0]["author_handle"] == "bigfollow"
    assert by_inter[0]["author_handle"] == "engaged"


def test_pure_sql_parity_custom_weights(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    with sessionmaker(bind=db_engine)() as db:
        rows = _fetch_rows(db, pid, None, None, None)
        conds = _summary_where(pid, None, None, None)
        assert top_influencers(rows, w_aud=0.3, w_res=0.7) == sql_top_influencers(db, conds, w_aud=0.3, w_res=0.7)


def test_sql_summary_threads_config_weights(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    cfg_f = {"peak_sensitivity": 2.0, "influencer_weights": {"followers": 1.0, "interactions": 0.0}}
    cfg_i = {"peak_sensitivity": 2.0, "influencer_weights": {"followers": 0.0, "interactions": 1.0}}
    with sessionmaker(bind=db_engine)() as db:
        top_f = sql_summary(db, pid, None, None, None, cfg_f)["top_influencers"]
        top_i = sql_summary(db, pid, None, None, None, cfg_i)["top_influencers"]
    assert top_f[0]["author_handle"] == "bigfollow"
    assert top_i[0]["author_handle"] == "engaged"


def test_sql_summary_defaults_without_field(db_engine, db_org_id):
    # config senza influencer_weights → default 60/40 (retro-compat)
    pid = _seed(db_engine, db_org_id)
    with sessionmaker(bind=db_engine)() as db:
        got = sql_summary(db, pid, None, None, None, {"peak_sensitivity": 2.0})["top_influencers"]
        conds = _summary_where(pid, None, None, None)
        expected = sql_top_influencers(db, conds, top_n=25, w_aud=0.6, w_res=0.4)
    assert got == expected
