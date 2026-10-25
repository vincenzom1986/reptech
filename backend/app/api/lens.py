"""VeraLab-style endpoints: compact rows (no text) + hydrated posts for the side drawer."""
from __future__ import annotations

import json
from collections import Counter

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette.responses import Response

from app.api.analytics import _get_or_seed_config, _panel_cache_key, _require_project
from app.api.deps import AuthCtx, get_current_user
from app.db import get_db
from app.metrics import graph_cache
from app.metrics.brand_store import load_brand_ids
from app.metrics.lens import (UNKNOWN_CHANNEL, build_row, clean_author, safe_url, sentiment_bucket)
from app.metrics.sql_summary import _INTERACTIONS, _load_taxonomy, _summary_where, _utc_day_expr
from app.metrics.theme_store import load_theme_assignments, rebuild_in_progress
from app.models import Mention

router = APIRouter(tags=["lens"])

_TOP_PARENTS = 50
_MAX_POST_IDS = 300
_BATCH = 5000


class PostsBody(BaseModel):
    ids: list[int]


def _theme_map(db: Session, project_id: int) -> tuple[dict[int, list[str]], list[str], bool]:
    """({mention_id: [theme names]}, all theme names, rebuilding) from the materialized store.
    During a background rebuild it does not wait for the job: no assignments yet (rebuilding=True)."""
    taxonomy, name_by_id = _load_taxonomy(db, project_id)
    if not taxonomy:
        return {}, [], False
    names = [t.get("name", t["id"]) for t in taxonomy]
    if rebuild_in_progress(db, project_id):
        return {}, names, True
    assignments = load_theme_assignments(db, project_id) or {}
    mapped = {mid: [name_by_id.get(t, t) for t in tids] for mid, tids in assignments.items()}
    return mapped, names, False


def _brand_map(db: Session, project_id: int, config: dict) -> tuple[dict[int, list[str]], list[str]]:
    """({mention_id: [brand names]}, tracked brand names) from the mention_brand store."""
    entries = [b for b in (config.get("tracked_brands") or []) if isinstance(b, dict) and b.get("name")]
    out: dict[int, list[str]] = {}
    for b in entries:
        for mid in load_brand_ids(db, project_id, str(b["name"]).strip().lower()):
            out.setdefault(mid, []).append(b["name"])
    return out, [b["name"] for b in entries]


def _resolve_parents(db: Session, project_id: int, keys: list[str], limit: int) -> dict[str, dict]:
    """Parent posts by external_id (text read ONLY for these few rows)."""
    if not keys:
        return {}
    rows = db.execute(
        select(Mention.external_id, Mention.author_handle, func.substr(Mention.text, 1, limit), Mention.url)
        .where(Mention.project_id == project_id, Mention.external_id.in_(keys))
        .order_by(Mention.id)
    ).all()
    out: dict[str, dict] = {}
    for ext, author, txt, url in rows:
        out.setdefault(ext, {"a": clean_author(author), "x": txt or "", "u": safe_url(url)})
    return out


