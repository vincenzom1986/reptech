"""Esecuzione di una fonte: scarica → deduplica (id/URL già nel progetto) → inserisce le mention in
un nuovo dataset → stessi passaggi post-import del caricamento file (`after_ingest`)."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.ingest.dedup import dedup, dedup_key
from app.ingest.normalize import FIELD_TYPES
from app.ingest.sources.base import ConfigError, FetchError, get_source
from app.models import DataSource, Dataset, Mention, Project

logger = logging.getLogger(__name__)
MIN_INTERVAL = 15
HTTP_FACTORY = None                  # seam: i test iniettano un client httpx con MockTransport


def _http():
    if HTTP_FACTORY is not None:
        return HTTP_FACTORY()
    import httpx
    return httpx.Client()


def _now():
    return datetime.now(timezone.utc)


def run_source(db: Session, src: DataSource, org_id: int | None = None) -> dict:
    """Esegue la fonte e ne aggiorna l'ultimo esito. Ritorna {status, fetched, new, error, dataset_id}."""
    from app.api.ingest import _dup_cluster_key, after_ingest, existing_dedup_keys
    project = db.get(Project, src.project_id)
    out = {"status": "ok", "fetched": 0, "new": 0, "error": None, "dataset_id": None}
    try:
        http = _http()
        try:
            records = get_source(src.kind).fetch(src.config or {}, http=http)
        finally:
            http.close()
    except (FetchError, ConfigError) as exc:
        out.update(status="error", error=str(exc))
    except Exception as exc:  # noqa: BLE001 — errore imprevisto del connettore: tracciato, non propagato
        logger.exception("fonte %s: errore", src.id)
        out.update(status="error", error=f"Errore imprevisto: {exc.__class__.__name__}")
    if out["status"] == "ok":
        out["fetched"] = len(records)
        kept, _ = dedup(records, existing_dedup_keys(db, src.project_id))
        if kept:
            ds = Dataset(project_id=src.project_id, filename=f"{src.kind}: {src.name}"[:500], source_tool=src.kind,
                         status="done", rows_total=len(records), rows_ok=len(kept),
                         rows_skipped=len(records) - len(kept), granularity="mention")
            db.add(ds)
            db.flush()
            db.bulk_insert_mappings(Mention, [{
                "project_id": src.project_id, "dataset_id": ds.id,
                # riga originale se il connettore la porta (Apify, come l'import JSON), altrimenti il record
                "raw": r["raw"] if isinstance(r.get("raw"), dict)
                else {k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in r.items()},
                "post_type": r.get("post_type"),
                "dup_cluster_key": _dup_cluster_key(r.get("author_handle"), r.get("text")),
                **{k: v for k, v in r.items() if k in FIELD_TYPES},
            } for r in kept])
            out["new"], out["dataset_id"] = len(kept), ds.id
    src.last_run_at, src.last_status = _now(), out["status"]
    src.last_fetched, src.last_new, src.last_error = out["fetched"], out["new"], out["error"]
    src.total_new = (src.total_new or 0) + out["new"]
    db.commit()
    if out["dataset_id"]:
        after_ingest(db, project, [out["dataset_id"]], org_id if org_id is not None else project.org_id)
    return out


def due_sources(db: Session, now: datetime | None = None) -> list[DataSource]:
    now = now or _now()
    out = []
    for s in db.query(DataSource).filter(DataSource.enabled.is_(True)).order_by(DataSource.id):
        last = s.last_run_at
        if last is not None and last.tzinfo is None:
            last = last.replace(tzinfo=timezone.utc)
        if last is None or last + timedelta(minutes=max(MIN_INTERVAL, s.interval_minutes or 60)) <= now:
            out.append(s)
    return out


def run_due(session_factory, now: datetime | None = None) -> int:
    """Esegue le fonti scadute (una sessione per fonte: un errore non blocca le altre)."""
    with session_factory() as db:
        ids = [s.id for s in due_sources(db, now)]
    for sid in ids:
        with session_factory() as db:
            src = db.get(DataSource, sid)
            if src is not None:
                run_source(db, src)
    return len(ids)


def start_scheduler(interval_seconds: float = 60.0) -> None:  # pragma: no cover — thread di servizio
    import threading
    import time

    from app.db import SessionLocal

    def loop():
        while True:
            try:
                run_due(SessionLocal)
            except Exception:  # noqa: BLE001
                logger.exception("scheduler fonti: errore nel ciclo")
            time.sleep(interval_seconds)
    threading.Thread(target=loop, daemon=True, name="sources-scheduler").start()
    logger.info("scheduler fonti avviato")
