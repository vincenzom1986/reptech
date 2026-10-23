import copy
import hashlib
import json
from datetime import date, datetime, time, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, AuthCtx
from app.db import get_db
from app.metrics.insights import word_cloud, entity_breakdown, momentum_kpis, previous_window
from app.metrics.sql_indices import sql_indices
from app.metrics.sql_summary import sql_summary, sql_overview, sql_audience_breakdowns, peak_context, interaction_peak_context, sentiment_peak_context, _load_taxonomy
from app.metrics.theme_store import load_theme_assignments
from app.metrics.themes import theme_network, theme_breakdown, theme_movers
from app.metrics.brands import brand_comparison
from app.ai.peak_summary import PeakSummaryGenerator, get_peak_summary_generator
from app.ai.executive_summary import ExecutiveSummaryGenerator, get_executive_summary_generator
from app.metrics.exec_signals import compress_signals, signals_have_data
from app.ai.models import NoProviderConfiguredError
from app.metrics.indices import DEFAULT_INDEX_CONFIG
from app.metrics import graph_cache
from app.models import IndexConfig, Mention, Project, ProjectThemes
from app.schemas.analytics import IndexConfigOut, IndexConfigUpdate

_MENTION_COLUMNS = (
    "id", "author_handle", "author_name", "text", "channel", "sentiment",
    "reach", "engagement", "likes", "comments", "shares", "views",
    "author_followers", "published_at", "language", "media_type", "post_type", "country", "url", "spam",
    "influencer_score", "domain", "gender", "is_duplicate",
)

# Export: tutte le colonne canoniche (FIELD_TYPES) — prima external_id/source_tool uscivano
# sempre vuote perché assenti da _MENTION_COLUMNS; i consumer analitici restano invariati.
_EXPORT_COLUMNS = _MENTION_COLUMNS + ("external_id", "source_tool", "parent_external_id", "thread_id", "title")

# theme_network usa solo queste colonne → fetch snello (evita di caricare le altre 18);
# "id" serve al fast-path dal materializzato (guardia _match: righe senza id → oracolo live)
_NETWORK_COLUMNS = ("id", "text", "sentiment", "reach", "media_type", "post_type")
_TEXT_SENTIMENT_COLUMNS = ("text", "sentiment")

# Dieta text (C-beta perf task 2): text pesa ~99% del peso riga (353MB su 77k righe) e il
# matching tema e' materializzato (mention_theme) → momentum e theme-network (default, senza
# sottotemi) non hanno bisogno del testo grezzo, solo dell'"id" per il fast-path _match.
_MOMENTUM_COLUMNS = tuple(c for c in _MENTION_COLUMNS if c != "text")  # dieta: text solo dove serve
_NETWORK_COLUMNS_NOTEXT = tuple(c for c in _NETWORK_COLUMNS if c != "text")

router = APIRouter(tags=["analytics"])


def _require_project(db: Session, project_id: int, ctx: AuthCtx) -> Project:
    project = db.get(Project, project_id)
    if project is not None and project.org_id != ctx.org_id:
        # 404 (non 403) per non rivelare l'esistenza; nel registro resta il tentativo
        from app.security import audit
        audit.record(db, "access.other_org", outcome="fail", user=ctx.user, detail={"project_id": project_id})
    if project is None or project.org_id != ctx.org_id:
        raise HTTPException(status_code=404, detail="Progetto non trovato")
    return project


def _get_or_seed_config(db: Session, project_id: int) -> IndexConfig:
    cfg = db.query(IndexConfig).filter(IndexConfig.project_id == project_id).first()
    if cfg is None:
        cfg = IndexConfig(project_id=project_id, config=copy.deepcopy(DEFAULT_INDEX_CONFIG))
        db.add(cfg)
        db.commit()
        db.refresh(cfg)
    return cfg


def _norm_brand(brand: str | None) -> str | None:
    """Chiave cache: 'ADM' e ' adm ' sono lo stesso filtro (match brand e' case-insensitive)."""
    if brand is None:
        return None
    b = brand.strip().lower()
    return b or None


def _panel_cache_key(db: Session, endpoint: str, project_id: int, config: dict | None, *extra) -> tuple:
    """Chiave cache pannello: filtri espliciti + versioni implicite.

    data_ver (count mention) invalida sugli import; tax_ver (max ProjectThemes.id)
    sulla rigenerazione temi; config_hash su ogni modifica di index-config
    (pesi, soglie, brand tracciati). Stesso schema del theme-network."""
    data_ver = db.query(func.count(Mention.id)).filter(Mention.project_id == project_id).scalar()
    tax_ver = db.query(func.max(ProjectThemes.id)).filter(ProjectThemes.project_id == project_id).scalar() or 0
    config_hash = hashlib.sha1(
        json.dumps(config or {}, sort_keys=True, default=str).encode()
    ).hexdigest()[:12]
    return (endpoint, project_id, *extra, data_ver, tax_ver, config_hash)


