from app.metrics import warmer


def test_warm_project_includes_brand_variant_of_themes(monkeypatch):
    """Themes filtered by a tracked brand are warmed too, so the first brand click is instant."""
    seen = []

    class Cfg:
        config = {"tracked_brands": [{"name": "ADM", "keywords": ["ADM"]}]}

    monkeypatch.setattr(warmer, "_get_or_seed_config", lambda db, pid: Cfg(), raising=False)
    monkeypatch.setattr("app.api.analytics._get_or_seed_config", lambda db, pid: Cfg(), raising=False)
    monkeypatch.setattr("app.metrics.brand_store.rebuild_brand_assignments", lambda db, pid: None)
    for name in ("_cached_overview", "_cached_summary", "_cached_indices", "_cached_momentum",
                 "_cached_theme_network", "_cached_audience", "_cached_wordcloud", "_cached_entities"):
        monkeypatch.setattr(f"app.api.analytics.{name}", lambda *a, **k: None, raising=False)
        monkeypatch.setattr(warmer, name, lambda *a, **k: None, raising=False)
    monkeypatch.setattr(warmer, "_warm_themes", lambda db, pid, config, brand=None: seen.append(brand))

    out = warmer.warm_project(db=None, project_id=1)

    assert None in seen and "ADM" in seen
    assert out["themes[ADM]"] == "ok"
