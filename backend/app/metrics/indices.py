from __future__ import annotations

from math import log1p

from app.metrics.aggregate import interactions

DEFAULT_INDEX_CONFIG: dict = {
    "visibility_weights": {"reach": 0.40, "volume": 0.25, "audience": 0.20, "amplification": 0.15},
    "use_engagement_fallback": True,
    "authority_weighting": True,
    "engagement_weighting": True,
    "peak_sensitivity": 2.0,
    "weak_signal": {"max_share": 0.05, "growth_threshold": 50, "neg_threshold": -0.4, "focus": "emergent"},
    "influencer_weights": {"followers": 0.6, "interactions": 0.4},
    "tracked_brands": [],
    "own_accounts": [],   # account del cliente (normalizzati): distinguono le risposte del brand
}

_VIS_COMPONENTS = ("reach", "volume", "audience", "amplification")
# Same threshold as the frontend CoveragePanel: below it a field is not representative.
REACH_COVERAGE_MIN = 0.15


def normalize_series(values: list[float]) -> list[float]:
    logs = [log1p(v) if v and v > 0 else 0.0 for v in values]
    lo, hi = min(logs), max(logs)
    if hi == lo:
        return [1.0 if x > 0 else 0.0 for x in logs]
    return [(x - lo) / (hi - lo) for x in logs]


def authority(followers: float | None, max_log_followers: float, enabled: bool) -> float:
    if not enabled or max_log_followers <= 0:
        return 1.0
    value = 0.5 + (log1p(max(0.0, followers or 0.0)) / max_log_followers)
    return max(0.5, min(1.5, value))


def engagement_factor(inter: float, max_log_inter: float, enabled: bool) -> float:
    if not enabled or max_log_inter <= 0:
        return 1.0
    return log1p(max(0.0, inter)) / max_log_inter


def effective_visibility_weights(daily_components: list[dict], weights: dict) -> tuple[dict, dict | None]:
    """Weights actually used: when few rows carry reach, its weight moves proportionally
    to the other components. Components without `reach_n` keep the configured weights."""
    if not daily_components or any("reach_n" not in d for d in daily_components):
        return weights, None
    total = sum(int(d.get("volume") or 0) for d in daily_components)
    with_reach = sum(int(d.get("reach_n") or 0) for d in daily_components)
    coverage = round(with_reach / total, 4) if total else 0.0
    reach_w = float(weights.get("reach", 0.0))
    other_sum = sum(float(weights.get(k, 0.0)) for k in _VIS_COMPONENTS if k != "reach")
    redistribute = coverage < REACH_COVERAGE_MIN and reach_w > 0 and other_sum > 0
    info = {"reach_coverage": coverage, "reach_weight_redistributed": redistribute}
    if not redistribute:
        return weights, info
    scale = 1.0 + reach_w / other_sum
    eff = {**weights, "reach": 0.0}
    for k in _VIS_COMPONENTS:
        if k != "reach":
            eff[k] = float(weights.get(k, 0.0)) * scale
    return eff, info


def visibility_index(daily_components: list[dict], weights: dict) -> dict:
    if not daily_components:
        return {"value": 0.0, "series": []}
    eff, info = effective_visibility_weights(daily_components, weights)
    normalized = {
        key: normalize_series([float(d.get(key) or 0.0) for d in daily_components])
        for key in _VIS_COMPONENTS
    }
    series = []
    for i, day in enumerate(daily_components):
        score = 100.0 * sum(float(eff.get(k, 0.0)) * normalized[k][i] for k in _VIS_COMPONENTS)
        series.append({"date": day["date"], "value": round(score, 2)})
    value = round(sum(s["value"] for s in series) / len(series), 2)
    out = {"value": value, "series": series}
    if info is not None:
        out["adjustment"] = {**info, "effective_weights": {k: round(float(eff.get(k, 0.0)), 4) for k in _VIS_COMPONENTS}}
    return out