def _resolve_brand_ids(db: Session, project_id: int, brand: str | None) -> list[int] | None:
    """Risolve il filtro brand in lista di mention id (None = nessun filtro).

    Match con lo STESSO motore dei temi (assign_themes: parola intera,
    case-insensitive) cosi' filtro, confronto e temi contano gli stessi post."""
    if not brand:
        return None
    config = _get_or_seed_config(db, project_id).config or {}
    entry = next((b for b in (config.get("tracked_brands") or [])
                  if isinstance(b, dict) and str(b.get("name", "")).strip().lower() == brand.strip().lower()), None)
    if entry is None:
        raise HTTPException(status_code=422, detail="Brand non configurato")
    data_ver = db.query(func.count(Mention.id)).filter(Mention.project_id == project_id).scalar()
    bkey = (project_id, brand.strip().lower(), data_ver, tuple(entry["keywords"]))
    hit = graph_cache.brand_ids.get(bkey)
    if hit is not None:
        return list(hit["ids"])
    from app.metrics.brand_store import load_brand_ids
    result = load_brand_ids(db, project_id, brand.strip().lower())
    graph_cache.brand_ids.put(bkey, {"ids": result})
    return result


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
    ew = config.get("engagement_weighting")
    if ew is not None and not isinstance(ew, bool):
        raise HTTPException(status_code=422, detail="engagement_weighting deve essere booleano")
    ws = config.get("weak_signal")
    if ws is not None:
        if not isinstance(ws, dict):
            raise HTTPException(status_code=422, detail="weak_signal deve essere un oggetto")
        for k in ("max_share", "growth_threshold", "neg_threshold"):
            if k in ws and (not isinstance(ws[k], (int, float)) or isinstance(ws[k], bool)):
                raise HTTPException(status_code=422, detail=f"weak_signal.{k} deve essere numerico")
        if "focus" in ws and ws["focus"] not in ("emergent", "brand"):
            raise HTTPException(status_code=422, detail="weak_signal.focus deve essere 'emergent' o 'brand'")
    iw = config.get("influencer_weights")
    if iw is not None:
        if not isinstance(iw, dict):
            raise HTTPException(status_code=422, detail="influencer_weights deve essere un oggetto")
        for k in ("followers", "interactions"):
            v = iw.get(k)
            if not isinstance(v, (int, float)) or isinstance(v, bool):
                raise HTTPException(status_code=422, detail=f"influencer_weights.{k} deve essere numerico")
        tot = float(iw["followers"]) + float(iw["interactions"])
        if abs(tot - 1.0) > 0.01:
            raise HTTPException(status_code=422, detail=f"i pesi influencer devono sommare a 1.0 (ora {tot:.2f})")
    tb = config.get("tracked_brands")
    if tb is not None:
        if not isinstance(tb, list) or len(tb) > 10:
            raise HTTPException(status_code=422, detail="tracked_brands deve essere una lista di massimo 10 brand")
        seen: set[str] = set()
        for b in tb:
            if not isinstance(b, dict):
                raise HTTPException(status_code=422, detail="ogni brand deve essere un oggetto {name, keywords}")
            name, kws = b.get("name"), b.get("keywords")
            if not isinstance(name, str) or not name.strip():
                raise HTTPException(status_code=422, detail="ogni brand deve avere un nome non vuoto")
            if name.strip().lower() in seen:
                raise HTTPException(status_code=422, detail=f"brand duplicato: {name}")
            seen.add(name.strip().lower())
            if (not isinstance(kws, list) or not kws or len(kws) > 20
                    or any(not isinstance(k, str) or not k.strip() for k in kws)):
                raise HTTPException(status_code=422, detail=f"brand {name}: keywords deve essere una lista di 1-20 stringhe non vuote")
    bws = config.get("bw_sync")
    if bws is not None:
        if not isinstance(bws, dict):
            raise HTTPException(status_code=422, detail="bw_sync deve essere un oggetto")
        for k in ("bw_project_id", "bw_query_id"):
            if k in bws and not isinstance(bws[k], int):
                raise HTTPException(status_code=422, detail=f"bw_sync.{k} deve essere intero")
        if "schedule" in bws and bws["schedule"] not in ("daily", "weekly"):
            raise HTTPException(status_code=422, detail="bw_sync.schedule deve essere 'daily' o 'weekly'")


