from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

import logging
import threading

from app.ai.themes import (LiteLLMThemeGenerator, ThemeGenerator, brand_terms, prune_generic_keywords,
                           sample_for_taxonomy)
from app.api.analytics import (_fetch_rows, _get_or_seed_config, _norm_brand, _panel_cache_key,
                               _require_project, _resolve_brand_ids)
from app.ai.policy import require_ai_enabled
from app.ai.usage import ai_context
from app.api.deps import get_current_user, AuthCtx
from app.ai.models import resolve_default_model
from app.ai.errors import AiUnavailableError
from app.config import settings
from app.db import get_db
from app.metrics import graph_cache
from app.metrics.insights import is_noise_post, previous_window
from app.metrics.sql_summary import _INTERACTIONS, _summary_where
from app.metrics.theme_manual import (ManualThemesError, coverage_preview, manual_warnings,
                                      normalize_manual_taxonomy, suggest_keywords, text_sample)
from app.metrics import discovery, theme_store
from app.metrics.theme_store import (load_theme_assignments, rebuild_assignments, rebuild_in_progress,
                                     store_is_valid)
from app.metrics.themes import mentions_for_theme, theme_breakdown
from app.models import Mention, MentionTheme, ProjectThemes

router = APIRouter(tags=["themes"])
logger = logging.getLogger(__name__)

# Dieta colonne (C-beta perf #2): theme_breakdown/_theme_metrics leggono SOLO queste 8
# colonne (id=fast-path materializzato; text=fallback live + diversita'; author_handle=
# diversita'; sentiment/reach/engagement/channel/published_at=metriche/finestra date).
# Evita le altre 16 colonne di _MENTION_COLUMNS: su 77k il fetch passa da ~56s a ~30s
# (text resta, ma il suo costo di materializzazione scala col numero di colonne caricate).
_THEMES_COLUMNS = ("id", "text", "author_handle", "sentiment", "reach", "engagement",
                   "channel", "published_at")
# Fast path: with the mention_theme store valid the match needs no text and the diversity
# counts distinct `text_sig` instead of distinct lowered texts (same result by construction).
_THEMES_COLUMNS_SIG = ("id", "text_sig", "author_handle", "sentiment", "reach", "engagement",
                       "channel", "published_at")


def get_theme_generator() -> ThemeGenerator:
    return LiteLLMThemeGenerator()


def _latest_taxonomy(db: Session, project_id: int) -> ProjectThemes | None:
    return (
        db.query(ProjectThemes)
        .filter(ProjectThemes.project_id == project_id)
        .order_by(ProjectThemes.created_at.desc(), ProjectThemes.id.desc())
        .first()
    )


def theme_exclude_terms(db: Session, project_id: int) -> tuple[list[dict], list[str]]:
    """(brand tracciati, termini da non usare come keyword) della generazione temi."""
    tracked = _get_or_seed_config(db, project_id).config.get("tracked_brands") or []
    return tracked, sorted(brand_terms(tracked))


def select_theme_sample(db: Session, project_id: int, exclude_spam: bool = True,
                        exclude_duplicates: bool = True) -> tuple[list[dict], list[dict], list[dict], list[str]]:
    """(righe, campione per l'LLM, brand tracciati, termini esclusi) della generazione temi: stessa
    selezione per l'azione vera e per la stima del costo. Tassonomia globale, stabile tra filtri."""
    rows = _fetch_rows(db, project_id, None, None, None, exclude_spam=exclude_spam, exclude_duplicates=exclude_duplicates)
    if not rows:
        return rows, [], [], []
    sample = sample_for_taxonomy(rows)
    tracked, exclude_terms = theme_exclude_terms(db, project_id)
    return rows, sample, tracked, exclude_terms