def _build_payload(db: Session, project_id: int, config: dict,
                   exclude_spam: bool, exclude_duplicates: bool) -> dict:
    themes_by, theme_names, themes_rebuilding = _theme_map(db, project_id)
    brands_by, brand_names = _brand_map(db, project_id, config)
    conds = _summary_where(project_id, None, None, None, exclude_spam, exclude_duplicates)
    # valid mentions without a publication date: kept out of the day-based rows, but counted honestly
    undated = db.execute(select(func.count()).select_from(Mention).where(*conds, Mention.published_at.is_(None))).scalar() or 0
    conds.append(Mention.published_at.isnot(None))
    stmt = select(
        Mention.id, _utc_day_expr(db).label("day"), Mention.channel, Mention.sentiment,
        Mention.author_handle, Mention.reach, _INTERACTIONS.label("inter"), Mention.domain,
        Mention.post_type, Mention.parent_external_id.label("parent"), Mention.url,
    ).where(*conds).order_by(Mention.id)

    rows: list[dict] = []
    channels: set[str] = set()
    parent_counts: Counter = Counter()
    first = last = None
    for r in db.execute(stmt.execution_options(yield_per=_BATCH)):
        row = build_row(r, themes_by.get(r.id, []), brands_by.get(r.id, []))
        rows.append(row)
        channels.add(row["p"])
        if row["tu"]:
            parent_counts[row["tu"]] += 1
        d = row["d"]
        if first is None or d < first:
            first = d
        if last is None or d > last:
            last = d
    top = [k for k, _ in parent_counts.most_common(_TOP_PARENTS)]
    out = {
        "rows": rows,
        "days": {"first": first, "last": last} if rows else None,
        "total": len(rows),
        "undated": int(undated),
        "themes": theme_names,
        "brands": brand_names,
        "channels": sorted(channels),
        "parents": _resolve_parents(db, project_id, top, 180),
    }
    if themes_rebuilding:
        out["themes_rebuilding"] = True  # temi non ancora assegnati: risposta mai messa in cache
    return out


@router.get("/projects/{project_id}/lens/rows")
def lens_rows(
    project_id: int,
    exclude_spam: bool = Query(True),
    exclude_duplicates: bool = Query(True),
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(get_current_user),
) -> Response:
    _require_project(db, project_id, ctx)
    config = _get_or_seed_config(db, project_id).config or {}
    key = _panel_cache_key(db, "lens-rows", project_id, config, exclude_spam, exclude_duplicates)
    cached = graph_cache.panels.get(key)
    if cached is not None:
        body = {**cached}["body"]
    else:
        payload = _build_payload(db, project_id, config, exclude_spam, exclude_duplicates)
        body = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        if not payload.get("themes_rebuilding"):
            graph_cache.panels.put(key, {"body": body})
    return Response(content=body, media_type="application/json")


@router.post("/projects/{project_id}/lens/posts")
def lens_posts(
    project_id: int,
    body: PostsBody,
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(get_current_user),
) -> list[dict]:
    _require_project(db, project_id, ctx)
    if len(body.ids) > _MAX_POST_IDS:
        raise HTTPException(status_code=422, detail=f"Massimo {_MAX_POST_IDS} post per richiesta")
    ids = list(dict.fromkeys(body.ids))
    if not ids:
        return []
    config = _get_or_seed_config(db, project_id).config or {}
    rows = db.execute(
        select(
            Mention.id, _utc_day_expr(db).label("day"), Mention.channel, Mention.sentiment,
            Mention.author_handle, func.substr(Mention.text, 1, 600).label("txt"), Mention.reach,
            _INTERACTIONS.label("inter"), Mention.url, Mention.post_type,
            Mention.parent_external_id.label("parent"),
        ).where(Mention.project_id == project_id, Mention.id.in_(ids))
    ).all()
    by_id = {r.id: r for r in rows}
    themes_by, _, _ = _theme_map(db, project_id)
    brands_by, _ = _brand_map(db, project_id, config)
    parents = _resolve_parents(db, project_id, sorted({r.parent for r in rows if r.parent}), 260)
    out = []
    for mid in ids:
        r = by_id.get(mid)
        if r is None:
            continue
        out.append({
            "id": r.id,
            "d": r.day or "",
            "p": (r.channel or "").strip() or UNKNOWN_CHANNEL,
            "a": clean_author(r.author_handle),
            "s": sentiment_bucket(r.sentiment),
            "sv": r.sentiment,
            "themes": themes_by.get(r.id, []),
            "brands": brands_by.get(r.id, []),
            "text": r.txt or "",
            "reach": int(r.reach or 0),
            "interactions": int(round(float(r.inter or 0))),
            "url": safe_url(r.url),
            "reply": (r.post_type == "reply") or bool(r.parent),
            "parent": parents.get(r.parent) if r.parent else None,
        })
    return out