@router.get("/projects/{project_id}/index-config", response_model=IndexConfigOut)
def get_index_config(project_id: int, db: Session = Depends(get_db),
                     ctx: AuthCtx = Depends(get_current_user)) -> IndexConfigOut:
    _require_project(db, project_id, ctx)
    cfg = _get_or_seed_config(db, project_id)
    return IndexConfigOut(project_id=project_id, config=cfg.config)


@router.put("/projects/{project_id}/index-config", response_model=IndexConfigOut)
def put_index_config(project_id: int, payload: IndexConfigUpdate, db: Session = Depends(get_db),
                     ctx: AuthCtx = Depends(get_current_user)) -> IndexConfigOut:
    _require_project(db, project_id, ctx)
    _validate_config(payload.config)
    cfg = _get_or_seed_config(db, project_id)
    old_tb = (cfg.config or {}).get("tracked_brands") or []
    # Security: bw_sync contains user_id (whose token the daemon uses).
    # Never let the client overwrite it via this endpoint — only the dedicated
    # sync-config endpoints may set it.
    new_config = dict(payload.config or {})
    existing_bw_sync = (cfg.config or {}).get("bw_sync")
    if existing_bw_sync is not None:
        new_config["bw_sync"] = existing_bw_sync
    else:
        new_config.pop("bw_sync", None)
    cfg.config = new_config
    db.add(cfg)
    db.commit()
    db.refresh(cfg)
    from app.security import audit
    audit.record(db, "config.index", user=ctx.user, detail={"project_id": project_id})
    from app.metrics import warmer
    from app.metrics.brand_store import brands_sig
    new_tb = (payload.config or {}).get("tracked_brands") or []
    warmer.enqueue(project_id, "config" if brands_sig(old_tb) != brands_sig(new_tb) else "put")
    return IndexConfigOut(project_id=project_id, config=cfg.config)


_ROW_BATCH = 1000


def _rows_stmt(project_id: int, frm: str | None, to: str | None, channel: str | None,
               exclude_spam: bool, exclude_duplicates: bool, columns: tuple,
               ids: list[int] | None):
    cols = [getattr(Mention, c) for c in columns]
    stmt = select(*cols).where(Mention.project_id == project_id)
    if frm:
        stmt = stmt.where(Mention.published_at >= datetime.combine(date.fromisoformat(frm), time.min, tzinfo=timezone.utc))
    if to:
        stmt = stmt.where(Mention.published_at <= datetime.combine(date.fromisoformat(to), time.max, tzinfo=timezone.utc))
    if channel:
        stmt = stmt.where(Mention.channel == channel)
    if exclude_spam:
        stmt = stmt.where(Mention.spam.isnot(True))
    if exclude_duplicates:
        stmt = stmt.where(Mention.is_duplicate.isnot(True))
    if ids is not None:
        stmt = stmt.where(Mention.id.in_(ids))
    return stmt


def _row_to_dict(columns: tuple, record) -> dict:
    row = dict(zip(columns, record))
    if "published_at" in row and row["published_at"] is not None:
        dt = row["published_at"]
        # Strip tzinfo so isoformat() is always naive-UTC (no +00:00 suffix),
        # consistent across SQLite (returns naive) and Postgres (returns tz-aware UTC).
        if dt.tzinfo is not None:
            dt = dt.replace(tzinfo=None)
        row["published_at"] = dt.isoformat()
    return row


def _iter_rows(db: Session, project_id: int, frm: str | None, to: str | None, channel: str | None, exclude_spam: bool = True, exclude_duplicates: bool = True, columns: tuple = _MENTION_COLUMNS, ids: list[int] | None = None):
    """Streaming a blocchi via cursore server-side (yield_per) → RAM costante.

    USATO SOLO dall'export CSV, che consuma pigramente. NON usarlo per materializzare
    (vedi _fetch_rows): con `list()` il cursore server-side non dà alcun risparmio di
    RAM ma aggiunge N/1000 round-trip e la fragilità del cursore named sotto carico.
    """
    stmt = _rows_stmt(project_id, frm, to, channel, exclude_spam, exclude_duplicates, columns, ids)
    for record in db.execute(stmt.execution_options(yield_per=_ROW_BATCH)):
        yield _row_to_dict(columns, record)


