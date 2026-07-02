from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.metrics.themes import peak_detail
from app.models import Project, Mention, Organization


def _tax():
    return [{"id": "t1", "name": "Prezzo", "keywords": ["caro", "costoso"]},
            {"id": "t2", "name": "Qualità", "keywords": ["buono"]}]


def test_peak_detail_picks_top_and_subtheme():
    rows = [
        {"text": "troppo caro davvero caro", "author_handle": "a1", "url": "http://x/1",
         "likes": 10, "comments": 5, "shares": 0, "engagement": None, "sentiment": -0.9},
        {"text": "caro ma buono", "author_handle": "a2", "url": None,
         "likes": 1, "comments": 0, "shares": 0, "engagement": None, "sentiment": -0.5},
    ]
    d = peak_detail(rows, _tax(), {"t1": "Prezzo", "t2": "Qualità"})
    assert d["top_post"]["author_handle"] == "a1"
    assert d["top_post"]["url"] == "http://x/1"
    assert d["top_post"]["interactions"] == 15          # 10+5+0
    assert 0 < d["top_post"]["share_pct"] < 100          # 15 / (15+1) → ~93.8
    assert d["theme"] == "Prezzo"                        # 2 righe t1 vs 1 t2
    assert d["subtheme"] == "caro"                       # keyword più frequente


def test_peak_detail_empty_rows():
    assert peak_detail([], _tax(), {}) == {"top_post": None, "theme": None, "subtheme": None, "n_posts": 0}


# ─── Seed helpers ────────────────────────────────────────────────────────────

def _seed_mixed_week(db_engine, org_id):
    """Settimana con post positivi e negativi a interazioni diverse.
    Post negativi: @ang (30 likes + 10 comments = 40 interazioni, sentiment -0.8)
                   @bad (5 likes = 5 interazioni, sentiment -0.6)
    Post positivi: @bea (20 likes + 5 comments = 25 interazioni, sentiment 0.9)
                   @pos2 (2 likes = 2 interazioni, sentiment 0.5)
    top_post NEGATIVO = @ang (40), top_post POSITIVO = @bea (25) — distinct.
    """
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="SentPeak", org_id=org_id)
        s.add(p)
        s.flush()
        mentions = [
            Mention(project_id=p.id, text="pessimo servizio caro", author_handle="ang",
                    url="http://x/ang", likes=30, comments=10, shares=0,
                    sentiment=-0.8, channel="tw",
                    published_at=datetime(2026, 3, 2, 12, 0, tzinfo=timezone.utc)),
            Mention(project_id=p.id, text="brutto e caro", author_handle="bad",
                    url="http://x/bad", likes=5, comments=0, shares=0,
                    sentiment=-0.6, channel="tw",
                    published_at=datetime(2026, 3, 3, 12, 0, tzinfo=timezone.utc)),
            Mention(project_id=p.id, text="ottimo e buono davvero", author_handle="bea",
                    url="http://x/bea", likes=20, comments=5, shares=0,
                    sentiment=0.9, channel="tw",
                    published_at=datetime(2026, 3, 4, 12, 0, tzinfo=timezone.utc)),
            Mention(project_id=p.id, text="buono prodotto", author_handle="pos2",
                    url="http://x/pos2", likes=2, comments=0, shares=0,
                    sentiment=0.5, channel="tw",
                    published_at=datetime(2026, 3, 5, 12, 0, tzinfo=timezone.utc)),
        ]
        for m in mentions:
            s.add(m)
        s.commit()
        return p.id


def _seed_positive_only_week(db_engine, org_id):
    """Settimana con SOLO post positivi → polarity=negative → nessuna riga → top_post None."""
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="SentPeakPos", org_id=org_id)
        s.add(p)
        s.flush()
        for i in range(3):
            s.add(Mention(project_id=p.id, text=f"ottimo {i}", author_handle=f"u{i}",
                          url=f"http://x/{i}", likes=5, comments=0, shares=0,
                          sentiment=0.7, channel="tw",
                          published_at=datetime(2026, 4, 7, 12 + i, 0, tzinfo=timezone.utc)))
        s.commit()
        return p.id


# ─── Endpoint tests ──────────────────────────────────────────────────────────

def test_sentiment_peak_endpoint_negative(client, db_engine, db_org_id):
    pid = _seed_mixed_week(db_engine, db_org_id)
    # Week of 2026-03-02 (Mon)
    r = client.get(f"/projects/{pid}/analytics/sentiment-peak",
                   params={"week_start": "2026-03-02", "polarity": "negative"})
    assert r.status_code == 200
    body = r.json()
    assert body["week_start"] == "2026-03-02"
    assert body["polarity"] == "negative"
    assert body["top_post"]["author_handle"] == "ang"
    assert body["top_post"]["interactions"] == 40
    assert body["theme"] is not None
    assert body["n_posts"] >= 1
    assert "media_type" in body["top_post"]


def test_sentiment_peak_endpoint_positive_differs(client, db_engine, db_org_id):
    pid = _seed_mixed_week(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/analytics/sentiment-peak",
                   params={"week_start": "2026-03-02", "polarity": "positive"})
    assert r.status_code == 200
    assert r.json()["top_post"]["author_handle"] == "bea"   # top post POSITIVO, diverso da 'ang'


def test_sentiment_peak_bad_polarity_422(client, db_engine, db_org_id):
    pid = _seed_mixed_week(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/analytics/sentiment-peak",
                   params={"week_start": "2026-03-02", "polarity": "boh"})
    assert r.status_code == 422


def test_sentiment_peak_missing_polarity_422(client, db_engine, db_org_id):
    pid = _seed_mixed_week(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/analytics/sentiment-peak",
                   params={"week_start": "2026-03-02"})
    assert r.status_code == 422


def test_sentiment_peak_bad_week_422(client, db_engine, db_org_id):
    pid = _seed_mixed_week(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/analytics/sentiment-peak",
                   params={"week_start": "nope", "polarity": "negative"})
    assert r.status_code == 422


def test_sentiment_peak_cross_org_404(client, db_engine, db_org_id):
    """Progetto di un'altra org → 404."""
    S = sessionmaker(bind=db_engine)
    with S() as s:
        o = Organization(name="OtherOrg2")
        s.add(o)
        s.flush()
        p = Project(name="X", org_id=o.id)
        s.add(p)
        s.flush()
        other_pid = p.id
        s.commit()
    r = client.get(f"/projects/{other_pid}/analytics/sentiment-peak",
                   params={"week_start": "2026-03-02", "polarity": "negative"})
    assert r.status_code == 404


def test_sentiment_peak_empty_polarity_no_top(client, db_engine, db_org_id):
    """Settimana con SOLO post positivi → polarity=negative → nessuna riga → top_post None."""
    pid = _seed_positive_only_week(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/analytics/sentiment-peak",
                   params={"week_start": "2026-04-06", "polarity": "negative"})
    assert r.status_code == 200
    assert r.json()["top_post"] is None
