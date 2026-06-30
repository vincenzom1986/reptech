from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.main import app
from app.models import Project, Mention
from app.api.analytics import get_peak_summary_generator
from app.ai.peak_summary import FakePeakSummaryGenerator


class BoomGenerator:
    def generate(self, **kw):
        raise RuntimeError("LLM down")


class CountingFake:
    def __init__(self):
        self.calls = 0
    def generate(self, **kw):
        self.calls += 1
        return "[fake] ok"


def _seed(db_engine, db_org_id):
    """Crea un Project nella org del fixture + mention. Ritorna il project_id."""
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="PeakP", org_id=db_org_id)
        s.add(p)
        s.flush()
        # 3 mention nella settimana 2026-01-05..2026-01-11 (lun-dom)
        for i in range(3):
            s.add(Mention(project_id=p.id, text=f"colazione buona {i}", channel="twitter",
                          published_at=datetime(2026, 1, 7, 12, i, tzinfo=timezone.utc)))
        # 1 mention fuori settimana (febbraio) e su altro canale
        s.add(Mention(project_id=p.id, text="altro tema febbraio", channel="news",
                      published_at=datetime(2026, 2, 7, 12, 0, tzinfo=timezone.utc)))
        s.commit()
        return p.id


def test_peak_summary_ok(client, db_engine, db_org_id):
    app.dependency_overrides[get_peak_summary_generator] = lambda: FakePeakSummaryGenerator()
    pid = _seed(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/analytics/peak-summary", params={"week_start": "2026-01-05"})
    assert r.status_code == 200
    body = r.json()
    assert body["week_start"] == "2026-01-05"
    # non tautologico: il Fake riporta n = mention DELLA settimana (3), non quella di febbraio
    assert "n=3" in body["summary"]
    app.dependency_overrides.pop(get_peak_summary_generator, None)


def test_peak_summary_respects_channel_filter(client, db_engine, db_org_id):
    app.dependency_overrides[get_peak_summary_generator] = lambda: FakePeakSummaryGenerator()
    pid = _seed(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/analytics/peak-summary",
                   params={"week_start": "2026-01-05", "channel": "news"})
    # nessuna mention 'news' in quella settimana → summary statico
    assert r.status_code == 200
    assert r.json()["summary"] == "Nessuna conversazione nel periodo."
    app.dependency_overrides.pop(get_peak_summary_generator, None)


def test_peak_summary_empty_week_does_not_call_generator(client, db_engine, db_org_id):
    counting = CountingFake()
    app.dependency_overrides[get_peak_summary_generator] = lambda: counting
    pid = _seed(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/analytics/peak-summary", params={"week_start": "2030-01-07"})
    assert r.status_code == 200
    assert r.json()["summary"] == "Nessuna conversazione nel periodo."
    assert counting.calls == 0  # nessuna chiamata LLM su settimana vuota
    app.dependency_overrides.pop(get_peak_summary_generator, None)


def test_peak_summary_invalid_week_start_422(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/analytics/peak-summary", params={"week_start": "not-a-date"})
    assert r.status_code == 422


def test_peak_summary_generator_error_502(client, db_engine, db_org_id):
    app.dependency_overrides[get_peak_summary_generator] = lambda: BoomGenerator()
    pid = _seed(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/analytics/peak-summary", params={"week_start": "2026-01-05"})
    assert r.status_code == 502
    app.dependency_overrides.pop(get_peak_summary_generator, None)


def test_peak_summary_cross_org_404(client, db_engine, db_org_id):
    # progetto di un'ALTRA org → 404 (choke-point _require_project)
    S = sessionmaker(bind=db_engine)
    from app.models import Organization
    with S() as s:
        other = Organization(name="Other"); s.add(other); s.flush()
        p = Project(name="X", org_id=other.id); s.add(p); s.flush()
        other_pid = p.id
        s.commit()
    r = client.get(f"/projects/{other_pid}/analytics/peak-summary", params={"week_start": "2026-01-05"})
    assert r.status_code == 404


def test_peak_context_returns_theme_and_rows(db_engine, db_org_id):
    from app.metrics.sql_summary import peak_context
    pid = _seed(db_engine, db_org_id)
    S = sessionmaker(bind=db_engine)
    with S() as s:
        theme, rows = peak_context(s, pid, "2026-01-05", None, None, None)
        assert len(rows) == 3
        empty_theme, empty_rows = peak_context(s, pid, "2030-01-07", None, None, None)
        assert empty_rows == [] and empty_theme is None
