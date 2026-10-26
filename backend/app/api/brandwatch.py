"""Brandwatch token CRUD + pull endpoint."""

from __future__ import annotations

import logging
import time
from datetime import date, datetime, timezone, timedelta

import httpx
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.analytics import _require_project
from app.api.deps import get_current_user, AuthCtx
from app.db import get_db
from app.ingest.dedup import dedup, dedup_key
from app.ingest.normalize import FIELD_TYPES
from app.ingest.sources.brandwatch import BrandwatchClient, normalize_bw_mention, login_with_password
from app.metrics.dedup import dup_cluster_key as _dup_cluster_key
from app.metrics.themes import text_signature
from app.models import Dataset, Mention, Project
from app.models.user_brandwatch_token import UserBrandwatchToken
from app.security.crypto import decrypt, encrypt

logger = logging.getLogger(__name__)

router = APIRouter(tags=["brandwatch"])

_INSERT_BATCH = 1000

_CANONICAL_KEYS = set(FIELD_TYPES.keys())


# ---------------------------------------------------------------------------
# Pydantic schemas
# ---------------------------------------------------------------------------


class TokenIn(BaseModel):
    email: str
    password: str


class PullIn(BaseModel):
    bw_project_id: int
    bw_query_id: int
    start_date: date
    end_date: date


class SyncConfigIn(BaseModel):
    enabled: bool
    schedule: str  # "daily" | "weekly"
    bw_project_id: int
    bw_query_id: int


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _get_token_row(db: Session, user_id: int) -> UserBrandwatchToken | None:
    return db.get(UserBrandwatchToken, user_id)


def _load_existing_keys(db: Session, project_id: int) -> set[str]:
    rows = db.execute(
        select(Mention.external_id, Mention.url).where(Mention.project_id == project_id)
    ).all()
    keys: set[str] = set()
    for ext_id, url in rows:
        if ext_id:
            keys.add(f"ext:{ext_id}")
        if url:
            keys.add(f"url:{url}")
    return keys


def _do_pull(
    db: Session,
    project_id: int,
    bw_project_id: int,
    bw_query_id: int,
    start_date: date,
    end_date: date,
    token: str,
) -> dict:
    """Fetch mentions from Brandwatch, dedup, insert, run post-insert hooks.

    Extracted as a module-level function so Task 4 (scheduled pull) can import
    and call it directly without going through the HTTP route.
    """
    t_start = time.perf_counter()
    existing_keys = _load_existing_keys(db, project_id)
    # RepTech rebuilds its own threads: its rows keep the pre-thread-fields shape
    project = db.get(Project, project_id)
    reptech = project is not None and project.kind == "reptech"

    # Create a Dataset row so post-insert hooks can reference this import
    ds = Dataset(
        project_id=project_id,
        filename=f"brandwatch:{bw_query_id}:{start_date}:{end_date}",
        source_tool="brandwatch",
        file_format="api",
        status="done",
    )
    db.add(ds)
    db.flush()  # ensures ds.id is populated before bulk insert

    total = 0
    inserted = 0
    skipped = 0
    batch: list[dict] = []

    bw = BrandwatchClient(token)
    try:
        for raw in bw.fetch_mentions(bw_project_id, bw_query_id, start_date, end_date):
            total += 1
            record = normalize_bw_mention(raw)
            if reptech:
                record.update(post_type=None, thread_id=None, thread_url=None, thread_author=None)
            kept_batch, skipped_batch = dedup([record], existing_keys)
            skipped += skipped_batch
            for rec in kept_batch:
                key = dedup_key(rec)
                if key is not None:
                    existing_keys.add(key)
                fields = {k: v for k, v in rec.items() if k in _CANONICAL_KEYS}
                batch.append({
                    "project_id": project_id,
                    "dataset_id": ds.id,
                    "raw": rec.get("raw", {}),
                    "post_type": rec.get("post_type"),
                    "dup_cluster_key": _dup_cluster_key(rec.get("author_handle"), rec.get("text")),
                "text_sig": text_signature(rec.get("text")),
                    **fields,
                    "source_tool": "brandwatch",
                })
            if len(batch) >= _INSERT_BATCH:
                db.bulk_insert_mappings(Mention, batch)
                inserted += len(batch)
                batch = []
    except httpx.HTTPStatusError as exc:
        raise HTTPException(status_code=502, detail=f"Brandwatch API error: {exc}") from exc
    finally:
        bw.close()

    if batch:
        db.bulk_insert_mappings(Mention, batch)
        inserted += len(batch)

    ds.rows_total, ds.rows_ok, ds.rows_skipped = total, inserted, skipped
    t_fetched = time.perf_counter()
    db.commit()
    t_committed = time.perf_counter()

    # Post-insert hooks (same order as ingest.py confirm)
    from app.metrics.dedup import recompute_duplicates
    recompute_duplicates(db, project_id, [ds.id])
    t_dups = time.perf_counter()

    from app.metrics.theme_store import append_assignments
    append_assignments(db, project_id, [ds.id])
    t_themes = time.perf_counter()

    from app.metrics.brand_store import append_brand_assignments
    append_brand_assignments(db, project_id, [ds.id])
    t_brands = time.perf_counter()

    from app.metrics.daily_store import rebuild_metrics_daily
    rebuild_metrics_daily(db, project_id)
    t_daily = time.perf_counter()

    from app.metrics import warmer
    warmer.enqueue(project_id, "bw_pull")

    logger.info(
        "bw_pull timings project=%s total_mentions=%s inserted=%s skipped=%s "
        "fetch_insert=%.1fs commit=%.1fs duplicates=%.1fs themes=%.1fs brands=%.1fs daily=%.1fs total=%.1fs",
        project_id, total, inserted, skipped,
        t_fetched - t_start, t_committed - t_fetched, t_dups - t_committed,
        t_themes - t_dups, t_brands - t_themes, t_daily - t_brands, t_daily - t_start,
    )
    return {"total": total, "inserted": inserted, "skipped": skipped}