@router.post("/projects/{project_id}/themes/generate")
def generate_themes(
    project_id: int,
    model: str | None = Query(None),
    exclude_spam: bool = Query(True),
    exclude_duplicates: bool = Query(True),
    db: Session = Depends(get_db),
    generator: ThemeGenerator = Depends(get_theme_generator),
    ctx: AuthCtx = Depends(get_current_user),
    _ai: AuthCtx = Depends(require_ai_enabled),
) -> dict:
    _require_project(db, project_id, ctx)
    rows, sample, tracked, exclude_terms = select_theme_sample(db, project_id, exclude_spam, exclude_duplicates)
    if not rows:
        raise HTTPException(status_code=422, detail="Nessun dato per generare i temi.")
    try:
        with ai_context("themes", project_id=project_id, user_id=ctx.user.id):
            taxonomy = generator.generate(sample, model=model, db=db, org_id=ctx.org_id,
                                          exclude_terms=exclude_terms)
    except AiUnavailableError:
        raise
    except Exception:
        raise HTTPException(status_code=502, detail="Generazione temi non riuscita (LLM non disponibile o errore).")
    taxonomy, generic_dropped = prune_generic_keywords(taxonomy, sample, tracked,
                                                       corpus_texts=[r.get("text") or "" for r in rows])
    if generic_dropped:
        logger.info("themes: progetto %s, keyword scartate perché generiche/brand: %s", project_id, generic_dropped)
    if not taxonomy:
        raise HTTPException(status_code=502, detail="Nessun tema prodotto dal modello.")
    try:
        used_model = model or resolve_default_model(db, ctx.org_id)
    except AiUnavailableError:
        used_model = model or settings.llm_model
    row = ProjectThemes(project_id=project_id, themes=taxonomy,
                        sample_size=len(sample), model=used_model,
                        meta={"generic_keywords_dropped": generic_dropped})
    db.add(row); db.commit(); db.refresh(row)
    from app.metrics.theme_store import rebuild_assignments
    rebuild_assignments(db, project_id, taxonomy, row)
    dt = row.created_at
    if dt is not None and dt.tzinfo is not None:
        dt = dt.replace(tzinfo=None)
    return {"themes": taxonomy,
            "generated_at": dt.isoformat() if dt is not None else None,
            "model": row.model, "sample_size": row.sample_size,
            "generic_keywords_dropped": generic_dropped}


def _cached_themes(db: Session, project_id: int, tax_row: ProjectThemes, config: dict | None,
                   frm: str | None, to: str | None, channel: str | None,
                   exclude_spam: bool, exclude_duplicates: bool, brand: str | None = None) -> dict:
    key = _panel_cache_key(db, "themes", project_id, config,
                           frm, to, channel, exclude_spam, exclude_duplicates, _norm_brand(brand))
    cached = graph_cache.panels.get(key)
    if cached is not None:
        return {**cached}
    if rebuild_in_progress(db, project_id):
        return _rebuilding_themes_payload(tax_row, config)  # risposta ridotta: MAI in cache
    ids = _resolve_brand_ids(db, project_id, brand)
    assignments = load_theme_assignments(db, project_id)
    cols = _THEMES_COLUMNS_SIG if assignments is not None else _THEMES_COLUMNS
    rows = _fetch_rows(db, project_id, frm, to, channel, exclude_spam=exclude_spam, exclude_duplicates=exclude_duplicates, columns=cols, ids=ids)
    prev_rows = None
    days = [r["published_at"][:10] for r in rows if r.get("published_at")]
    eff_start = frm or (min(days) if days else None)
    eff_end = to or (max(days) if days else None)
    if eff_start and eff_end:
        pf, pt = previous_window(eff_start, eff_end)
        prev_rows = _fetch_rows(db, project_id, pf, pt, channel, exclude_spam=exclude_spam, exclude_duplicates=exclude_duplicates, columns=cols, ids=ids)
    result = theme_breakdown(rows, prev_rows, tax_row.themes, config, assignments=assignments, explain=True)
    result["needs_generation"] = False
    result["meta"] = _themes_meta(tax_row, config)
    graph_cache.panels.put(key, result)
    return {**result}