def _fetch_rows(db: Session, project_id: int, frm: str | None, to: str | None, channel: str | None, exclude_spam: bool = True, exclude_duplicates: bool = True, columns: tuple = _MENTION_COLUMNS, ids: list[int] | None = None) -> list[dict]:
    # Fetch client-side in un colpo (come prima dello streaming CSV): i ~15 consumer
    # materializzano tutto comunque → niente cursore server-side qui (né overhead né
    # fragilità). Lo streaming vero vive in _iter_rows.
    stmt = _rows_stmt(project_id, frm, to, channel, exclude_spam, exclude_duplicates, columns, ids)
    return [_row_to_dict(columns, rec) for rec in db.execute(stmt)]


def _cached_summary(db: Session, project_id: int, config: dict | None, frm: str | None, to: str | None,
                    channel: str | None, exclude_spam: bool, exclude_duplicates: bool,
                    brand: str | None, lite: bool) -> dict:
    key = _panel_cache_key(db, "summary", project_id, config,
                           frm, to, channel, exclude_spam, exclude_duplicates, _norm_brand(brand), lite)
    cached = graph_cache.panels.get(key)
    if cached is not None:
        return {**cached}
    ids = _resolve_brand_ids(db, project_id, brand)
    result = sql_summary(db, project_id, frm, to, channel, config,
                         exclude_spam=exclude_spam, exclude_duplicates=exclude_duplicates,
                         ids=ids, include_audience=not lite, include_theme_context=not lite)
    graph_cache.panels.put(key, result)
    return {**result}


@router.get("/projects/{project_id}/analytics/summary")
def analytics_summary(
    project_id: int,
    frm: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    channel: str | None = Query(None),
    exclude_spam: bool = Query(True),
    exclude_duplicates: bool = Query(True),
    brand: str | None = Query(None),
    lite: bool = Query(False),
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(get_current_user),
) -> dict:
    _require_project(db, project_id, ctx)
    config = _get_or_seed_config(db, project_id).config
    return _cached_summary(db, project_id, config, frm, to, channel,
                           exclude_spam, exclude_duplicates, brand, lite)


def _cached_overview(db: Session, project_id: int, config: dict | None, frm: str | None, to: str | None,
                     channel: str | None, exclude_spam: bool, exclude_duplicates: bool,
                     brand: str | None) -> dict:
    key = _panel_cache_key(db, "overview", project_id, config,
                           frm, to, channel, exclude_spam, exclude_duplicates, _norm_brand(brand))
    cached = graph_cache.panels.get(key)
    if cached is not None:
        return {**cached}
    ids = _resolve_brand_ids(db, project_id, brand)
    result = sql_overview(db, project_id, frm, to, channel,
                          exclude_spam=exclude_spam,
                          exclude_duplicates=exclude_duplicates,
                          ids=ids)
    graph_cache.panels.put(key, result)
    return {**result}


@router.get("/projects/{project_id}/analytics/overview")
def analytics_overview(
    project_id: int,
    frm: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    channel: str | None = Query(None),
    exclude_spam: bool = Query(True),
    exclude_duplicates: bool = Query(True),
    brand: str | None = Query(None),
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(get_current_user),
) -> dict:
    _require_project(db, project_id, ctx)
    config = _get_or_seed_config(db, project_id).config
    return _cached_overview(db, project_id, config, frm, to, channel,
                            exclude_spam, exclude_duplicates, brand)


def _cached_audience(db: Session, project_id: int, config: dict | None, frm: str | None, to: str | None,
                     channel: str | None, exclude_spam: bool, exclude_duplicates: bool,
                     brand: str | None) -> dict:
    key = _panel_cache_key(db, "audience", project_id, config,
                           frm, to, channel, exclude_spam, exclude_duplicates, _norm_brand(brand))
    cached = graph_cache.panels.get(key)
    if cached is not None:
        return {**cached}
    ids = _resolve_brand_ids(db, project_id, brand)
    result = sql_audience_breakdowns(db, project_id, frm, to, channel, config,
                                     exclude_spam=exclude_spam,
                                     exclude_duplicates=exclude_duplicates,
                                     ids=ids)
    graph_cache.panels.put(key, result)
    return {**result}


@router.get("/projects/{project_id}/analytics/audience")
def analytics_audience(
    project_id: int,
    frm: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    channel: str | None = Query(None),
    exclude_spam: bool = Query(True),
    exclude_duplicates: bool = Query(True),
    brand: str | None = Query(None),
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(get_current_user),
) -> dict:
    _require_project(db, project_id, ctx)
    config = _get_or_seed_config(db, project_id).config
    return _cached_audience(db, project_id, config, frm, to, channel,
                            exclude_spam, exclude_duplicates, brand)


