"""Brandwatch auto-sync daemon.

Thread daemon (same pattern as metrics/warmer.py): polls every 30 min,
runs _do_pull for every project whose bw_sync.next_sync_at <= now.
"""
from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timezone, timedelta

logger = logging.getLogger(__name__)

_worker: threading.Thread | None = None
_lock = threading.Lock()

# Importato nei test per monkeypatching
from app.ingest.sources.brandwatch import BrandwatchClient  # noqa: E402


def _run_one_project(db, project_id: int) -> str:
    """Process one project's sync. Returns 'ok', 'no_token', or 'skip'."""
    from app.models import IndexConfig, Project, User, UserBrandwatchToken
    from app.security.crypto import decrypt
    from app.api.brandwatch import _do_pull

    cfg = db.query(IndexConfig).filter_by(project_id=project_id).first()
    if cfg is None:
        return "skip"

    bw_sync = (cfg.config or {}).get("bw_sync")
    if not bw_sync or not bw_sync.get("enabled"):
        return "skip"

    user_id = bw_sync.get("user_id")
    token_row = db.get(UserBrandwatchToken, user_id) if user_id else None
    if token_row is None:
        logger.warning("bw_sync: token mancante per user_id=%s (project %s) — skip", user_id, project_id)
        return "no_token"

    # Verifica che l'utente appartenga ancora all'org del progetto
    project = db.get(Project, project_id)
    user = db.get(User, user_id)
    if user is None or project is None or user.org_id != project.org_id:
        logger.warning("bw_sync: user %s no longer in org for project %s, skipping", user_id, project_id)
        return "no_token"

    token_str = decrypt(token_row.encrypted_token)

    last_synced_raw = bw_sync.get("last_synced_at")
    if last_synced_raw:
        start_dt = datetime.fromisoformat(last_synced_raw)
        if start_dt.tzinfo is None:
            start_dt = start_dt.replace(tzinfo=timezone.utc)
    else:
        start_dt = datetime.now(timezone.utc) - timedelta(days=7)

    end_dt = datetime.now(timezone.utc)

    try:
        _do_pull(
            db=db,
            project_id=project_id,
            bw_project_id=int(bw_sync["bw_project_id"]),
            bw_query_id=int(bw_sync["bw_query_id"]),
            start_date=start_dt.date(),
            end_date=end_dt.date(),
            token=token_str,
        )
    except Exception as exc:
        db.rollback()
        logger.error("bw_sync: pull fallito per project %s: %s", project_id, exc)
        return "error"

    # Re-read config after the pull to avoid writing back a stale bw_sync dict.
    # If the user deleted or changed the sync config while the pull ran, skip the update.
    db.expire(cfg)
    fresh_cfg = db.query(IndexConfig).filter_by(project_id=project_id).first()
    if fresh_cfg is None:
        return "ok"
    fresh_bw_sync = (fresh_cfg.config or {}).get("bw_sync")
    if (
        not fresh_bw_sync
        or not fresh_bw_sync.get("enabled")
        or fresh_bw_sync.get("user_id") != user_id
        or fresh_bw_sync.get("bw_query_id") != bw_sync.get("bw_query_id")
    ):
        logger.info("bw_sync: config changed during pull for project %s — skipping timestamp update", project_id)
        return "ok"

    now_iso = end_dt.isoformat()
    schedule = fresh_bw_sync.get("schedule", "daily")
    delta = timedelta(hours=24) if schedule == "daily" else timedelta(days=7)
    next_iso = (end_dt + delta).isoformat()

    fresh_config = dict(fresh_cfg.config or {})
    fresh_config["bw_sync"] = {**fresh_bw_sync, "last_synced_at": now_iso, "next_sync_at": next_iso}
    fresh_cfg.config = fresh_config
    db.add(fresh_cfg)
    db.commit()

    logger.info("bw_sync: project %s synced OK (%s → %s)", project_id, now_iso, next_iso)
    return "ok"


def _eligible_project_ids(db) -> list[int]:
    from app.models import IndexConfig
    now_iso = datetime.now(timezone.utc).isoformat()
    candidates = db.query(IndexConfig).all()
    ids = []
    for cfg in candidates:
        bw = (cfg.config or {}).get("bw_sync")
        if not bw or not bw.get("enabled"):
            continue
        nxt = bw.get("next_sync_at")
        if nxt is None or nxt <= now_iso:
            ids.append(cfg.project_id)
    return ids


def _tick() -> None:
    from app.db import SessionLocal
    db = SessionLocal()
    try:
        pids = _eligible_project_ids(db)
        for pid in pids:
            try:
                _run_one_project(db, pid)
            except Exception as exc:
                logger.error("bw_sync tick: errore per project %s: %s", pid, exc)
    finally:
        db.close()


def _run() -> None:
    while True:
        time.sleep(1800)
        try:
            _tick()
        except Exception as exc:
            logger.error("bw_sync daemon: errore nel tick: %s", exc)


def start_bw_sync_worker() -> None:
    global _worker
    with _lock:
        if _worker is not None and _worker.is_alive():
            return
        _worker = threading.Thread(target=_run, name="bw-sync-daemon", daemon=True)
        _worker.start()
    logger.info("bw_sync: daemon avviato")
