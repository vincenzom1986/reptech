"""«Suggerisci brand»: l'AI propone, il server verifica sui testi del progetto."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.ai.brand_suggest import (BrandSuggester, clean_suggestions, get_brand_suggester,
                                  parse_suggestions)
from app.ai.models import NoProviderConfiguredError
from app.ai.themes import sample_for_taxonomy
from app.api.analytics import (_get_or_seed_config, _panel_cache_key, _require_project,
                               _row_to_dict, _rows_stmt)
from app.api.deps import AuthCtx, require_role
from app.db import get_db
from app.metrics import graph_cache
from app.metrics.brand_store import match_counts
from app.models import Mention

router = APIRouter(prefix="/projects/{project_id}/brands", tags=["brands"])
ADMIN = require_role("admin")

_SAMPLE_CAP = 300
_VERIFY_MAX = 5000


class SuggestBody(BaseModel):
    model: str | None = None


@router.post("/suggest")
def suggest_brands(
    project_id: int,
    body: SuggestBody,
    db: Session = Depends(get_db),
    generator: BrandSuggester = Depends(get_brand_suggester),
    ctx: AuthCtx = Depends(ADMIN),
) -> dict:
    _require_project(db, project_id, ctx)
    config = _get_or_seed_config(db, project_id).config or {}
    key = _panel_cache_key(db, "brand-suggest", project_id, config, body.model or "")
    cached = graph_cache.panels.get(key)
    if cached is not None:
        return {**cached}

    cols = ("id", "text", "sentiment", "reach")
    stmt = (_rows_stmt(project_id, None, None, None, True, True, cols, None)
            .where(Mention.text.isnot(None))
            .order_by(Mention.published_at.desc().nulls_last(), Mention.id.desc())
            .limit(_VERIFY_MAX))
    rows = [r for r in (_row_to_dict(cols, rec) for rec in db.execute(stmt))
            if (r.get("text") or "").strip()]
    if not rows:
        return {"suggestions": [], "checked": 0}

    sample = sample_for_taxonomy(rows, cap=_SAMPLE_CAP)
    try:
        raw = generator.suggest(texts=[r["text"] for r in sample], model=body.model,
                                db=db, org_id=ctx.org_id)
    except NoProviderConfiguredError:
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
