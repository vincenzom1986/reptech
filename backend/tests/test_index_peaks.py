from app.metrics.indices import series_extreme_date, series_peak_date, visibility_peak_driver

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


def test_series_extreme_date_absdev_tie_min():
    # media = 0; +10 e -10 stesso scarto → tie → il più basso (-10)
    s = [{"date": "2026-05-01", "value": 10.0}, {"date": "2026-05-02", "value": -10.0}, {"date": "2026-05-03", "value": 0.0}]
    assert series_extreme_date(s) == "2026-05-02"
    assert series_extreme_date([]) is None


def test_visibility_peak_driver_argmax_and_weights():
    # d1: reach normalizzato 1.0, altri 0.0 → con pesi default vince reach
    assert visibility_peak_driver(COMPS, WEIGHTS, "2026-05-01") == "reach"
    # con peso tutto su volume, su d2 (volume normalizzato 1.0) vince volume
    assert visibility_peak_driver(COMPS, {"reach": 0.0, "volume": 1.0, "audience": 0.0, "amplification": 0.0}, "2026-05-02") == "volume"
    assert visibility_peak_driver(COMPS, WEIGHTS, "2026-05-09") is None  # data assente
    assert visibility_peak_driver([], WEIGHTS, "2026-05-01") is None
