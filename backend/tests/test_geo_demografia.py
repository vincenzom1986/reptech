from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.api.analytics import _fetch_rows
from app.metrics.insights import (normalize_country, normalize_gender,
                                  country_breakdown, gender_breakdown)
from app.metrics.sql_summary import sql_country_breakdown, sql_gender_breakdown, _summary_where
from app.models import Project, Mention


def test_normalize_country():
    assert normalize_country(None) == "(sconosciuto)"
    assert normalize_country("") == "(sconosciuto)"
    assert normalize_country("Unknown") == "(sconosciuto)"
    assert normalize_country("unknown") == "(sconosciuto)"
    assert normalize_country("  Italy  ") == "Italy"


def test_normalize_gender():
    assert normalize_gender(None) == "(sconosciuto)"
    assert normalize_gender("") == "(sconosciuto)"
    assert normalize_gender("M") == "M"
    assert normalize_gender("male") == "M"
    assert normalize_gender("F") == "F"
    assert normalize_gender("FEMALE") == "F"
    assert normalize_gender("OTHER") == "Altro"
    assert normalize_gender("nonbinary") == "Altro"


def _dict_rows():
    return [
        {"country": "Italy", "gender": "M"},
        {"country": "Italy", "gender": "F"},
        {"country": "United States", "gender": "OTHER"},
        {"country": "Unknown", "gender": None},   # (sconosciuto) su entrambi
        {"country": None, "gender": "MALE"},       # country sconosciuto, gender M
    ]


def test_country_breakdown_pure():
    b = country_breakdown(_dict_rows())
    assert b["total"] == 5
    assert b["known"] == 3
    assert b["items"] == [{"label": "Italy", "volume": 2}, {"label": "United States", "volume": 1}]


def test_gender_breakdown_pure():
    b = gender_breakdown(_dict_rows())
    assert b["total"] == 5
    assert b["known"] == 4
    # ordinamento (-volume, label): M=2, poi tie 1 su label asc → Altro < F
    assert b["items"] == [{"label": "M", "volume": 2}, {"label": "Altro", "volume": 1}, {"label": "F", "volume": 1}]


def _seed(db_engine, org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="GD", org_id=org_id); s.add(p); s.flush()
        data = [("Italy", "M"), ("Italy", "F"), ("United States", "OTHER"), ("Unknown", None), (None, "MALE")]
        for i, (c, g) in enumerate(data):
            s.add(Mention(project_id=p.id, text="x", channel="tw", country=c, gender=g,
                          published_at=datetime(2026, 1, 7, 12, i, tzinfo=timezone.utc)))
        s.commit()
        return p.id


def test_geo_demo_parity(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    with sessionmaker(bind=db_engine)() as db:
        conds = _summary_where(pid, None, None, None)
        rows = _fetch_rows(db, pid, None, None, None)
        assert sql_country_breakdown(db, conds) == country_breakdown(rows)
        assert sql_gender_breakdown(db, conds) == gender_breakdown(rows)


def test_gender_breakdown_eligible_counts_people_only():
    rows = [
        {"channel": "twitter", "gender": "M"},       # social + known
        {"channel": "twitter", "gender": None},      # social, unknown → eligible
        {"channel": "news", "gender": None},         # web → not eligible
        {"channel": "WEB", "gender": "F"},           # web but declared → eligible (known ≤ eligible)
        {"channel": None, "gender": None},           # no channel → not eligible
    ]
    b = gender_breakdown(rows)
    assert (b["total"], b["known"], b["eligible"]) == (5, 2, 3)
    assert b["known"] <= b["eligible"] <= b["total"]


def _seed_channels(db_engine, org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="GE", org_id=org_id); s.add(p); s.flush()
        data = [("Twitter", "M"), ("instagram", None), ("news", None), ("WEB", "F"), (None, None)]
        for i, (ch, g) in enumerate(data):
            s.add(Mention(project_id=p.id, text="x", channel=ch, gender=g,
                          published_at=datetime(2026, 1, 7, 12, i, tzinfo=timezone.utc)))
        s.commit()
        return p.id


def test_gender_eligible_parity(db_engine, db_org_id):
    pid = _seed_channels(db_engine, db_org_id)
    with sessionmaker(bind=db_engine)() as db:
        conds = _summary_where(pid, None, None, None)
        rows = _fetch_rows(db, pid, None, None, None)
        pure = gender_breakdown(rows)
        assert sql_gender_breakdown(db, conds) == pure
        assert pure["eligible"] == 3


def test_pptx_gender_gate_uses_eligible():
    from app.exports.pptx import _coverage_ok
    # 2 declared out of 3 people → shown even though 2/100 of the whole dataset
    assert _coverage_ok({"known": 2, "total": 100, "eligible": 3, "items": []})
    assert not _coverage_ok({"known": 0, "total": 100, "eligible": 0, "items": []})
    assert _coverage_ok({"known": 20, "total": 100, "items": []})  # no eligible → total