def _themes_meta(tax_row: ProjectThemes, config: dict | None) -> dict:
    dt = tax_row.created_at
    if dt is not None and dt.tzinfo is not None:
        dt = dt.replace(tzinfo=None)
    return {
        "generated_at": dt.isoformat() if dt is not None else None,
        "model": tax_row.model, "count": len(tax_row.themes),
        "focus": ((config or {}).get("weak_signal") or {}).get("focus", "emergent"),
        "sample_size": tax_row.sample_size,
        "generic_keywords_dropped": (tax_row.meta or {}).get("generic_keywords_dropped") or [],
        "source": _taxonomy_source(tax_row),
        "edited_from": (tax_row.meta or {}).get("edited_from"),
        "warnings": (tax_row.meta or {}).get("warnings") or [],
    }


def _rebuilding_themes_payload(tax_row: ProjectThemes, config: dict | None) -> dict:
    """GET /themes mentre lo store si ricalcola: nomi/parole dalla tassonomia, nessun conteggio."""
    return {"needs_generation": False, "rebuilding": True,
            "themes": [{"id": t["id"], "name": t.get("name", t["id"]),
                        "description": t.get("description", ""), "keywords": list(t.get("keywords", []))}
                       for t in tax_row.themes],
            "classified": 0, "unclassified": 0, "total": 0, "meta": _themes_meta(tax_row, config)}


