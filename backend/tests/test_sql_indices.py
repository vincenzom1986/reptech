from datetime import datetime, timezone

from sqlalchemy import event
from sqlalchemy.orm import sessionmaker

from app.models import Mention, Project
from app.metrics.aggregate import daily_visibility_components
from app.metrics.sql_summary import _summary_where
from app.metrics.sql_indices import visibility_components


def _seed(db_engine, db_org_id):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P", org_id=db_org_id); s.add(p); s.flush()
        s.add_all([
            Mention(project_id=p.id, channel="x", sentiment=1.0, reach=100, author_followers=50, shares=4,
                    published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)),
            Mention(project_id=p.id, channel="x", sentiment=-1.0, reach=50, author_followers=0, shares=0,
                    published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)),
            Mention(project_id=p.id, channel="x", sentiment=0.0, reach=None, engagement=7.0, author_followers=None, shares=2,
                    published_at=datetime(2026, 5, 2, tzinfo=timezone.utc)),
            Mention(project_id=p.id, channel="x", sentiment=None, reach=10, author_followers=10,
                    published_at=datetime(2026, 5, 3, tzinfo=timezone.utc)),
        ])
        s.commit(); return p.id


def _session(db_engine):
    return sessionmaker(bind=db_engine)()


def test_visibility_components_parity(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    db = _session(db_engine)
    from app.api.analytics import _fetch_rows
    rows = _fetch_rows(db, pid, None, None, None)
    oracle = daily_visibility_components(rows)
    got = visibility_components(db, _summary_where(pid, None, None, None))
    assert got == oracle
    db.close()


def _rep_oracle(db, pid, frm, to, ch, config):
    from app.api.analytics import _fetch_rows
    from app.metrics.indices import reputational_impact_index
    return reputational_impact_index(_fetch_rows(db, pid, frm, to, ch), config)


def test_reputational_parity_default(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    db = _session(db_engine)
    from app.metrics.indices import DEFAULT_INDEX_CONFIG
    from app.metrics.sql_indices import reputational
    conds = _summary_where(pid, None, None, None)
    assert reputational(db, conds, DEFAULT_INDEX_CONFIG) == _rep_oracle(db, pid, None, None, None, DEFAULT_INDEX_CONFIG)
    db.close()


def test_reputational_uses_compact_query_plan(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    db = _session(db_engine)
    from app.metrics.indices import DEFAULT_INDEX_CONFIG
    from app.metrics.sql_indices import reputational

    count = 0

    def before_cursor_execute(*args, **kwargs):
        nonlocal count
        count += 1

    bind = db.get_bind()
    event.listen(bind, "before_cursor_execute", before_cursor_execute)
    try:
        reputational(db, _summary_where(pid, None, None, None), DEFAULT_INDEX_CONFIG)
    finally:
        event.remove(bind, "before_cursor_execute", before_cursor_execute)
        db.close()

    assert count <= 2


def test_reputational_parity_no_authority_no_engagement(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    db = _session(db_engine)
    from app.metrics.sql_indices import reputational
    cfg = {"use_engagement_fallback": False, "authority_weighting": False}
    conds = _summary_where(pid, None, None, None)
    assert reputational(db, conds, cfg) == _rep_oracle(db, pid, None, None, None, cfg)
    db.close()


def test_reputational_no_sentiment_rows(db_engine, db_org_id):
    from sqlalchemy.orm import sessionmaker
    from app.models import Mention, Project
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="NS", org_id=db_org_id); s.add(p); s.flush()
        s.add(Mention(project_id=p.id, channel="x", sentiment=None, reach=10,
                      published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)))
        s.commit(); pid = p.id
    from app.metrics.indices import DEFAULT_INDEX_CONFIG
    from app.metrics.sql_indices import reputational
    db = _session(db_engine)
    got = reputational(db, _summary_where(pid, None, None, None), DEFAULT_INDEX_CONFIG)
    assert got == _rep_oracle(db, pid, None, None, None, DEFAULT_INDEX_CONFIG)
    assert got["fallbacks"] == ["nessuna mention con sentiment"]
    db.close()


def _full_oracle(db, pid, frm, to, ch, config):
    # replica esatta del corpo attuale di analytics_indices
    from app.api.analytics import _fetch_rows
    from app.metrics.aggregate import daily_visibility_components
    from app.metrics.indices import visibility_index, reputational_impact_index
    from app.metrics.insights import previous_window
    rows = _fetch_rows(db, pid, frm, to, ch)
    if not rows:
        return {
            "visibility": {"value": 0.0, "series": [], "weights": config["visibility_weights"],
                           "basis": "min-max giornaliero nel periodo", "delta": None},
            "reputational_impact": {"value": 0.0, "series": [], "coverage": 0.0, "fallbacks": [], "delta": None},
            "insufficient_data": True,
        }
    components = daily_visibility_components(rows)
    vis = visibility_index(components, config["visibility_weights"])
    vis["weights"] = config["visibility_weights"]; vis["basis"] = "min-max giornaliero nel periodo"
    rep = reputational_impact_index(rows, config)
    vis_delta = rep_delta = None
    days = [r["published_at"][:10] for r in rows if r.get("published_at")]
    eff_start = frm or (min(days) if days else None)
    eff_end = to or (max(days) if days else None)
    if eff_start and eff_end:
        pf, pt = previous_window(eff_start, eff_end)
        prev = _fetch_rows(db, pid, pf, pt, ch)
        if prev:
            pc = daily_visibility_components(prev)
            if pc:
                vis_delta = round(vis["value"] - visibility_index(pc, config["visibility_weights"])["value"], 1)
            rep_delta = round(rep["value"] - reputational_impact_index(prev, config)["value"], 1)
    vis["delta"] = vis_delta; rep["delta"] = rep_delta
    return {"visibility": vis, "reputational_impact": rep, "insufficient_data": len(components) < 2}


def _without_peak(result: dict) -> dict:
    # extremes ha una sola implementazione (in sql_indices) ed è verificato in test_index_peaks.py;
    # qui si confronta solo la parità SQL-vs-funzioni-pure dei valori numerici.
    return {
        **result,
        "visibility": {k: v for k, v in result["visibility"].items() if k != "extremes"},
        "reputational_impact": {k: v for k, v in result["reputational_impact"].items() if k != "extremes"},
    }


def test_sql_indices_full_parity(db_engine, db_org_id):
    from app.metrics.indices import DEFAULT_INDEX_CONFIG as C
    from app.metrics.sql_indices import sql_indices
    # dataset con finestra precedente per esercitare i delta
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="D", org_id=db_org_id); s.add(p); s.flush()
        for d in (29, 30):  # finestra precedente
            s.add(Mention(project_id=p.id, channel="x", sentiment=-1.0, reach=10, author_followers=5,
                          published_at=datetime(2026, 4, d, tzinfo=timezone.utc)))
        for d in (1, 2, 3):  # finestra corrente
            s.add(Mention(project_id=p.id, channel="x", sentiment=1.0, reach=20, author_followers=8, shares=1,
                          published_at=datetime(2026, 5, d, tzinfo=timezone.utc)))
        s.commit(); pid = p.id
    db = _session(db_engine)
    for frm, to, ch in [(None, None, None), ("2026-05-01", "2026-05-03", None), ("2026-05-01", "2026-05-03", "x"),
                        ("2030-01-01", "2030-01-02", None)]:
        # peak escluso dal confronto: ha una sola impl (sql_indices), coperto da test_index_peaks.py
        assert _without_peak(sql_indices(db, pid, frm, to, ch, C)) == _full_oracle(db, pid, frm, to, ch, C)
    db.close()


def test_sql_indices_caps_extreme_theme_sample(monkeypatch, db_engine, db_org_id):
    from app.metrics.indices import DEFAULT_INDEX_CONFIG
    from app.metrics import sql_indices as mod

    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="EXTCAP", org_id=db_org_id); s.add(p); s.flush()
        s.add_all([
            Mention(project_id=p.id, channel="x", sentiment=1.0, reach=100, author_followers=10,
                    published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)),
            Mention(project_id=p.id, channel="x", sentiment=-1.0, reach=10, author_followers=2,
                    published_at=datetime(2026, 5, 2, tzinfo=timezone.utc)),
        ])
        s.commit(); pid = p.id

    limits = []

    def fake_peak_rows(db, conds, week_start_str, week_end, limit=None):
        limits.append(limit)
        return [{"text": "tema prova", "sentiment": 0.0, "published_at": f"{week_start_str}T00:00:00"}]

    monkeypatch.setattr(mod, "_peak_week_rows", fake_peak_rows)
    db = _session(db_engine)
    try:
        mod.sql_indices(db, pid, None, None, None, DEFAULT_INDEX_CONFIG)
    finally:
        db.close()

    assert limits
    assert all(limit == 400 for limit in limits)


