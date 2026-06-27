from app.metrics.indices import series_peak_date, series_trough_date, visibility_peak_driver

WEIGHTS = {"reach": 0.40, "volume": 0.25, "audience": 0.20, "amplification": 0.15}

# Su 2 giorni: d1 ha reach altissimo e gli altri componenti bassi; d2 il contrario.
COMPS = [
    {"date": "2026-05-01", "reach": 100.0, "volume": 1.0, "audience": 1.0, "amplification": 1.0},
    {"date": "2026-05-02", "reach": 1.0, "volume": 100.0, "audience": 100.0, "amplification": 100.0},
]


def test_series_peak_date_max_tie_latest():
    s = [{"date": "2026-05-01", "value": 5.0}, {"date": "2026-05-03", "value": 9.0}, {"date": "2026-05-02", "value": 9.0}]
    assert series_peak_date(s) == "2026-05-03"  # tie 9.0 → data più recente
    assert series_peak_date([]) is None


def test_series_trough_date_min_tie_latest():
    s = [{"date": "2026-05-01", "value": 9.0}, {"date": "2026-05-03", "value": 2.0}, {"date": "2026-05-02", "value": 2.0}]
    assert series_trough_date(s) == "2026-05-03"  # min 2.0 → data più recente
    assert series_trough_date([]) is None


def test_visibility_peak_driver_argmax_and_weights():
    # d1: reach normalizzato 1.0, altri 0.0 → con pesi default vince reach
    assert visibility_peak_driver(COMPS, WEIGHTS, "2026-05-01") == "reach"
    # con peso tutto su volume, su d2 (volume normalizzato 1.0) vince volume
    assert visibility_peak_driver(COMPS, {"reach": 0.0, "volume": 1.0, "audience": 0.0, "amplification": 0.0}, "2026-05-02") == "volume"
    assert visibility_peak_driver(COMPS, WEIGHTS, "2026-05-09") is None  # data assente
    assert visibility_peak_driver([], WEIGHTS, "2026-05-01") is None


from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.models import Mention, Project, ProjectThemes


def _seed_two_days(db_engine, db_org_id):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P", org_id=db_org_id); s.add(p); s.flush()
        s.add(ProjectThemes(project_id=p.id, themes=[
            {"id": "energia", "name": "Energia", "description": "", "keywords": ["eni"]},
        ]))
        s.add_all([
            # d1: reach altissimo → picco Visibilità; sentiment positivo; testo che matcha 'eni'
            Mention(project_id=p.id, channel="x", text="eni sale in borsa", sentiment=0.5, reach=1000,
                    published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)),
            # d2: reach basso; sentiment molto negativo → estremo reputazionale; testo senza 'eni'
            Mention(project_id=p.id, channel="x", text="protesta", sentiment=-1.0, reach=1,
                    published_at=datetime(2026, 5, 2, tzinfo=timezone.utc)),
        ])
        s.commit()
        return p.id


def test_indices_extremes_visibility_and_reputational(client, db_engine, db_org_id):
    pid = _seed_two_days(db_engine, db_org_id)  # helper onda 4: d1 reach alto+sent +0.5 'eni', d2 reach basso+sent -1.0 'protesta'
    body = client.get(f"/projects/{pid}/analytics/indices").json()
    vex = body["visibility"]["extremes"]
    assert vex["max"]["date"] == "2026-05-01" and vex["max"]["driver"] == "reach" and vex["max"]["theme"] == "Energia"
    assert vex["min"]["date"] == "2026-05-02"
    rex = body["reputational_impact"]["extremes"]
    assert rex["min"]["driver"] == "negative"        # giorno più negativo
    assert rex["max"]["driver"] == "positive"


def test_indices_extremes_null_when_insufficient(client, db_engine, db_org_id):
    # 1 giorno solo → insufficient → extremes null su entrambi
    from sqlalchemy.orm import sessionmaker
    from datetime import datetime, timezone
    from app.models import Mention, Project
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="One", org_id=db_org_id); s.add(p); s.flush()
        s.add(Mention(project_id=p.id, channel="x", text="eni", sentiment=1.0, reach=10,
                      published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)))
        s.commit(); pid = p.id
    body = client.get(f"/projects/{pid}/analytics/indices").json()
    assert body["visibility"]["extremes"] is None and body["reputational_impact"]["extremes"] is None
