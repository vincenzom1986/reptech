from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.metrics.aggregate import daily_visibility_components
from app.metrics.indices import (
    DEFAULT_INDEX_CONFIG,
    REACH_COVERAGE_MIN,
    effective_visibility_weights,
    visibility_index,
    visibility_peak_driver,
)
from app.models import Mention, Project

W = DEFAULT_INDEX_CONFIG["visibility_weights"]


def _comps(reach_n_day1: int, reach_n_day2: int) -> list[dict]:
    return [
        {"date": "2026-05-01", "reach": 500.0 * reach_n_day1, "volume": 10, "audience": 100.0,
         "amplification": 2.0, "reach_n": reach_n_day1},
        {"date": "2026-05-02", "reach": 0.0, "volume": 30, "audience": 900.0,
         "amplification": 9.0, "reach_n": reach_n_day2},
    ]


def _legacy(comps: list[dict]) -> list[dict]:
    return [{k: v for k, v in d.items() if k != "reach_n"} for d in comps]


def test_threshold_is_coverage_panel_threshold():
    assert REACH_COVERAGE_MIN == 0.15


def test_low_reach_coverage_redistributes_weight_proportionally():
    comps = _comps(1, 0)  # 1 riga con reach su 40 = 2,5%
    eff, info = effective_visibility_weights(comps, W)
    assert info == {"reach_coverage": 0.025, "reach_weight_redistributed": True}
    assert eff["reach"] == 0.0
    assert abs(sum(eff[k] for k in ("reach", "volume", "audience", "amplification")) - 1.0) < 1e-9
    # proporzionale: il rapporto tra gli altri pesi resta quello configurato
    assert abs(eff["volume"] / eff["audience"] - W["volume"] / W["audience"]) < 1e-9
    assert abs(eff["volume"] - W["volume"] / (1 - W["reach"])) < 1e-9


def test_low_coverage_index_uses_effective_weights_and_reports_adjustment():
    comps = _comps(1, 0)
    eff, _ = effective_visibility_weights(comps, W)
    out = visibility_index(comps, W)
    expected = visibility_index(_legacy(comps), eff)
    assert out["value"] == expected["value"]
    assert out["series"] == expected["series"]
    adj = out["adjustment"]
    assert adj["reach_coverage"] == 0.025
    assert adj["reach_weight_redistributed"] is True
    assert adj["effective_weights"]["reach"] == 0.0


def test_enough_coverage_keeps_values_identical_to_configured_weights():
    comps = _comps(6, 2)  # 8 su 40 = 20% ≥ 15%
    out = visibility_index(comps, W)
    legacy = visibility_index(_legacy(comps), W)
    assert out["value"] == legacy["value"]
    assert out["series"] == legacy["series"]
    assert out["adjustment"] == {"reach_coverage": 0.2, "reach_weight_redistributed": False,
                                 "effective_weights": {k: round(v, 4) for k, v in W.items()}}


def test_exactly_at_threshold_is_not_redistributed():
    comps = _comps(6, 0)  # 6 su 40 = 15%
    _, info = effective_visibility_weights(comps, W)
    assert info["reach_weight_redistributed"] is False


def test_components_without_reach_n_are_byte_identical_to_today():
    comps = _legacy(_comps(1, 0))
    out = visibility_index(comps, W)
    assert "adjustment" not in out
    assert effective_visibility_weights(comps, W) == (W, None)


def test_nothing_to_redistribute_when_other_weights_are_zero():
    only_reach = {"reach": 1.0, "volume": 0.0, "audience": 0.0, "amplification": 0.0}
    eff, info = effective_visibility_weights(_comps(0, 0), only_reach)
    assert eff == only_reach
    assert info["reach_weight_redistributed"] is False


def test_empty_volume_gives_zero_coverage_without_crashing():
    comps = [{"date": "2026-05-01", "reach": 0.0, "volume": 0, "audience": 0.0,
              "amplification": 0.0, "reach_n": 0}]
    _, info = effective_visibility_weights(comps, W)
    assert info["reach_coverage"] == 0.0


def test_peak_driver_never_blames_reach_once_redistributed():
    comps = _comps(1, 0)
    assert visibility_peak_driver(comps, W, "2026-05-01") != "reach"


def test_daily_components_count_rows_with_positive_reach():
    rows = [
        {"published_at": "2026-05-01T10:00:00", "reach": 100},
        {"published_at": "2026-05-01T11:00:00", "reach": 0},
        {"published_at": "2026-05-01T12:00:00", "reach": None},
        {"published_at": "2026-05-02T09:00:00", "reach": -3},
        {"published_at": None, "reach": 50},
    ]
    comps = daily_visibility_components(rows)
    assert [(d["date"], d["reach_n"]) for d in comps] == [("2026-05-01", 1), ("2026-05-02", 0)]


def _seed_low_reach(db_engine, db_org_id) -> int:
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P", org_id=db_org_id)
        s.add(p)
        s.flush()
        rows = [Mention(project_id=p.id, sentiment=0.5, reach=1000, author_followers=10, shares=1,
                        published_at=datetime(2026, 5, 1, tzinfo=timezone.utc))]
        for day in (1, 2, 3):
            for i in range(10):
                rows.append(Mention(project_id=p.id, sentiment=0.1, reach=None if i % 2 else 0,
                                    author_followers=day * 10 + i, shares=i,
                                    published_at=datetime(2026, 5, day, tzinfo=timezone.utc)))
        s.add_all(rows)
        s.commit()
        return p.id


def test_sql_components_reach_n_parity(db_engine, db_org_id):
    from app.api.analytics import _fetch_rows
    from app.metrics.sql_indices import visibility_components
    from app.metrics.sql_summary import _summary_where

    pid = _seed_low_reach(db_engine, db_org_id)
    db = sessionmaker(bind=db_engine)()
    oracle = daily_visibility_components(_fetch_rows(db, pid, None, None, None))
    got = visibility_components(db, _summary_where(pid, None, None, None))
    assert got == oracle
    assert sum(d["reach_n"] for d in got) == 1
    db.close()


def test_indices_endpoint_exposes_redistribution(client, db_engine, db_org_id):
    pid = _seed_low_reach(db_engine, db_org_id)
    vis = client.get(f"/projects/{pid}/analytics/indices").json()["visibility"]
    assert vis["weights"] == W  # i pesi configurati restano quelli mostrati in impostazioni
    assert vis["adjustment"]["reach_weight_redistributed"] is True
    assert vis["adjustment"]["reach_coverage"] == round(1 / 31, 4)
    assert vis["adjustment"]["effective_weights"]["reach"] == 0.0
