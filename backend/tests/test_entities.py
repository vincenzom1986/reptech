from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.metrics.insights import entity_breakdown
from app.models import Project, Mention, Organization


def _row(text, sent=None):
    return {"text": text, "sentiment": sent}


def test_entity_breakdown_extracts_normalizes_counts():
    rows = [
        _row("Buona #Colazione con @BarMario", 0.9),
        _row("altra #colazione @barmario", 0.5),          # lowercase dup → stessa entità
        _row("#colazione ma cara", -0.9),
        _row("solo testo senza entità", 0.1),
    ]
    r = entity_breakdown(rows, top_n=25, min_volume=1)
    hh = {h["entity"]: h for h in r["hashtags"]}
    mm = {m["entity"]: m for m in r["mentions"]}
    assert hh["#colazione"]["volume"] == 3                 # 3 post distinti
    assert hh["#colazione"]["sentiment"] == {"pos": 2, "neu": 0, "neg": 1}
    assert mm["@barmario"]["volume"] == 2                  # @BarMario==@barmario
    assert "#colazione" not in mm and "@barmario" not in hh  # separati


def test_entity_breakdown_distinct_post_and_min_volume():
    rows = [_row("#x #x #x tanti", 0.0), _row("#y una volta", 0.0)]  # #x ripetuto in 1 post → volume 1
    r = entity_breakdown(rows, top_n=25, min_volume=2)
    ents = {h["entity"] for h in r["hashtags"]}
    assert ents == set()                                   # #x volume 1, #y volume 1 → sotto min_volume 2
    r2 = entity_breakdown(rows, top_n=25, min_volume=1)
    assert {h["entity"]: h["volume"] for h in r2["hashtags"]} == {"#x": 1, "#y": 1}


def test_entity_breakdown_null_sentiment_excluded_from_buckets():
    rows = [_row("#z", None), _row("#z", 0.9)]
    r = entity_breakdown(rows, min_volume=1)
    z = {h["entity"]: h for h in r["hashtags"]}["#z"]
    assert z["volume"] == 2 and z["sentiment"] == {"pos": 1, "neu": 0, "neg": 0}   # NULL non nei bucket


# ─── Seed helper ─────────────────────────────────────────────────────────────

def _seed(db_engine, org_id):
    """Progetto con ≥2 post che citano lo stesso hashtag #Promo (supera min_volume=2 di default)
    + una @menzione, sentiment vari."""
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="Entities", org_id=org_id)
        s.add(p)
        s.flush()
        mentions = [
            Mention(project_id=p.id, text="Grande #Promo su tutto @brand", author_handle="u1",
                    sentiment=0.8, channel="tw",
                    published_at=datetime(2026, 1, 5, 12, 0, tzinfo=timezone.utc)),
            Mention(project_id=p.id, text="ancora #promo, occasione @Brand", author_handle="u2",
                    sentiment=-0.6, channel="tw",
                    published_at=datetime(2026, 1, 6, 12, 0, tzinfo=timezone.utc)),
            Mention(project_id=p.id, text="nessuna entità qui", author_handle="u3",
                    sentiment=0.0, channel="tw",
                    published_at=datetime(2026, 1, 7, 12, 0, tzinfo=timezone.utc)),
        ]
        for m in mentions:
            s.add(m)
        s.commit()
        return p.id


# ─── Endpoint tests ──────────────────────────────────────────────────────────

def test_entities_endpoint(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/analytics/entities", params={"exclude_spam": "false"})
    assert r.status_code == 200
    body = r.json()
    assert "hashtags" in body and "mentions" in body
    assert any(h["entity"] == "#promo" for h in body["hashtags"])
    assert any(m["entity"] == "@brand" for m in body["mentions"])


def test_entities_endpoint_fetches_only_needed_columns(client, monkeypatch):
    from app.api import analytics

    pid = client.post("/projects", json={"name": "P"}).json()["id"]
    captured = {}

    def fake_fetch_rows(db, project_id, frm, to, channel, exclude_spam=True,
                        exclude_duplicates=True, columns=(), ids=None):
        captured["columns"] = columns
        return [{"text": "#promo @brand", "sentiment": 1.0}]

    monkeypatch.setattr(analytics, "_fetch_rows", fake_fetch_rows)

    body = client.get(f"/projects/{pid}/analytics/entities").json()

    assert captured["columns"] == ("text", "sentiment")
    assert "hashtags" in body


def test_entities_cross_org_404(client, db_engine, db_org_id):
    """Progetto di un'altra org → 404."""
    S = sessionmaker(bind=db_engine)
    with S() as s:
        o = Organization(name="OtherOrgEntities")
        s.add(o)
        s.flush()
        p = Project(name="X", org_id=o.id)
        s.add(p)
        s.flush()
        other_pid = p.id
        s.commit()
    r = client.get(f"/projects/{other_pid}/analytics/entities")
    assert r.status_code == 404