# ---------------------------------------------------------------------------
# Token CRUD
# ---------------------------------------------------------------------------


@router.put("/me/brandwatch-token", status_code=200)
def put_token(
    body: TokenIn,
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(get_current_user),
):
    try:
        token_str = login_with_password(body.email, body.password)
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code in (401, 400):
            raise HTTPException(status_code=400, detail="Credenziali Brandwatch non valide. Controlla email e password.")
        raise HTTPException(status_code=502, detail=f"Errore Brandwatch: {exc.response.status_code}")
    except Exception:
        raise HTTPException(status_code=502, detail="Impossibile raggiungere Brandwatch. Riprova più tardi.")

    encrypted = encrypt(token_str)
    row = db.get(UserBrandwatchToken, ctx.user.id)
    if row is None:
        row = UserBrandwatchToken(user_id=ctx.user.id, encrypted_token=encrypted)
        db.add(row)
    else:
        row.encrypted_token = encrypted
        db.add(row)
    db.commit()
    return {"ok": True}


@router.get("/me/brandwatch-token")
def get_token(
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(get_current_user),
):
    row = db.get(UserBrandwatchToken, ctx.user.id)
    if row is None:
        return {"has_token": False, "created_at": None}
    # Strip tzinfo to a plain isoformat (consistent with the rest of the app)
    created = row.created_at
    if created is not None and hasattr(created, "tzinfo") and created.tzinfo is not None:
        created = created.replace(tzinfo=None)
    return {"has_token": True, "created_at": created.isoformat() if created else None}


@router.delete("/me/brandwatch-token", status_code=204)
def delete_token(
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(get_current_user),
):
    row = db.get(UserBrandwatchToken, ctx.user.id)
    if row is not None:
        db.delete(row)
        db.commit()
    return Response(status_code=204)


# ---------------------------------------------------------------------------
# BW proxy: list projects / queries
# ---------------------------------------------------------------------------


@router.get("/sources/brandwatch/projects")
def list_bw_projects(
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(get_current_user),
):
    row = db.get(UserBrandwatchToken, ctx.user.id)
    if row is None:
        raise HTTPException(status_code=401, detail="No Brandwatch token configured")
    token = decrypt(row.encrypted_token)
    bw = BrandwatchClient(token)
    try:
        projects = bw.list_projects()
    except httpx.HTTPStatusError as exc:
        raise HTTPException(status_code=502, detail=f"Brandwatch API error: {exc}") from exc
    finally:
        bw.close()
    return projects


@router.get("/sources/brandwatch/projects/{bw_project_id}/queries")
def list_bw_queries(
    bw_project_id: int,
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(get_current_user),
):
    row = db.get(UserBrandwatchToken, ctx.user.id)
    if row is None:
        raise HTTPException(status_code=401, detail="No Brandwatch token configured")
    token = decrypt(row.encrypted_token)
    bw = BrandwatchClient(token)
    try:
        queries = bw.list_queries(bw_project_id)
    except httpx.HTTPStatusError as exc:
        raise HTTPException(status_code=502, detail=f"Brandwatch API error: {exc}") from exc
    finally:
        bw.close()
    return queries


# ---------------------------------------------------------------------------
# Pull
# ---------------------------------------------------------------------------


@router.post("/projects/{project_id}/sources/brandwatch/pull", status_code=202)
def pull_mentions(
    project_id: int,
    body: PullIn,
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(get_current_user),
):
    _require_project(db, project_id, ctx)

    row = db.get(UserBrandwatchToken, ctx.user.id)
    if row is None:
        raise HTTPException(status_code=401, detail="No Brandwatch token configured")
    token = decrypt(row.encrypted_token)

    return _do_pull(
        db=db,
        project_id=project_id,
        bw_project_id=body.bw_project_id,
        bw_query_id=body.bw_query_id,
        start_date=body.start_date,
        end_date=body.end_date,
        token=token,
    )


# ---------------------------------------------------------------------------
# Sync config
# ---------------------------------------------------------------------------


@router.put("/projects/{project_id}/sources/brandwatch/sync-config", status_code=200)
def put_sync_config(
    project_id: int,
    body: SyncConfigIn,
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(get_current_user),
):
    _require_project(db, project_id, ctx)
    if body.schedule not in ("daily", "weekly"):
        raise HTTPException(status_code=422, detail="schedule deve essere 'daily' o 'weekly'")

    from app.api.analytics import _get_or_seed_config

    cfg = _get_or_seed_config(db, project_id)
    now = datetime.now(timezone.utc)
    delta = timedelta(hours=24) if body.schedule == "daily" else timedelta(days=7)
    config = dict(cfg.config or {})
    config["bw_sync"] = {
        "enabled": body.enabled,
        "schedule": body.schedule,
        "bw_project_id": body.bw_project_id,
        "bw_query_id": body.bw_query_id,
        "user_id": ctx.user.id,
        "last_synced_at": None,
        "next_sync_at": (now + delta).isoformat(),
    }
    cfg.config = config
    db.add(cfg)
    db.commit()
    return {"ok": True}


@router.delete("/projects/{project_id}/sources/brandwatch/sync-config", status_code=204)
def delete_sync_config(
    project_id: int,
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(get_current_user),
):
    _require_project(db, project_id, ctx)

    from app.api.analytics import _get_or_seed_config

    cfg = _get_or_seed_config(db, project_id)
    config = dict(cfg.config or {})
    config.pop("bw_sync", None)
    cfg.config = config
    db.add(cfg)
    db.commit()
    return Response(status_code=204)
