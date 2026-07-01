from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.main import app
from app.ai.peak_summary import _build_messages, FakePeakSummaryGenerator
from app.api.analytics import get_peak_summary_generator
from app.metrics.sql_summary import peak_context
from app.models import Project, Mention


def _seed(db_engine, org_id):
    # settimana 2026-01-05..11: 2 positive, 2 negative, 1 neutro
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="PS", org_id=org_id); s.add(p); s.flush()
        data = [("pos a", 0.8), ("pos b", 0.6), ("neg a", -0.7), ("neg b", -0.9), ("neu", 0.0)]
        for i, (t, sent) in enumerate(data):
            s.add(Mention(project_id=p.id, text=t, sentiment=sent, channel="tw",
                          published_at=datetime(2026, 1, 7, 12, i, tzinfo=timezone.utc)))
        s.commit()
        return p.id


def test_build_messages_polarity_variants():
    m = [{"text": "ciao"}]
    none = _build_messages(None, m)[0]["content"]
    neg = _build_messages(None, m, "negative")[0]["content"]
    pos = _build_messages(None, m, "positive")[0]["content"]
    assert "DI COSA PARLANO" in none
    assert "negativ" in neg.lower() and "critic" in neg.lower()
    assert "positiv" in pos.lower() and "apprezz" in pos.lower()
    assert none != neg and none != pos and neg != pos


def test_peak_context_filters_by_polarity(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    with sessionmaker(bind=db_engine)() as db:
        _, neg = peak_context(db, pid, "2026-01-05", None, None, None, polarity="negative")
        _, pos = peak_context(db, pid, "2026-01-05", None, None, None, polarity="positive")
        _, allrows = peak_context(db, pid, "2026-01-05", None, None, None)
    assert {r["text"] for r in neg} == {"neg a", "neg b"}
    assert {r["text"] for r in pos} == {"pos a", "pos b"}
    assert len(allrows) == 5


def test_peak_context_empty_polarity_returns_none(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    with sessionmaker(bind=db_engine)() as db:
        theme, rows = peak_context(db, pid, "2030-01-07", None, None, None, polarity="negative")
    assert theme is None and rows == []


def test_peak_summary_endpoint_polarity(client, db_engine, db_org_id):
    app.dependency_overrides[get_peak_summary_generator] = lambda: FakePeakSummaryGenerator()
    pid = _seed(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/analytics/peak-summary",
                   params={"week_start": "2026-01-05", "polarity": "negative"})
    assert r.status_code == 200
    assert "polarity=negative" in r.json()["summary"]     # il Fake riflette la polarità
    app.dependency_overrides.pop(get_peak_summary_generator, None)


def test_peak_summary_endpoint_rejects_bad_polarity(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/analytics/peak-summary",
                   params={"week_start": "2026-01-05", "polarity": "meh"})
    assert r.status_code == 422
