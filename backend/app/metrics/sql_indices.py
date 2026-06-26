from __future__ import annotations

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.metrics.indices import visibility_index
from app.metrics.insights import previous_window
from app.metrics.sql_summary import _summary_where, _utc_day_expr
from app.models import Mention


def visibility_components(db: Session, conds: list) -> list[dict]:
    day = _utc_day_expr(db)
    rows = db.execute(
        select(
            day.label("day"),
            func.coalesce(func.sum(func.coalesce(Mention.reach, 0)), 0).label("reach"),
            func.count().label("vol"),
            func.coalesce(func.sum(func.coalesce(Mention.author_followers, 0)), 0).label("aud"),
            func.coalesce(func.sum(func.coalesce(Mention.shares, 0)), 0).label("amp"),
        ).where(*conds, Mention.published_at.isnot(None)).group_by(day)
    ).all()
    return sorted(
        ({"date": r.day, "reach": float(r.reach), "volume": int(r.vol),
          "audience": float(r.aud), "amplification": float(r.amp)} for r in rows),
        key=lambda d: d["date"],
    )


def reputational(db: Session, conds: list, config: dict) -> dict:
    use_engagement = config.get("use_engagement_fallback", True)
    authority_on = config.get("authority_weighting", True)

    total = db.execute(select(func.count()).where(*conds)).scalar_one()
    sent_conds = [*conds, Mention.sentiment.isnot(None)]
    n_sent = db.execute(select(func.count()).where(*sent_conds)).scalar_one()
    coverage = round(n_sent / total, 4) if total else 0.0
    if n_sent == 0:
        return {"value": 0.0, "series": [], "coverage": coverage,
                "fallbacks": ["nessuna mention con sentiment"]}

    # max_log_follower = MAX(ln(1+follower)) sulle righe con sentiment
    max_logf = db.execute(
        select(func.max(func.ln(1 + func.coalesce(Mention.author_followers, 0)))).where(*sent_conds)
    ).scalar() or 0.0

    # base = reach → (engagement se abilitato) → 1.0   (espressioni costruite secondo i flag, noti a build-time)
    if use_engagement:
        base = case((Mention.reach.isnot(None), Mention.reach),
                    (Mention.engagement.isnot(None), Mention.engagement), else_=1.0)
    else:
        base = case((Mention.reach.isnot(None), Mention.reach), else_=1.0)

    if authority_on and max_logf > 0:
        auth_raw = 0.5 + func.ln(1 + func.coalesce(Mention.author_followers, 0)) / max_logf
        authority = case((auth_raw < 0.5, 0.5), (auth_raw > 1.5, 1.5), else_=auth_raw)
    else:
        authority = 1.0

    weight = base * authority
    day = _utc_day_expr(db)

    agg = db.execute(
        select(func.sum(Mention.sentiment * weight).label("num"), func.sum(weight).label("den"))
        .where(*sent_conds)
    ).one()

    perday = db.execute(
        select(day.label("day"),
               func.sum(Mention.sentiment * weight).label("n"),
               func.sum(weight).label("d"))
        .where(*sent_conds, Mention.published_at.isnot(None)).group_by(day)
    ).all()

    # engagement-fallback count: righe con sentiment, reach NULL, engagement non-NULL — solo se use_engagement
    eng_fb = 0
    if use_engagement:
        eng_fb = db.execute(
            select(func.count()).where(*sent_conds, Mention.reach.is_(None), Mention.engagement.isnot(None))
        ).scalar_one()

    num = float(agg.num or 0.0)
    den = float(agg.den or 0.0)
    value = round(100.0 * num / den, 2) if den else 0.0
    series = [
        {"date": r.day, "value": round(100.0 * float(r.n) / float(r.d), 2) if r.d else 0.0}
        for r in sorted(perday, key=lambda x: x.day)
    ]
    fallbacks: list[str] = []
    if eng_fb:
        fallbacks.append(f"engagement usato come peso per {eng_fb} mention senza reach")
    if authority_on and max_logf <= 0:
        fallbacks.append("authority neutra: nessun dato follower")
    return {"value": value, "series": series, "coverage": coverage, "fallbacks": fallbacks}


_EMPTY_REP = {"value": 0.0, "series": [], "coverage": 0.0, "fallbacks": [], "delta": None}


def sql_indices(db: Session, project_id: int, frm: str | None, to: str | None,
                channel: str | None, config: dict) -> dict:
    weights = config["visibility_weights"]
    conds = _summary_where(project_id, frm, to, channel)
    total = db.execute(select(func.count()).where(*conds)).scalar_one()
    if total == 0:
        return {
            "visibility": {"value": 0.0, "series": [], "weights": weights,
                           "basis": "min-max giornaliero nel periodo", "delta": None},
            "reputational_impact": dict(_EMPTY_REP),
            "insufficient_data": True,
        }
    components = visibility_components(db, conds)
    vis = visibility_index(components, weights)
    vis["weights"] = weights
    vis["basis"] = "min-max giornaliero nel periodo"
    rep = reputational(db, conds, config)

    vis_delta = rep_delta = None
    eff_start = frm or (components[0]["date"] if components else None)
    eff_end = to or (components[-1]["date"] if components else None)
    if eff_start and eff_end:
        pf, pt = previous_window(eff_start, eff_end)
        prev_conds = _summary_where(project_id, pf, pt, channel)
        if db.execute(select(func.count()).where(*prev_conds)).scalar_one() > 0:
            prev_comps = visibility_components(db, prev_conds)
            if prev_comps:
                vis_delta = round(vis["value"] - visibility_index(prev_comps, weights)["value"], 1)
            rep_delta = round(rep["value"] - reputational(db, prev_conds, config)["value"], 1)
    vis["delta"] = vis_delta
    rep["delta"] = rep_delta
    return {"visibility": vis, "reputational_impact": rep, "insufficient_data": len(components) < 2}
