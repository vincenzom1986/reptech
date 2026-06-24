import copy
from datetime import date, datetime, time, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.metrics.aggregate import daily_visibility_components, summarize
from app.metrics.insights import (
    detect_peaks, enriched_top_authors, post_type_breakdown, previous_window, sentiment_over_time, weekly_volume, word_cloud,
)
from app.metrics.indices import DEFAULT_INDEX_CONFIG, reputational_impact_index, visibility_index
from app.models import IndexConfig, Mention, Project
from app.schemas.analytics import IndexConfigOut, IndexConfigUpdate

_MENTION_COLUMNS = (
    "id", "author_handle", "author_name", "text", "channel", "sentiment",
    "reach", "engagement", "likes", "comments", "shares", "views",
    "author_followers", "published_at", "language", "media_type", "post_type", "country", "url",
)

router = APIRouter(tags=["analytics"])


def _require_project(db: Session, project_id: int) -> Project:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


def _get_or_seed_config(db: Session, project_id: int) -> IndexConfig:
    cfg = db.query(IndexConfig).filter(IndexConfig.project_id == project_id).first()
    if cfg is None:
        cfg = IndexConfig(project_id=project_id, config=copy.deepcopy(DEFAULT_INDEX_CONFIG))
        db.add(cfg)
        db.commit()
        db.refresh(cfg)
    return cfg


def _validate_config(config: dict) -> None:
    weights = config.get("visibility_weights")
    if not isinstance(weights, dict):
        raise HTTPException(status_code=422, detail="visibility_weights mancante")
    total = sum(float(weights.get(k, 0.0)) for k in ("reach", "volume", "audience", "amplification"))
    if abs(total - 1.0) > 0.01:
        raise HTTPException(status_code=422, detail=f"i pesi devono sommare a 1.0 (ora {total:.2f})")
    peak = config.get("peak_sensitivity", 2.0)
    if not isinstance(peak, (int, float)) or isinstance(peak, bool) or peak <= 0:
        raise HTTPException(status_code=422, detail="peak_sensitivity deve essere un numero > 0")
    ws = config.get("weak_signal")
    if ws is not None:
        if not isinstance(ws, dict):
            raise HTTPException(status_code=422, detail="weak_signal deve essere un oggetto")
        for k in ("max_share", "growth_threshold", "neg_threshold"):
            if k in ws and (not isinstance(ws[k], (int, float)) or isinstance(ws[k], bool)):
                raise HTTPException(status_code=422, detail=f"weak_signal.{k} deve essere numerico")
        if "focus" in ws and ws["focus"] not in ("emergent", "brand"):
            raise HTTPException(status_code=422, detail="weak_signal.focus deve essere 'emergent' o 'brand'")


@router.get("/projects/{project_id}/index-config", response_model=IndexConfigOut)
def get_index_config(project_id: int, db: Session = Depends(get_db)) -> IndexConfigOut:
    _require_project(db, project_id)
    cfg = _get_or_seed_config(db, project_id)
    return IndexConfigOut(project_id=project_id, config=cfg.config)


@router.put("/projects/{project_id}/index-config", response_model=IndexConfigOut)
def put_index_config(project_id: int, payload: IndexConfigUpdate, db: Session = Depends(get_db)) -> IndexConfigOut:
    _require_project(db, project_id)
    _validate_config(payload.config)
    cfg = _get_or_seed_config(db, project_id)
    cfg.config = payload.config
    db.add(cfg)
    db.commit()
    db.refresh(cfg)
    return IndexConfigOut(project_id=project_id, config=cfg.config)


def _fetch_rows(db: Session, project_id: int, frm: str | None, to: str | None, channel: str | None) -> list[dict]:
    cols = [getattr(Mention, c) for c in _MENTION_COLUMNS]
    stmt = select(*cols).where(Mention.project_id == project_id)
    if frm:
        stmt = stmt.where(Mention.published_at >= datetime.combine(date.fromisoformat(frm), time.min, tzinfo=timezone.utc))
    if to:
        stmt = stmt.where(Mention.published_at <= datetime.combine(date.fromisoformat(to), time.max, tzinfo=timezone.utc))
    if channel:
        stmt = stmt.where(Mention.channel == channel)
    rows: list[dict] = []
    for record in db.execute(stmt):
        row = dict(zip(_MENTION_COLUMNS, record))
        if row["published_at"] is not None:
            row["published_at"] = row["published_at"].isoformat()
        rows.append(row)
    return rows


@router.get("/projects/{project_id}/analytics/summary")
def analytics_summary(
    project_id: int,
    frm: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    channel: str | None = Query(None),
    db: Session = Depends(get_db),
) -> dict:
    _require_project(db, project_id)
    rows = _fetch_rows(db, project_id, frm, to, channel)
    config = _get_or_seed_config(db, project_id).config
    summary = summarize(rows)
    summary["weekly_trend"] = weekly_volume(rows)
    summary["peaks"] = detect_peaks(rows, k=float(config.get("peak_sensitivity", 2.0)))
    summary["sentiment_over_time"] = sentiment_over_time(rows)
    summary["top_authors_enriched"] = enriched_top_authors(rows)
    summary["conversation_types"] = post_type_breakdown(rows)
    return summary


@router.get("/projects/{project_id}/analytics/wordcloud")
def analytics_wordcloud(
    project_id: int,
    frm: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    channel: str | None = Query(None),
    db: Session = Depends(get_db),
) -> dict:
    _require_project(db, project_id)
    rows = _fetch_rows(db, project_id, frm, to, channel)
    return {"terms": word_cloud(rows)}


@router.get("/projects/{project_id}/analytics/indices")
def analytics_indices(
    project_id: int,
    frm: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    channel: str | None = Query(None),
    db: Session = Depends(get_db),
) -> dict:
    _require_project(db, project_id)
    config = _get_or_seed_config(db, project_id).config
    rows = _fetch_rows(db, project_id, frm, to, channel)
    if not rows:
        return {
            "visibility": {"value": 0.0, "series": [], "weights": config["visibility_weights"],
                           "basis": "min-max giornaliero nel periodo", "delta": None},
            "reputational_impact": {"value": 0.0, "series": [], "coverage": 0.0, "fallbacks": [], "delta": None},
            "insufficient_data": True,
        }
    components = daily_visibility_components(rows)
    visibility = visibility_index(components, config["visibility_weights"])
    visibility["weights"] = config["visibility_weights"]
    visibility["basis"] = "min-max giornaliero nel periodo"
    reputational = reputational_impact_index(rows, config)

    vis_delta = None
    rep_delta = None
    days = [r["published_at"][:10] for r in rows if r.get("published_at")]
    eff_start = frm or (min(days) if days else None)
    eff_end = to or (max(days) if days else None)
    if eff_start and eff_end:
        pf, pt = previous_window(eff_start, eff_end)
        prev_rows = _fetch_rows(db, project_id, pf, pt, channel)
        if prev_rows:
            prev_comps = daily_visibility_components(prev_rows)
            if prev_comps:
                prev_vis = visibility_index(prev_comps, config["visibility_weights"])
                vis_delta = round(visibility["value"] - prev_vis["value"], 1)
            prev_rep = reputational_impact_index(prev_rows, config)
            rep_delta = round(reputational["value"] - prev_rep["value"], 1)
    visibility["delta"] = vis_delta
    reputational["delta"] = rep_delta

    return {
        "visibility": visibility,
        "reputational_impact": reputational,
        "insufficient_data": len(components) < 2,
    }