def _cached_wordcloud(db: Session, project_id: int, config: dict | None, frm: str | None, to: str | None,
                      channel: str | None, exclude_spam: bool, exclude_duplicates: bool,
                      brand: str | None) -> dict:
    key = _panel_cache_key(db, "wordcloud", project_id, config,
                           frm, to, channel, exclude_spam, exclude_duplicates, _norm_brand(brand))
    cached = graph_cache.panels.get(key)
    if cached is not None:
        return {**cached}
    ids = _resolve_brand_ids(db, project_id, brand)
    rows = _fetch_rows(db, project_id, frm, to, channel, exclude_spam=exclude_spam,
                       exclude_duplicates=exclude_duplicates, columns=_TEXT_SENTIMENT_COLUMNS, ids=ids)
    result = {"terms": word_cloud(rows)}
    graph_cache.panels.put(key, result)
    return {**result}


@router.get("/projects/{project_id}/analytics/wordcloud")
def analytics_wordcloud(
    project_id: int,
    frm: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    channel: str | None = Query(None),
    exclude_spam: bool = Query(True),
    exclude_duplicates: bool = Query(True),
    brand: str | None = Query(None),
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(get_current_user),
) -> dict:
    _require_project(db, project_id, ctx)
    config = _get_or_seed_config(db, project_id).config
    return _cached_wordcloud(db, project_id, config, frm, to, channel,
                             exclude_spam, exclude_duplicates, brand)


def _cached_entities(db: Session, project_id: int, config: dict | None, frm: str | None, to: str | None,
                     channel: str | None, exclude_spam: bool, exclude_duplicates: bool,
                     brand: str | None) -> dict:
    key = _panel_cache_key(db, "entities", project_id, config,
                           frm, to, channel, exclude_spam, exclude_duplicates, _norm_brand(brand))
    cached = graph_cache.panels.get(key)
    if cached is not None:
        return {**cached}
    ids = _resolve_brand_ids(db, project_id, brand)
    rows = _fetch_rows(db, project_id, frm, to, channel, exclude_spam=exclude_spam,
                       exclude_duplicates=exclude_duplicates, columns=_TEXT_SENTIMENT_COLUMNS, ids=ids)
    result = entity_breakdown(rows)
    graph_cache.panels.put(key, result)
    return {**result}


@router.get("/projects/{project_id}/analytics/entities")
def analytics_entities(
    project_id: int,
    frm: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    channel: str | None = Query(None),
    exclude_spam: bool = Query(True),
    exclude_duplicates: bool = Query(True),
    brand: str | None = Query(None),
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(get_current_user),
) -> dict:
    _require_project(db, project_id, ctx)
    config = _get_or_seed_config(db, project_id).config
    return _cached_entities(db, project_id, config, frm, to, channel,
                            exclude_spam, exclude_duplicates, brand)


@router.get("/projects/{project_id}/analytics/brand-comparison")
def analytics_brand_comparison(
    project_id: int,
    frm: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    channel: str | None = Query(None),
    exclude_spam: bool = Query(True),
    exclude_duplicates: bool = Query(True),
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(get_current_user),
) -> dict:
    _require_project(db, project_id, ctx)
    config = _get_or_seed_config(db, project_id).config or {}
    tracked = config.get("tracked_brands") or []
    if not tracked:
        raise HTTPException(status_code=422, detail="Nessun brand tracciato: configurali in Impostazioni indici")
    key = _panel_cache_key(db, "brand-comparison", project_id, config,
                           frm, to, channel, exclude_spam, exclude_duplicates)
    cached = graph_cache.panels.get(key)
    if cached is not None:
        return {**cached}
    rows = _fetch_rows(db, project_id, frm, to, channel,
                       exclude_spam=exclude_spam, exclude_duplicates=exclude_duplicates)
    result = {"brands": brand_comparison(rows, tracked)}
    graph_cache.panels.put(key, result)
    return {**result}


