from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.models import Mention, Project
from app.metrics.aggregate import summarize
from app.metrics.sql_summary import _summary_where, scalars_and_sentiment


def _seed(db_engine, db_org_id):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P", org_id=db_org_id)
        s.add(p); s.flush()
        s.add_all([
            # mix: componenti interazioni presenti vs solo engagement; sentiment pos/neg/neu/None
            Mention(project_id=p.id, author_handle="@joe", channel="instagram", sentiment=1.0,
                    reach=100, engagement=5.0, likes=5, comments=1, shares=2,
                    published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)),
            Mention(project_id=p.id, author_handle="@ann", channel="x", sentiment=-1.0,
                    reach=50, engagement=2.0,  # nessun componente → fallback engagement
                    published_at=datetime(2026, 5, 2, tzinfo=timezone.utc)),
            Mention(project_id=p.id, author_handle="@joe", channel="instagram", sentiment=0.0,
                    reach=10, engagement=1.0, likes=0,  # un componente (0) → ibrido = 0
                    published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)),
            Mention(project_id=p.id, author_handle="@kim", channel="x", sentiment=None,
                    reach=7, engagement=3.0,
                    published_at=datetime(2026, 5, 3, tzinfo=timezone.utc)),
        ])
        s.commit()
        return p.id


def _sessionmaker(db_engine):
    return sessionmaker(bind=db_engine)()


def test_scalars_and_sentiment_parity(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    db = _sessionmaker(db_engine)
    # oracolo: le funzioni pure sulle stesse righe
    from app.api.analytics import _fetch_rows
    rows = _fetch_rows(db, pid, None, None, None)
    oracle = summarize(rows)
    got = scalars_and_sentiment(db, _summary_where(pid, None, None, None))
    assert got["total_mentions"] == oracle["total_mentions"]
    assert got["total_reach"] == oracle["total_reach"]
    assert got["total_engagement"] == oracle["total_engagement"]
    assert got["total_interactions"] == oracle["total_interactions"]
    assert got["sentiment_breakdown"] == oracle["sentiment_breakdown"]
    db.close()


def test_channels_authors_posts_parity(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)  # riusa il _seed di Task 1
    db = _sessionmaker(db_engine)
    from app.api.analytics import _fetch_rows
    from app.metrics.aggregate import summarize
    from app.metrics.sql_summary import _summary_where, channel_breakdown, top_authors, top_posts
    rows = _fetch_rows(db, pid, None, None, None)
    oracle = summarize(rows)
    conds = _summary_where(pid, None, None, None)
    assert channel_breakdown(db, conds) == oracle["channel_breakdown"]
    cb = channel_breakdown(db, conds)
    assert cb, "atteso almeno un canale nel seed"
    for entry in cb:
        s = entry["sentiment"]
        assert set(s.keys()) == {"pos", "neu", "neg"}
        assert s["pos"] + s["neu"] + s["neg"] <= entry["volume"]  # gli 'unknown' non contano
    assert top_authors(db, conds) == oracle["top_authors"]
    assert top_posts(db, conds) == oracle["top_posts"]
    db.close()


def test_enriched_and_conversation_parity(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)  # ogni autore ha un solo canale dominante → mode non ambiguo
    db = _sessionmaker(db_engine)
    from app.api.analytics import _fetch_rows
    from app.metrics.insights import enriched_top_authors as pure_enriched, post_type_breakdown
    from app.metrics.sql_summary import _summary_where, enriched_top_authors, conversation_types
    rows = _fetch_rows(db, pid, None, None, None)
    conds = _summary_where(pid, None, None, None)
    assert enriched_top_authors(db, conds) == pure_enriched(rows)
    assert conversation_types(db, conds) == post_type_breakdown(rows)
    db.close()


def test_temporal_parity_multiweek(db_engine, db_org_id):
    from datetime import datetime, timezone
    from sqlalchemy.orm import sessionmaker
    from app.models import Mention, Project
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="T", org_id=db_org_id); s.add(p); s.flush()
        # 4 settimane, volumi diversi, sentiment misto, per esercitare rollup + peaks
        days = [
            ("2026-05-04", 1.0), ("2026-05-05", -1.0), ("2026-05-06", 0.0),   # settimana A
            ("2026-05-11", 1.0),                                             # settimana B (bassa)
            ("2026-05-18", 1.0), ("2026-05-18", 1.0), ("2026-05-19", -1.0),  # settimana C (picco)
            ("2026-05-18", None),
            ("2026-05-25", -1.0), ("2026-05-26", 0.0),                       # settimana D
        ]
        for d, sent in days:
            s.add(Mention(project_id=p.id, author_handle="@a", channel="x", sentiment=sent,
                          reach=1, engagement=1.0,
                          published_at=datetime.fromisoformat(d + "T00:00:00+00:00")))
        s.commit(); pid = p.id

    from app.api.analytics import _fetch_rows
    from app.metrics.insights import weekly_volume, sentiment_over_time, detect_peaks
    from app.metrics.aggregate import summarize
    from app.metrics.sql_summary import _summary_where, temporal
    db = Session()
    rows = _fetch_rows(db, pid, None, None, None)
    oracle_trend = summarize(rows)["trend"]
    got = temporal(db, _summary_where(pid, None, None, None), k=2.0)
    assert got["trend"] == oracle_trend
    assert got["weekly_trend"] == weekly_volume(rows)
    assert got["sentiment_over_time"] == sentiment_over_time(rows)
    assert got["peaks"] == detect_peaks(rows, k=2.0)
    db.close()