def test_reputational_engagement_parity_on_off(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)  # riusa il seed esistente (autori/reach/sentiment vari)
    db = _session(db_engine)
    from app.metrics.sql_indices import reputational
    conds = _summary_where(pid, None, None, None)
    for flag in (True, False):
        cfg = {"use_engagement_fallback": True, "authority_weighting": True, "engagement_weighting": flag}
        assert reputational(db, conds, cfg) == _rep_oracle(db, pid, None, None, None, cfg)
    db.close()


def test_reputational_engagement_no_interactions_falls_back_neutral(db_engine, db_org_id):
    # se nessuna mention ha interazioni, engagement_weighting ON == OFF (fattore neutro 1.0)
    from sqlalchemy.orm import sessionmaker
    from app.models import Mention, Project
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="NOINT", org_id=db_org_id); s.add(p); s.flush()
        s.add_all([
            Mention(project_id=p.id, sentiment=1.0, reach=100, published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)),
            Mention(project_id=p.id, sentiment=-1.0, reach=50, published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)),
        ]); s.commit(); pid = p.id
    from app.metrics.sql_indices import reputational
    db = _session(db_engine); conds = _summary_where(pid, None, None, None)
    on = reputational(db, conds, {"engagement_weighting": True})
    off = reputational(db, conds, {"engagement_weighting": False})
    assert on["value"] == off["value"]        # nessun dato engagement → fattore neutro
    assert on == _rep_oracle(db, pid, None, None, None, {"engagement_weighting": True})  # parità
    db.close()


def test_reputational_negative_followers_no_crash(db_engine, db_org_id):
    # alcuni export usano author_followers = -1 ("sconosciuto") → ln(1+(-1))=ln(0) crashava (pure e SQL)
    from sqlalchemy.orm import sessionmaker
    from app.models import Mention, Project
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="NEG", org_id=db_org_id); s.add(p); s.flush()
        s.add_all([
            Mention(project_id=p.id, channel="x", sentiment=1.0, reach=100, author_followers=-1,
                    published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)),
            Mention(project_id=p.id, channel="x", sentiment=-1.0, reach=50, author_followers=50,
                    published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)),
        ])
        s.commit(); pid = p.id
    from app.metrics.indices import DEFAULT_INDEX_CONFIG
    from app.metrics.sql_indices import reputational
    db = _session(db_engine)
    conds = _summary_where(pid, None, None, None)
    got = reputational(db, conds, DEFAULT_INDEX_CONFIG)          # non deve sollevare InvalidArgumentForLogarithm
    oracle = _rep_oracle(db, pid, None, None, None, DEFAULT_INDEX_CONFIG)  # pure path, non deve sollevare ValueError
    assert got == oracle                                          # parità: follower negativi trattati come 0
    db.close()