def _cached_theme_network(db: Session, project_id: int, frm: str | None, to: str | None, channel: str | None,
                          exclude_spam: bool, exclude_duplicates: bool, min_weight: int,
                          subnodes: bool) -> dict | None:
    taxonomy, name_by_id = _load_taxonomy(db, project_id)
    if not taxonomy:
        return None
    tax_ver = db.query(func.max(ProjectThemes.id)).filter(ProjectThemes.project_id == project_id).scalar()
    data_ver = db.query(func.count(Mention.id)).filter(Mention.project_id == project_id).scalar()
    key = (project_id, frm, to, channel, exclude_spam, exclude_duplicates, min_weight, subnodes, tax_ver, data_ver)
    cached = graph_cache.get(key)
    if cached is not None:
        return {**cached}
    assignments = load_theme_assignments(db, project_id)
    # dieta text: senza sottotemi e col materializzato disponibile, il fetch non serve "text"
    # (il matching e i sotto-nodi keyword lo richiedono, quindi restano sulle colonne piene)
    cols = _NETWORK_COLUMNS if (subnodes or assignments is None) else _NETWORK_COLUMNS_NOTEXT
    rows = _fetch_rows(db, project_id, frm, to, channel, exclude_spam=exclude_spam,
                       exclude_duplicates=exclude_duplicates, columns=cols)
    result = theme_network(rows, taxonomy, name_by_id, min_weight, include_subnodes=subnodes,
                           assignments=assignments)
    graph_cache.put(key, result)
    return {**result}


@router.get("/projects/{project_id}/analytics/theme-network")
def analytics_theme_network(
    project_id: int,
    frm: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    channel: str | None = Query(None),
    exclude_spam: bool = Query(True),
    exclude_duplicates: bool = Query(True),
    min_weight: int = Query(1, ge=1),
    subnodes: bool = Query(False),
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(get_current_user),
) -> dict:
    _require_project(db, project_id, ctx)
    result = _cached_theme_network(db, project_id, frm, to, channel,
                                   exclude_spam, exclude_duplicates, min_weight, subnodes)
    if result is None:
        return {"nodes": [], "edges": [],
                "stats": {"classified": 0, "multi_theme": 0, "cross_theme_pct": 0.0, "isolated": []},
                "needs_generation": True}
    return {**result, "needs_generation": False}


def _cached_momentum(db: Session, project_id: int, config: dict | None, frm: str | None, to: str | None,
                     channel: str | None, exclude_spam: bool, exclude_duplicates: bool,
                     brand: str | None) -> dict:
    key = _panel_cache_key(db, "momentum", project_id, config,
                           frm, to, channel, exclude_spam, exclude_duplicates, _norm_brand(brand))
    cached = graph_cache.panels.get(key)
    if cached is not None:
        return {**cached}
    ids = _resolve_brand_ids(db, project_id, brand)
    taxonomy, _ = _load_taxonomy(db, project_id)
    # assignments va caricato PRIMA di scegliere le colonne: se il materializzato non e'
    # disponibile (self-heal fallito/stantio — solo scenario di test forzato in pratica),
    # il matching ricade sull'oracolo live che richiede "text" → niente dieta in quel caso.
    assignments = load_theme_assignments(db, project_id) if taxonomy else None
    cols = _MOMENTUM_COLUMNS if (not taxonomy or assignments is not None) else _MENTION_COLUMNS
    # dieta text: momentum non legge mai row["text"] quando il fast-path materializzato e'
    # disponibile (KPI su sentiment/interazioni, matching dal materializzato, diversita' spenta).
    rows = _fetch_rows(db, project_id, frm, to, channel, exclude_spam=exclude_spam,
                       exclude_duplicates=exclude_duplicates, columns=cols, ids=ids)
    days = [r["published_at"][:10] for r in rows if r.get("published_at")]
    eff_start = frm or (min(days) if days else None)
    eff_end = to or (max(days) if days else None)
    prev_rows = None
    if eff_start and eff_end:
        pf, pt = previous_window(eff_start, eff_end)
        prev_rows = _fetch_rows(db, project_id, pf, pt, channel, exclude_spam=exclude_spam,
                                exclude_duplicates=exclude_duplicates, columns=cols, ids=ids)
    kpis = momentum_kpis(rows, prev_rows)
    if not taxonomy:
        result = {"kpis": kpis, "movers": {"rising": [], "falling": []}, "needs_generation": True}
        graph_cache.panels.put(key, result)
        return {**result}
    bd = theme_breakdown(rows, prev_rows, taxonomy, config,
                         assignments=assignments, include_diversity=False)
    result = {"kpis": kpis, "movers": theme_movers(bd), "needs_generation": False}
    graph_cache.panels.put(key, result)
    return {**result}


@router.get("/projects/{project_id}/analytics/momentum")
def analytics_momentum(
    project_id: int,
    frm: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    channel: str | None = Query(None),
    exclude_spam: bool = Query(True),
    exclude_duplicates: bool = Query(True),
    brand: str | None = Query(None),
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(get_current_user),
) -> dict:
    _require_project(db, project_id, ctx)
    config = _get_or_seed_config(db, project_id).config
    return _cached_momentum(db, project_id, config, frm, to, channel,
                            exclude_spam, exclude_duplicates, brand)


