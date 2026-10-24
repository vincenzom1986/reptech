"""Cache warmer: precalcola i pannelli dopo import/config/riavvio.

UN worker daemon sequenziale; coda con dedup per progetto; ogni pannello in
try/except (log e avanti, mai crash). Gate: settings.warmup_enabled — i test
lo spengono in conftest (il worker userebbe SessionLocal sul DB reale).
Import dei _cached_* LAZY dentro warm_project: evita il ciclo warmer<->api.
"""
import logging
import threading
from collections import deque

from app.config import settings

logger = logging.getLogger(__name__)

_queue: deque = deque()
_queued: set = set()
_lock = threading.Lock()
_worker = None
_wake = threading.Event()


def enqueue(project_id: int, reason: str) -> bool:
    """Accoda il warm del progetto. False se disabilitato o gia' in coda."""
    if not settings.warmup_enabled:
        return False
    with _lock:
        if project_id in _queued:
            return False
        _queued.add(project_id)
        _queue.append((project_id, reason))
    _ensure_worker()
    _wake.set()
    return True


def _ensure_worker() -> None:
    global _worker
    if _worker is None or not _worker.is_alive():
        _worker = threading.Thread(target=_run, name="cache-warmer", daemon=True)
        _worker.start()


def _run() -> None:
    from app.db import SessionLocal
    while True:
        _wake.wait()
        while True:
            with _lock:
                if not _queue:
                    _wake.clear()
                    break
                project_id, reason = _queue.popleft()
                _queued.discard(project_id)
            db = SessionLocal()
            try:
                warm_project(db, project_id, rebuild_brands=(reason == "config"))
            except Exception:
                logger.exception("warmer: progetto %s fallito", project_id)
            finally:
                db.close()


def warm_project(db, project_id: int, rebuild_brands: bool = False) -> dict:
    """Scalda i pannelli del progetto (filtri default) + varianti brand.

    Ritorna {pannello: "ok"|"error"|"skip"} per log e test."""
    from app.api.analytics import (_cached_audience, _cached_entities, _cached_indices,
                                   _cached_momentum, _cached_overview, _cached_summary,
                                   _cached_theme_network, _cached_wordcloud,
                                   _get_or_seed_config)
    out: dict = {}
    config = _get_or_seed_config(db, project_id).config
    tracked = config.get("tracked_brands") or []
    # Rebuild dello store brand EARLY (prima dei pannelli) ogni volta che il
    # progetto ha brand tracciati: cosi' una richiesta brand che arriva nella
    # finestra di warm trova lo store gia' valido invece di pagare lo scan
    # una-tantum. Idempotente (no-op se il marker e' valido). `rebuild_brands`
    # forza il rebuild anche a brand vuoti (reason=="config": pulisce lo store
    # quando i brand sono stati rimossi).
    if rebuild_brands or tracked:
        from app.metrics.brand_store import rebuild_brand_assignments
        try:
            rebuild_brand_assignments(db, project_id)
            out["brand_store"] = "ok"
        except Exception:
            logger.exception("warmer: rebuild brand fallito (proj %s)", project_id)
            out["brand_store"] = "error"
    F = (None, None, None, True, True)  # frm, to, channel, exclude_spam, exclude_duplicates
    steps = [
        ("overview", lambda: _cached_overview(db, project_id, config, *F, None)),
        ("summary_lite", lambda: _cached_summary(db, project_id, config, *F, None, True)),
        ("summary_full", lambda: _cached_summary(db, project_id, config, *F, None, False)),
        ("indices", lambda: _cached_indices(db, project_id, config, *F, None)),
        ("themes", lambda: _warm_themes(db, project_id, config)),
        ("momentum", lambda: _cached_momentum(db, project_id, config, *F, None)),
        ("theme_network", lambda: _cached_theme_network(db, project_id, *F, 1, False)),
        ("audience", lambda: _cached_audience(db, project_id, config, *F, None)),
        ("wordcloud", lambda: _cached_wordcloud(db, project_id, config, *F, None)),
        ("entities", lambda: _cached_entities(db, project_id, config, *F, None)),
    ]
    for b in tracked:
        bn = b.get("name")
        steps += [
            (f"overview[{bn}]", lambda bn=bn: _cached_overview(db, project_id, config, *F, bn)),
            (f"summary_lite[{bn}]", lambda bn=bn: _cached_summary(db, project_id, config, *F, bn, True)),
            (f"summary_full[{bn}]", lambda bn=bn: _cached_summary(db, project_id, config, *F, bn, False)),
            (f"indices[{bn}]", lambda bn=bn: _cached_indices(db, project_id, config, *F, bn)),
            (f"themes[{bn}]", lambda bn=bn: _warm_themes(db, project_id, config, bn)),
        ]
    for name, fn in steps:
        try:
            fn()
            out[name] = "ok"
        except Exception:
            logger.exception("warmer: pannello %s fallito (proj %s)", name, project_id)
            out[name] = "error"
    logger.info("warmer: progetto %s completato: %s", project_id, out)
    return out


def _warm_themes(db, project_id: int, config: dict, brand: str | None = None):
    from app.api.themes import _cached_themes, _latest_taxonomy
    tax_row = _latest_taxonomy(db, project_id)
    if tax_row is None:
        return None  # needs_generation: niente da scaldare (e non si cachea)
    return _cached_themes(db, project_id, tax_row, config, None, None, None, True, True, brand)