@router.get("/projects/{project_id}/themes")
def get_themes(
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
    tax_row = _latest_taxonomy(db, project_id)
    if tax_row is None:
        return {"needs_generation": True, "themes": [], "classified": 0,
                "unclassified": 0, "total": 0, "meta": None}
    config = _get_or_seed_config(db, project_id).config
    return _cached_themes(db, project_id, tax_row, config, frm, to, channel,
                          exclude_spam, exclude_duplicates, brand)


# --- Temi manuali (AI opzionale F3) ---------------------------------------------------------
# Ogni salvataggio scrive una riga ProjectThemes NUOVA (le righe AI restano come storico):
# tax_ver = max(ProjectThemes.id) e lo store mention_theme (tax_ref + marker) si invalidano da soli.
# Il ricalcolo dello store legge tutti i testi (minuti su 77k righe) e gira in un thread.
_SESSION_FACTORY = None              # i test lo puntano al loro engine
_REBUILDING = theme_store._REBUILDING  # stesso oggetto: id ProjectThemes con ricalcolo in corso


def _session_factory():
    if _SESSION_FACTORY is not None:
        return _SESSION_FACTORY
    from app.db import SessionLocal
    return SessionLocal


def _spawn(target) -> None:          # seam: i test lo rendono inline/no-op
    threading.Thread(target=target, daemon=True).start()


def _taxonomy_source(tax_row: ProjectThemes | None) -> str | None:
    if tax_row is None:
        return None
    return (tax_row.meta or {}).get("source") or "ai"


def _rebuild_job(project_id: int, tax_id: int) -> None:
    """Ricalcola lo store per la riga `tax_id`, se è ancora l'ultima (sessione propria)."""
    rebuilt = False
    try:
        # Un job alla volta per progetto (due salvataggi ravvicinati bloccherebbero righe
        # taxonomy DIVERSE e la UNIQUE di mention_theme ignora tax_ref). "Sono ancora l'ultima?"
        # si controlla DOPO aver preso il lock, prima del lavoro pesante.
        with theme_store.project_rebuild_lock(project_id):
            with _session_factory()() as s:
                latest = _latest_taxonomy(s, project_id)
                if latest is None or latest.id != tax_id:
                    return  # superata da un salvataggio più recente: ci pensa il suo job
                rebuild_assignments(s, project_id, latest.themes, latest)
                rebuilt = True
    except Exception:
        logger.exception("themes: ricalcolo store non riuscito (progetto %s, tassonomia %s)",
                         project_id, tax_id)
    finally:
        theme_store.unmark_rebuilding(tax_id)
    if rebuilt:  # flag già tolto: il warmer non trova la tassonomia "in ricalcolo"
        try:
            from app.metrics import warmer
            warmer.enqueue(project_id, "themes")
        except Exception:
            logger.exception("themes: warmer non accodato (progetto %s)", project_id)


def _validated_manual(payload: Any, previous: ProjectThemes | None) -> list[dict]:
    try:
        return normalize_manual_taxonomy(payload.get("themes") if isinstance(payload, dict) else None,
                                         previous.themes if previous is not None else None)
    except ManualThemesError as e:
        raise HTTPException(status_code=422, detail={"message": str(e), "errors": e.errors})


@router.put("/projects/{project_id}/themes/manual")
def save_manual_themes(
    project_id: int,
    payload: dict[str, Any] = Body(default_factory=dict),
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(get_current_user),
) -> dict:
    """Salva temi scritti a mano. Stessi permessi di POST /themes/generate, nessuna AI."""
    _require_project(db, project_id, ctx)
    previous = _latest_taxonomy(db, project_id)
    taxonomy = _validated_manual(payload, previous)
    tracked = _get_or_seed_config(db, project_id).config.get("tracked_brands") or []
    sample, _exact = text_sample(db, project_id)   # campione LIMITATO (mai tutti i testi), in cache
    warnings = manual_warnings(taxonomy, tracked, sample_texts=[r["text"] for r in sample])
    edited_from = previous.id if previous is not None else None
    row = ProjectThemes(project_id=project_id, themes=taxonomy, sample_size=None, model=None,
                        meta={"source": "manual", "edited_from": edited_from, "warnings": warnings})
    db.add(row)
    db.flush()
    tax_id = row.id
    # segnato PRIMA del commit: nessun lettore vede la riga nuova senza il flag e si mette
    # a ricostruire lo store dentro la propria richiesta
    theme_store.mark_rebuilding(tax_id)
    try:
        db.commit()
    except Exception:
        theme_store.unmark_rebuilding(tax_id)
        raise
    # La riga è salvata: da qui in poi il flag va SEMPRE tolto se il job non parte, altrimenti
    # /themes, lens, grafo e momentum resterebbero in risposta ridotta fino al riavvio.
    started = False
    try:
        try:
            from app.security import audit
            audit.record(db, "themes.manual_save", user=ctx.user,
                         detail={"project_id": project_id, "tax_id": tax_id, "themes": len(taxonomy),
                                 "keywords": sum(len(t["keywords"]) for t in taxonomy),
                                 "edited_from": edited_from})
        except Exception:
            logger.warning("themes: evento di registro non scritto (progetto %s, tassonomia %s)",
                           project_id, tax_id, exc_info=True)
        _spawn(lambda: _rebuild_job(project_id, tax_id))
        started = True
    except Exception:
        # thread non avviato: lo store si ricostruisce comunque alla prima lettura (self-heal)
        logger.exception("themes: avvio ricalcolo non riuscito (progetto %s)", project_id)
    finally:
        if not started:
            theme_store.unmark_rebuilding(tax_id)
    rebuilding = theme_store.is_marked_rebuilding(tax_id)
    return {"tax_id": tax_id, "themes": taxonomy, "warnings": warnings, "rebuilding": rebuilding}


_SEED_MAX, _SEED_MIN_LEN, _SEED_MAX_LEN = 30, 3, 60


# Suggerimenti e anteprima leggono SOLO il campione limitato dei testi (text_sample), non lo
# store mention_theme: durante un ricalcolo in background rispondono normalmente.
@router.post("/projects/{project_id}/themes/manual/preview")
def preview_manual_themes(
    project_id: int,
    payload: dict[str, Any] = Body(default_factory=dict),
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(get_current_user),
) -> dict:
    """Quante mention classificherebbero questi temi (stessa validazione del PUT, nessun salvataggio)."""
    _require_project(db, project_id, ctx)
    taxonomy = _validated_manual(payload, _latest_taxonomy(db, project_id))
    tracked = _get_or_seed_config(db, project_id).config.get("tracked_brands") or []
    sample, exact = text_sample(db, project_id)
    texts = [r["text"] for r in sample]
    return {**coverage_preview(taxonomy, texts),
            "warnings": manual_warnings(taxonomy, tracked, sample_texts=texts),
            "sample_size": len(sample), "exact": exact}


@router.get("/projects/{project_id}/themes/suggest-keywords")
def suggest_theme_keywords(
    project_id: int,
    seed: str | None = Query(None),
    theme_id: str | None = Query(None),
    limit: int = Query(30, ge=1, le=50),
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(get_current_user),
) -> dict:
    """Parole chiave suggerite dai testi del progetto (campione limitato, nessuna AI).
    `seed` = parole separate da virgola; `theme_id` = usa come seed le parole di quel tema."""
    _require_project(db, project_id, ctx)
    tax_row = _latest_taxonomy(db, project_id)
    seeds = {p.strip().lower() for p in (seed or "").split(",") if p.strip()}
    if len(seeds) > _SEED_MAX or any(not (_SEED_MIN_LEN <= len(x) <= _SEED_MAX_LEN) for x in seeds):
        raise HTTPException(status_code=422, detail=(
            f"Parole di partenza: al massimo {_SEED_MAX}, ciascuna di {_SEED_MIN_LEN}-{_SEED_MAX_LEN} caratteri."))
    if theme_id:
        theme = next((t for t in (tax_row.themes if tax_row else []) if t.get("id") == theme_id), None)
        if theme is None:
            raise HTTPException(status_code=404, detail="Tema non trovato.")
        seeds |= {k.strip().lower() for k in theme.get("keywords", []) if k and k.strip()}
    seed_norm = tuple(sorted(seeds))
    config = _get_or_seed_config(db, project_id).config
    # la chiave contiene tax_ver (parole già usate) e config_hash (brand tracciati)
    key = _panel_cache_key(db, "theme-suggest", project_id, config, seed_norm, limit)
    cached = graph_cache.panels.get(key)
    if cached is not None:
        return {**cached}
    used = {k.lower() for t in (tax_row.themes if tax_row else []) for k in t.get("keywords", []) if k}
    sample, exact = text_sample(db, project_id)
    terms = suggest_keywords([r["text"] for r in sample], list(seed_norm), used, limit=limit,
                             brands=brand_terms((config or {}).get("tracked_brands") or []))
    result = {"terms": terms, "sample_size": len(sample), "exact": exact}
    graph_cache.panels.put(key, result)
    return {**result}


DISCOVERY_SAMPLE_CAP = discovery.SAMPLE_CAP


@router.post("/projects/{project_id}/themes/discover")
def discover_project_themes(
    project_id: int,
    exclude_spam: bool = Query(True),
    exclude_duplicates: bool = Query(True),
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(get_current_user),
) -> dict:
    """Temi e sottotemi PROPOSTI dai testi con sola statistica (nessuna AI, nulla salvato):
    l'utente li porta nell'editor manuale e li salva con ``PUT /themes/manual``."""
    _require_project(db, project_id, ctx)
    config = _get_or_seed_config(db, project_id).config or {}
    # config_hash copre i brand tracciati (esclusi dai temi), data_ver gli import
    key = _panel_cache_key(db, "theme-discover", project_id, config, exclude_spam, exclude_duplicates)
    cached = graph_cache.panels.get(key)
    if cached is not None:
        return {**cached}
    rows, exact = discovery.discovery_sample(db, project_id, exclude_spam=exclude_spam,
                                             exclude_duplicates=exclude_duplicates,
                                             cap=DISCOVERY_SAMPLE_CAP)
    found = discovery.discover_themes([r["text"] for r in rows],
                                      brand_terms=brand_terms(config.get("tracked_brands") or []))
    result = {"sample": found["sample"], "exact": exact, "themes": found["themes"],
              "coverage_total": found["coverage_total"], "method": "statistical"}
    graph_cache.panels.put(key, result)
    return {**result}


@router.get("/projects/{project_id}/themes/status")
def themes_status(project_id: int, db: Session = Depends(get_db),
                  ctx: AuthCtx = Depends(get_current_user)) -> dict:
    _require_project(db, project_id, ctx)
    tax_row = _latest_taxonomy(db, project_id)
    if tax_row is None:
        return {"has_taxonomy": False, "source": None, "store_valid": False, "rebuilding": False}
    rebuilding = theme_store.is_marked_rebuilding(tax_row.id)
    return {"has_taxonomy": True, "source": _taxonomy_source(tax_row),
            "store_valid": store_is_valid(db, project_id, tax_row), "rebuilding": rebuilding}


_EXAMPLES_PER_THEME = 3
_EXAMPLES_CANDIDATES = 12   # top by interactions per theme, from which the noise filter picks 3
_EXAMPLE_TEXT_MAX = 160
_EXAMPLE_COLS = ("id", "author_handle", "text", "channel", "published_at", "url", "domain")


def _short(text: str | None) -> str:
    t = " ".join((text or "").split())
    return t if len(t) <= _EXAMPLE_TEXT_MAX else t[:_EXAMPLE_TEXT_MAX].rstrip() + "…"


def _theme_examples_payload(db: Session, project_id: int, frm: str | None, to: str | None,
                            channel: str | None, exclude_spam: bool, exclude_duplicates: bool,
                            ids: list[int] | None) -> dict:
    """Up to 3 example posts per theme: the most interacted non-noise ones (noise only as a fallback).
    One windowed query over the materialized mention_theme store on narrow columns; `text` is read
    only for the few selected candidates."""
    tax_row = _latest_taxonomy(db, project_id)
    if tax_row is None:
        return {"examples": {}}
    if rebuild_in_progress(db, project_id):  # non attendere il job: risposta ridotta, mai in cache
        return {"examples": {t["id"]: [] for t in tax_row.themes}, "rebuilding": True}
    if not store_is_valid(db, project_id, tax_row):
        load_theme_assignments(db, project_id)  # same lazy self-heal /themes performs
        if not store_is_valid(db, project_id, tax_row):
            return {"examples": {tid: [] for tid in (t["id"] for t in tax_row.themes)}}
    conds = _summary_where(project_id, frm, to, channel, exclude_spam, exclude_duplicates, ids=ids)
    inter = _INTERACTIONS.label("inter")
    ranked = (
        select(MentionTheme.theme_id.label("theme_id"), Mention.id.label("mid"), inter,
               func.row_number().over(partition_by=MentionTheme.theme_id,
                                      order_by=(_INTERACTIONS.desc(), Mention.id.desc())).label("rn"))
        .join(Mention, Mention.id == MentionTheme.mention_id)
        .where(MentionTheme.project_id == project_id, MentionTheme.tax_ref == tax_row.id, *conds)
        .subquery()
    )
    top = db.execute(select(ranked.c.theme_id, ranked.c.mid, ranked.c.inter, ranked.c.rn)
                     .where(ranked.c.rn <= _EXAMPLES_CANDIDATES)).all()
    mids = sorted({r.mid for r in top})
    rows_by_id: dict[int, dict] = {}
    if mids:
        cols = [getattr(Mention, c) for c in _EXAMPLE_COLS]
        for rec in db.execute(select(*cols).where(Mention.id.in_(mids))):
            d = _row_to_dict_cols(rec, _EXAMPLE_COLS)
            rows_by_id[d["id"]] = d
    out: dict[str, list[dict]] = {t["id"]: [] for t in tax_row.themes}
    grouped: dict[str, list] = {}
    for r in sorted(top, key=lambda r: (r.theme_id, r.rn)):
        grouped.setdefault(r.theme_id, []).append(r)
    for tid, items in grouped.items():
        cands = [(rows_by_id[i.mid], i.inter) for i in items if i.mid in rows_by_id]
        clean = [c for c in cands if not is_noise_post(c[0])]
        for row, it in (clean or cands)[:_EXAMPLES_PER_THEME]:
            out[tid].append({
                "id": row["id"], "author_handle": row["author_handle"], "text": _short(row["text"]),
                "channel": row["channel"], "published_at": row["published_at"], "url": row["url"],
                "interactions": round(float(it or 0)),
            })
    return {"examples": out}


@router.get("/projects/{project_id}/themes/examples")
def theme_examples(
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
    tax_row = _latest_taxonomy(db, project_id)
    if tax_row is None:
        return {"examples": {}}
    config = _get_or_seed_config(db, project_id).config
    key = _panel_cache_key(db, "theme-examples", project_id, config,
                           frm, to, channel, exclude_spam, exclude_duplicates, _norm_brand(brand))
    cached = graph_cache.panels.get(key)
    if cached is not None:
        return {**cached}
    ids = _resolve_brand_ids(db, project_id, brand)
    result = _theme_examples_payload(db, project_id, frm, to, channel, exclude_spam, exclude_duplicates, ids)
    if not result.get("rebuilding"):
        graph_cache.panels.put(key, result)
    return {**result}


_MENTIONS_CAP = 50
_MENTION_COLS = ("id", "author_handle", "text", "channel", "sentiment", "published_at", "url")


def _escape_like(s: str) -> str:
    return s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


@router.get("/projects/{project_id}/themes/{theme_id}/mentions")
def theme_mentions(
    project_id: int,
    theme_id: str,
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
    ids = _resolve_brand_ids(db, project_id, brand)
    return _theme_mentions_payload(db, project_id, theme_id, frm, to, channel,
                                   exclude_spam, exclude_duplicates, ids)


def _row_to_dict(rec) -> dict:
    r = dict(zip(_MENTION_COLS, rec))
    dt = r["published_at"]
    if dt is not None and dt.tzinfo is not None:
        dt = dt.replace(tzinfo=None)
    r["published_at"] = dt.isoformat() if dt is not None else None
    return r


def _row_to_dict_cols(rec, cols: tuple[str, ...]) -> dict:
    r = dict(zip(cols, rec))
    dt = r.get("published_at")
    if dt is not None and dt.tzinfo is not None:
        dt = dt.replace(tzinfo=None)
    r["published_at"] = dt.isoformat() if dt is not None else None
    return r


def _theme_mentions_payload(db: Session, project_id: int, theme_id: str,
                            frm: str | None = None, to: str | None = None, channel: str | None = None,
                            exclude_spam: bool = True, exclude_duplicates: bool = True,
                            ids: list[int] | None = None, use_store: bool | None = None) -> dict:
    tax_row = _latest_taxonomy(db, project_id)
    if tax_row is None:
        raise HTTPException(status_code=404, detail="Nessuna tassonomia per il progetto.")
    theme = next((t for t in tax_row.themes if t.get("id") == theme_id), None)
    if theme is None:
        raise HTTPException(status_code=404, detail="Tema non trovato.")
    name = theme.get("name", theme_id)
    keywords = [k for k in theme.get("keywords", []) if k]
    if not keywords:
        return {"theme_id": theme_id, "theme_name": name, "total": 0, "mentions": []}

    conds = _summary_where(project_id, frm, to, channel, exclude_spam, exclude_duplicates, ids=ids)
    cols = [getattr(Mention, c) for c in _MENTION_COLS]
    if use_store is None:
        use_store = store_is_valid(db, project_id, tax_row)
    if use_store:
        # mention_theme is written by the same assign_themes matcher: same ids as the live
        # path, but the page is selected in SQL and `text` is fetched only for it.
        in_theme = select(MentionTheme.mention_id).where(
            MentionTheme.project_id == project_id, MentionTheme.tax_ref == tax_row.id,
            MentionTheme.theme_id == theme_id)
        total = db.execute(select(func.count()).select_from(Mention)
                           .where(*conds, Mention.id.in_(in_theme))).scalar() or 0
        page = db.execute(select(*cols).where(*conds, Mention.id.in_(in_theme))
                          .order_by(Mention.published_at.desc().nulls_last(), Mention.id.desc())
                          .limit(_MENTIONS_CAP))
        return {"theme_id": theme_id, "theme_name": name, "total": total,
                "mentions": [_row_to_dict(rec) for rec in page]}

    like = or_(*[Mention.text.ilike(f"%{_escape_like(kw)}%", escape="\\") for kw in keywords])
    candidates = [_row_to_dict(rec) for rec in db.execute(select(*cols).where(*conds, like))]
    matched = mentions_for_theme(candidates, theme)
    matched.sort(key=lambda m: m["published_at"] or "", reverse=True)
    return {"theme_id": theme_id, "theme_name": name, "total": len(matched), "mentions": matched[:_MENTIONS_CAP]}