def _cached_indices(db: Session, project_id: int, config: dict | None, frm: str | None, to: str | None,
                    channel: str | None, exclude_spam: bool, exclude_duplicates: bool,
                    brand: str | None) -> dict:
    key = _panel_cache_key(db, "indices", project_id, config,
                           frm, to, channel, exclude_spam, exclude_duplicates, _norm_brand(brand))
    cached = graph_cache.panels.get(key)
    if cached is not None:
        return {**cached}
    ids = _resolve_brand_ids(db, project_id, brand)
    result = sql_indices(db, project_id, frm, to, channel, config, exclude_spam=exclude_spam, exclude_duplicates=exclude_duplicates, ids=ids)
    graph_cache.panels.put(key, result)
    return {**result}


@router.get("/projects/{project_id}/analytics/indices")
def analytics_indices(
    project_id: int,
    frm: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    channel: str | None = Query(None),
    exclude_spam: bool = Query(True),
    exclude_duplicates: bool = Query(True),
    brand: str | None = Query(None),
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(get_current_user),
) -> dict:
    _require_project(db, project_id, ctx)
    config = _get_or_seed_config(db, project_id).config
    return _cached_indices(db, project_id, config, frm, to, channel,
                           exclude_spam, exclude_duplicates, brand)


def _cached_executive_summary(db, project_id, config, frm, to, channel,
                              exclude_spam, exclude_duplicates, brand, model,
                              generator, org_id) -> dict:
    key = _panel_cache_key(db, "exec-summary", project_id, config,
                           frm, to, channel, exclude_spam, exclude_duplicates, _norm_brand(brand), model)
    cached = graph_cache.exec_summary.get(key)
    if cached is not None:
        return {**cached}
    # riuso dei pannelli GIÀ cachati (nessun ricalcolo). Il full summary (lite=False) porta
    # weekly_extremes/sentiment_extremes CON tema (esistono solo nel path non-lite). Scelto
    # lite=False di proposito: è la STESSA chiave che l'idratazione full-summary della Dashboard
    # popola già a caldo → nel path comune l'exec-summary la riusa a costo zero. Una variante
    # audience=False/theme=True non sarebbe condivisa con la Dashboard → miss a freddo garantito.
    summary = _cached_summary(db, project_id, config, frm, to, channel,
                              exclude_spam, exclude_duplicates, brand, False)
    momentum = _cached_momentum(db, project_id, config, frm, to, channel,
                                exclude_spam, exclude_duplicates, brand)
    indices = _cached_indices(db, project_id, config, frm, to, channel,
                              exclude_spam, exclude_duplicates, brand)
    filters = {"from": frm, "to": to, "channel": channel, "brand": brand,
               "exclude_spam": exclude_spam, "exclude_duplicates": exclude_duplicates}
    signals = compress_signals(filters=filters, summary=summary, momentum=momentum, indices=indices)
    needs_generation = bool(momentum.get("needs_generation"))
    if not signals_have_data(signals):
        result = {"headline": "Nessun dato per i filtri selezionati.",
                  "bullets": [], "needs_generation": needs_generation}
        graph_cache.exec_summary.put(key, result)
        return {**result}
    out = generator.generate(signals, model=model, db=db, org_id=org_id)
    if not out["headline"] and not out["bullets"]:
        raise HTTPException(status_code=502,
                            detail="Generazione riepilogo non riuscita (risposta LLM non valida).")
    result = {"headline": out["headline"], "bullets": out["bullets"], "needs_generation": needs_generation}
    graph_cache.exec_summary.put(key, result)
    return {**result}


@router.get("/projects/{project_id}/analytics/executive-summary")
def analytics_executive_summary(
    project_id: int,
    frm: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    channel: str | None = Query(None),
    exclude_spam: bool = Query(True),
    exclude_duplicates: bool = Query(True),
    brand: str | None = Query(None),
    model: str | None = Query(None),
    db: Session = Depends(get_db),
    generator: ExecutiveSummaryGenerator = Depends(get_executive_summary_generator),
    ctx: AuthCtx = Depends(get_current_user),
) -> dict:
    _require_project(db, project_id, ctx)
    config = _get_or_seed_config(db, project_id).config
    try:
        return _cached_executive_summary(db, project_id, config, frm, to, channel,
                                         exclude_spam, exclude_duplicates, brand, model,
                                         generator, ctx.org_id)
    except NoProviderConfiguredError:
        raise
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=502,
                            detail="Generazione riepilogo non riuscita (LLM non disponibile o errore).")


