"""«Suggerisci brand»: l'AI propone, il server verifica sui testi del progetto."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.ai.brand_suggest import (BrandSuggester, clean_suggestions, get_brand_suggester,
                                  parse_suggestions)
from app.ai.errors import AiUnavailableError
from app.ai.themes import brand_terms, sample_for_taxonomy
from app.api.analytics import (_get_or_seed_config, _panel_cache_key, _require_project,
                               _row_to_dict, _rows_stmt)
from app.ai.policy import require_ai_enabled
from app.ai.usage import ai_context
from app.api.deps import AuthCtx, require_role
from app.db import get_db
from app.metrics import discovery, graph_cache
from app.metrics.brand_store import match_counts
from app.models import Mention

router = APIRouter(prefix="/projects/{project_id}/brands", tags=["brands"])
ADMIN = require_role("admin")

_SAMPLE_CAP = 300
_VERIFY_MAX = 5000


class SuggestBody(BaseModel):
    model: str | None = None


def brand_suggest_cache_key(db: Session, project_id: int, config: dict, model: str | None):
    """Chiave di cache del suggerimento: con un risultato in cache l'azione NON chiama l'LLM."""
    return _panel_cache_key(db, "brand-suggest", project_id, config, model or "")


def select_brand_sample(db: Session, project_id: int) -> tuple[list[dict], list[dict]]:
    """(righe da verificare, campione per l'LLM): stessa selezione per l'azione vera e la stima."""
    cols = ("id", "text", "sentiment", "reach")
    stmt = (_rows_stmt(project_id, None, None, None, True, True, cols, None)
            .where(Mention.text.isnot(None))
            .order_by(Mention.published_at.desc().nulls_last(), Mention.id.desc())
            .limit(_VERIFY_MAX))
    rows = [r for r in (_row_to_dict(cols, rec) for rec in db.execute(stmt))
            if (r.get("text") or "").strip()]
    if not rows:
        return rows, []
    return rows, sample_for_taxonomy(rows, cap=_SAMPLE_CAP)


@router.post("/discover")
def discover_project_brands(
    project_id: int,
    exclude_spam: bool = Query(True),
    exclude_duplicates: bool = Query(True),
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(ADMIN),
) -> dict:
    """Brand PROPOSTI dai testi con sola statistica (nessuna AI, nessun costo, nulla salvato).
    Stesso ruolo del suggeritore AI: le proposte finiscono nell'editor dei brand tracciati."""
    _require_project(db, project_id, ctx)
    config = _get_or_seed_config(db, project_id).config or {}
    key = _panel_cache_key(db, "brand-discover", project_id, config, exclude_spam, exclude_duplicates)
    cached = graph_cache.panels.get(key)
    if cached is not None:
        return {**cached}
    rows, exact = discovery.discovery_sample(db, project_id, exclude_spam=exclude_spam,
                                             exclude_duplicates=exclude_duplicates)
    tracked = config.get("tracked_brands") or []
    found = discovery.discover_brands([(r["text"], r["channel"]) for r in rows],
                                      existing=brand_terms(tracked))
    result = {"sample": found["sample"], "exact": exact, "brands": found["brands"],
              "method": "statistical"}
    graph_cache.panels.put(key, result)
    return {**result}


@router.post("/suggest")
def suggest_brands(
    project_id: int,
    body: SuggestBody,
    db: Session = Depends(get_db),
    generator: BrandSuggester = Depends(get_brand_suggester),
    ctx: AuthCtx = Depends(ADMIN),
    _ai: AuthCtx = Depends(require_ai_enabled),
) -> dict:
    _require_project(db, project_id, ctx)
    config = _get_or_seed_config(db, project_id).config or {}
    key = brand_suggest_cache_key(db, project_id, config, body.model)
    cached = graph_cache.panels.get(key)
    if cached is not None:
        return {**cached}

    rows, sample = select_brand_sample(db, project_id)
    if not rows:
        return {"suggestions": [], "checked": 0}

    try:
        with ai_context("brand_suggest", project_id=project_id, user_id=ctx.user.id):
            raw = generator.suggest(texts=[r["text"] for r in sample], model=body.model,
                                    db=db, org_id=ctx.org_id)
    except AiUnavailableError:
        raise
    except Exception:
        raise HTTPException(status_code=502,
                            detail="Suggerimento dei brand non riuscito (AI non disponibile o errore).")

    existing = [b.get("name", "") for b in (config.get("tracked_brands") or [])]
    candidates = clean_suggestions(parse_suggestions(raw), existing)

    counts = match_counts([r["text"] for r in rows], candidates)
    out = [{**c, "sample_mentions": counts[c["name"]]} for c in candidates if counts[c["name"]] > 0]
    result = {"suggestions": out, "checked": len(rows)}
    if candidates:   # una risposta inutilizzabile non va in cache: l'utente deve poter riprovare
        graph_cache.panels.put(key, result)
    return result