def test_temporal_does_not_run_second_peak_query(monkeypatch, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    db = _sessionmaker(db_engine)
    from app.metrics import sql_summary as mod

    def fail(*args, **kwargs):
        raise AssertionError("temporal should compute peaks from the grouped temporal query")

    monkeypatch.setattr(mod, "_peaks_from_db", fail)

    got = mod.temporal(db, mod._summary_where(pid, None, None, None), k=2.0)

    assert got["trend"]
    assert "peaks" in got
    db.close()


def _oracle_full(db, pid, frm, to, channel, config):
    from app.api.analytics import _fetch_rows
    from app.metrics.aggregate import summarize
    from app.metrics.insights import (weekly_volume, detect_peaks, sentiment_over_time,
                                       enriched_top_authors as e, post_type_breakdown,
                                       top_influencers, domain_breakdown, media_type_breakdown, country_breakdown, gender_breakdown,
                                       age_breakdown,
                                       weekly_interactions)
    from app.metrics.sql_summary import _load_taxonomy, _weekly_extremes, _sentiment_extremes, _summary_where
    rows = _fetch_rows(db, pid, frm, to, channel)
    s = summarize(rows)
    s["weekly_trend"] = weekly_volume(rows)
    s["weekly_interactions"] = weekly_interactions(rows)
    s["peaks"] = detect_peaks(rows, k=float(config.get("peak_sensitivity", 2.0)))
    s["sentiment_over_time"] = sentiment_over_time(rows)
    s["top_authors_enriched"] = e(rows)
    s["conversation_types"] = post_type_breakdown(rows)
    conds = _summary_where(pid, frm, to, channel)
    taxonomy, name_by_id = _load_taxonomy(db, pid)
    s["weekly_extremes"] = _weekly_extremes(db, conds, s["weekly_trend"], taxonomy, name_by_id)
    s["sentiment_extremes"] = _sentiment_extremes(db, conds, s["sentiment_over_time"], taxonomy, name_by_id)
    s["top_influencers"] = top_influencers(rows)
    s["domain_breakdown"] = domain_breakdown(rows)
    s["media_type_breakdown"] = media_type_breakdown(rows)
    s["country_breakdown"] = country_breakdown(rows)
    s["gender_breakdown"] = gender_breakdown(rows)
    s["age_breakdown"] = age_breakdown(rows)
    return s


def test_sql_summary_full_parity(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    db = _sessionmaker(db_engine)
    from app.metrics.sql_summary import sql_summary
    cfg = {"peak_sensitivity": 2.0}
    assert sql_summary(db, pid, None, None, None, cfg) == _oracle_full(db, pid, None, None, None, cfg)
    # con filtri
    assert sql_summary(db, pid, "2026-05-01", "2026-05-01", None, cfg) == _oracle_full(db, pid, "2026-05-01", "2026-05-01", None, cfg)
    assert sql_summary(db, pid, None, None, "x", cfg) == _oracle_full(db, pid, None, None, "x", cfg)
    # 0 righe
    assert sql_summary(db, pid, "2030-01-01", "2030-01-02", None, cfg) == _oracle_full(db, pid, "2030-01-01", "2030-01-02", None, cfg)
    db.close()


def test_peak_theme_enrichment_uses_capped_sample(monkeypatch):
    from app.metrics import sql_summary as mod

    calls = []

    def fake_load_taxonomy(db, project_id):
        return [{"id": "picco", "name": "Picco", "keywords": ["picco"]}], {"picco": "Picco"}

    def fake_peak_week_rows(db, conds, week_start, week_end, limit=None):
        calls.append(limit)
        return [{"text": "picco importante"}]

    monkeypatch.setattr(mod, "_load_taxonomy", fake_load_taxonomy)
    monkeypatch.setattr(mod, "_peak_week_rows", fake_peak_week_rows)

    peaks = [{"week_start": "2026-05-04", "week_end": "2026-05-10", "volume": 1000}]
    out = mod._enrich_peaks_with_theme(object(), 1, peaks, [])

    assert calls == [mod._THEME_SAMPLE_CAP]
    assert out[0]["top_theme"] == "Picco"


def test_sql_summary_lite_skips_audience_breakdowns(monkeypatch, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    db = _sessionmaker(db_engine)
    from app.metrics import sql_summary as mod

    def fail(*args, **kwargs):
        raise AssertionError("audience breakdown should not run in lite mode")

    for name in (
        "top_authors", "top_posts", "enriched_top_authors", "sql_top_influencers",
        "sql_domain_breakdown", "sql_media_type_breakdown",
        "sql_country_breakdown", "sql_gender_breakdown", "sql_age_breakdown",
    ):
        monkeypatch.setattr(mod, name, fail)

    out = mod.sql_summary(db, pid, None, None, None, {"peak_sensitivity": 2.0}, include_audience=False)

    assert out["total_mentions"] == 4
    assert out["top_authors"] == []
    assert out["top_posts"] == []
    assert out["top_authors_enriched"] == []
    assert out["top_influencers"] == []
    assert out["domain_breakdown"] == []
    assert out["media_type_breakdown"] == []
    assert out["country_breakdown"] == {"items": [], "known": 0, "total": 0}
    assert out["gender_breakdown"] == {"items": [], "known": 0, "total": 0, "eligible": 0}
    assert out["age_breakdown"] == {"items": [], "known": 0, "total": 0, "eligible": 0, "avg_confidence": None, "llm_count": 0}
    db.close()


def test_sql_summary_lite_skips_theme_context(monkeypatch, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    db = _sessionmaker(db_engine)
    from app.metrics import sql_summary as mod

    def fail(*args, **kwargs):
        raise AssertionError("theme context should not run in lite mode")

    monkeypatch.setattr(mod, "_enrich_peaks_with_theme", fail)
    monkeypatch.setattr(mod, "_weekly_extremes", fail)
    monkeypatch.setattr(mod, "_sentiment_extremes", fail)

    out = mod.sql_summary(db, pid, None, None, None, {"peak_sensitivity": 2.0}, include_audience=False)

    assert out["weekly_extremes"] is None or out["weekly_extremes"]["max"]["theme"] is None
    assert out["sentiment_extremes"] is None or out["sentiment_extremes"]["positive"]["theme"] is None
    db.close()