@router.get("/projects/{project_id}/analytics/peak-summary")
def peak_summary(
    project_id: int,
    week_start: str = Query(...),
    frm: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    channel: str | None = Query(None),
    exclude_spam: bool = Query(True),
    exclude_duplicates: bool = Query(True),
    model: str | None = Query(None),
    polarity: str | None = Query(None),
    brand: str | None = Query(None),
    db: Session = Depends(get_db),
    generator: PeakSummaryGenerator = Depends(get_peak_summary_generator),
    ctx: AuthCtx = Depends(get_current_user),
) -> dict:
    _require_project(db, project_id, ctx)
    try:
        date.fromisoformat(week_start)
    except ValueError:
        raise HTTPException(status_code=422, detail="week_start non valido (atteso YYYY-MM-DD).")
    if polarity not in (None, "positive", "negative"):
        raise HTTPException(status_code=422, detail="polarity deve essere 'positive' o 'negative'")
    ids = _resolve_brand_ids(db, project_id, brand)
    theme, rows = peak_context(db, project_id, week_start, frm, to, channel,
                               exclude_spam, exclude_duplicates, polarity=polarity, ids=ids)
    if not rows:
        return {"week_start": week_start, "theme": None,
                "summary": "Nessuna conversazione nel periodo."}
    try:
        summary = generator.generate(theme=theme, mentions=rows, model=model,
                                     db=db, org_id=ctx.org_id, polarity=polarity)
    except NoProviderConfiguredError:
        raise
    except Exception:
        raise HTTPException(status_code=502,
                            detail="Sintesi del picco non riuscita (LLM non disponibile o errore).")
    return {"week_start": week_start, "theme": theme, "summary": summary}


@router.get("/projects/{project_id}/analytics/interaction-peak")
def interaction_peak_summary(
    project_id: int,
    week_start: str = Query(...),
    frm: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    channel: str | None = Query(None),
    exclude_spam: bool = Query(True),
    exclude_duplicates: bool = Query(True),
    brand: str | None = Query(None),
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(get_current_user),
) -> dict:
    _require_project(db, project_id, ctx)
    try:
        date.fromisoformat(week_start)
    except ValueError:
        raise HTTPException(status_code=422, detail="week_start non valido (atteso YYYY-MM-DD).")
    config = _get_or_seed_config(db, project_id).config
    key = _panel_cache_key(db, "interaction-peak", project_id, config,
                           frm, to, channel, exclude_spam, exclude_duplicates, _norm_brand(brand), week_start)
    cached = graph_cache.panels.get(key)
    if cached is not None:
        return {**cached}
    ids = _resolve_brand_ids(db, project_id, brand)
    result = {"week_start": week_start,
             **interaction_peak_context(db, project_id, week_start, frm, to, channel, exclude_spam, exclude_duplicates, ids=ids)}
    graph_cache.panels.put(key, result)
    return {**result}


@router.get("/projects/{project_id}/analytics/sentiment-peak")
def sentiment_peak_summary(
    project_id: int,
    week_start: str = Query(...),
    polarity: str = Query(...),
    frm: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    channel: str | None = Query(None),
    exclude_spam: bool = Query(True),
    exclude_duplicates: bool = Query(True),
    brand: str | None = Query(None),
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(get_current_user),
) -> dict:
    _require_project(db, project_id, ctx)
    try:
        date.fromisoformat(week_start)
    except ValueError:
        raise HTTPException(status_code=422, detail="week_start non valido (atteso YYYY-MM-DD).")
    if polarity not in ("positive", "negative"):
        raise HTTPException(status_code=422, detail="polarity deve essere 'positive' o 'negative'")
    config = _get_or_seed_config(db, project_id).config
    key = _panel_cache_key(db, "sentiment-peak", project_id, config,
                           frm, to, channel, exclude_spam, exclude_duplicates, _norm_brand(brand), week_start, polarity)
    cached = graph_cache.panels.get(key)
    if cached is not None:
        return {**cached}
    ids = _resolve_brand_ids(db, project_id, brand)
    result = {"week_start": week_start, "polarity": polarity,
             **sentiment_peak_context(db, project_id, week_start, polarity, frm, to, channel,
                                      exclude_spam, exclude_duplicates, ids=ids)}
    graph_cache.panels.put(key, result)
    return {**result}