def reputational_impact_index(mentions: list[dict], config: dict) -> dict:
    use_engagement = config.get("use_engagement_fallback", True)
    authority_on = config.get("authority_weighting", True)
    engagement_on = config.get("engagement_weighting", True)
    total = len(mentions)
    with_sentiment = [m for m in mentions if m.get("sentiment") is not None]
    coverage = round(len(with_sentiment) / total, 4) if total else 0.0

    if not with_sentiment:
        return {"value": 0.0, "series": [], "coverage": coverage,
                "fallbacks": ["nessuna mention con sentiment"]}

    max_log_followers = max((log1p(max(0.0, float(m.get("author_followers") or 0.0))) for m in with_sentiment), default=0.0)
    max_log_interactions = max((log1p(max(0.0, interactions(m))) for m in with_sentiment), default=0.0)
    engagement_fallbacks = 0
    num = 0.0
    den = 0.0
    by_day: dict[str, list[float]] = {}

    for m in with_sentiment:
        reach = m.get("reach")
        eng = m.get("engagement")
        if reach is not None:
            base = float(reach)
        elif use_engagement and eng is not None:
            base = float(eng)
            engagement_fallbacks += 1
        else:
            base = 1.0
        weight = base * authority(m.get("author_followers"), max_log_followers, authority_on) \
                 * engagement_factor(interactions(m), max_log_interactions, engagement_on)
        sentiment = float(m["sentiment"])
        num += sentiment * weight
        den += weight
        pub = m.get("published_at")
        if pub:
            bucket = by_day.setdefault(pub[:10], [0.0, 0.0])
            bucket[0] += sentiment * weight
            bucket[1] += weight

    value = round(100.0 * num / den, 2) if den else 0.0
    series = [
        {"date": day, "value": round(100.0 * n / d, 2) if d else 0.0}
        for day, (n, d) in sorted(by_day.items())
    ]
    fallbacks: list[str] = []
    if engagement_fallbacks:
        fallbacks.append(f"engagement usato come peso per {engagement_fallbacks} mention senza reach")
    if authority_on and max_log_followers <= 0:
        fallbacks.append("authority neutra: nessun dato follower")
    if engagement_on and max_log_interactions <= 0:
        fallbacks.append("engagement neutro: nessun dato interazioni")
    return {"value": value, "series": series, "coverage": coverage, "fallbacks": fallbacks}


def series_peak_date(series: list[dict]) -> str | None:
    """Data del valore massimo nella serie; in caso di parità, la data più recente."""
    if not series:
        return None
    return max(series, key=lambda p: (p["value"], p["date"]))["date"]


def series_trough_date(series: list[dict]) -> str | None:
    """Data del valore minimo nella serie; in caso di parità, la data più recente."""
    if not series:
        return None
    lo = min(p["value"] for p in series)
    return max(p["date"] for p in series if p["value"] == lo)


def visibility_peak_driver(daily_components: list[dict], weights: dict, peak_date: str) -> str | None:
    """Componente che contribuisce di più al punteggio di Visibilità nel giorno `peak_date`
    (argmax di peso × valore-normalizzato; stessa `normalize_series` di visibility_index → parità)."""
    if not daily_components:
        return None
    idx = next((i for i, d in enumerate(daily_components) if d["date"] == peak_date), None)
    if idx is None:
        return None
    normalized = {
        key: normalize_series([float(d.get(key) or 0.0) for d in daily_components])
        for key in _VIS_COMPONENTS
    }
    eff, info = effective_visibility_weights(daily_components, weights)
    candidates = _VIS_COMPONENTS
    if info and info["reach_weight_redistributed"]:
        candidates = tuple(k for k in _VIS_COMPONENTS if k != "reach")
    contributions = {k: float(eff.get(k, 0.0)) * normalized[k][idx] for k in candidates}
    return max(candidates, key=lambda k: contributions[k])  # tie → ordine _VIS_COMPONENTS
