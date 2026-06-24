from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.ai.themes import LiteLLMThemeGenerator, ThemeGenerator, sample_for_taxonomy
from app.api.analytics import _fetch_rows, _get_or_seed_config, _require_project
from app.config import settings
from app.db import get_db
from app.metrics.insights import previous_window
from app.metrics.themes import theme_breakdown
from app.models import ProjectThemes

router = APIRouter(tags=["themes"])


def get_theme_generator() -> ThemeGenerator:
    return LiteLLMThemeGenerator()


def _latest_taxonomy(db: Session, project_id: int) -> ProjectThemes | None:
    return (
        db.query(ProjectThemes)
        .filter(ProjectThemes.project_id == project_id)
        .order_by(ProjectThemes.created_at.desc(), ProjectThemes.id.desc())
        .first()
    )


@router.post("/projects/{project_id}/themes/generate")
def generate_themes(
    project_id: int,
    model: str | None = Query(None),
    db: Session = Depends(get_db),
    generator: ThemeGenerator = Depends(get_theme_generator),
) -> dict:
    _require_project(db, project_id)
    rows = _fetch_rows(db, project_id, None, None, None)  # tassonomia globale, stabile tra filtri
    if not rows:
        raise HTTPException(status_code=422, detail="Nessun dato per generare i temi.")
    sample = sample_for_taxonomy(rows)
    try:
        taxonomy = generator.generate(sample, model=model)
    except Exception:
        raise HTTPException(status_code=502, detail="Generazione temi non riuscita (LLM non disponibile o errore).")
    if not taxonomy:
        raise HTTPException(status_code=502, detail="Nessun tema prodotto dal modello.")
    row = ProjectThemes(project_id=project_id, themes=taxonomy,
                        sample_size=len(sample), model=model or settings.llm_model)
    db.add(row); db.commit(); db.refresh(row)
    return {"themes": taxonomy,
            "generated_at": row.created_at.isoformat() if row.created_at else None,
            "model": row.model, "sample_size": row.sample_size}


@router.get("/projects/{project_id}/themes")
def get_themes(
    project_id: int,
    frm: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    channel: str | None = Query(None),
    db: Session = Depends(get_db),
) -> dict:
    _require_project(db, project_id)
    tax_row = _latest_taxonomy(db, project_id)
    if tax_row is None:
        return {"needs_generation": True, "themes": [], "classified": 0,
                "unclassified": 0, "total": 0, "meta": None}
    config = _get_or_seed_config(db, project_id).config
    rows = _fetch_rows(db, project_id, frm, to, channel)
    prev_rows = None
    days = [r["published_at"][:10] for r in rows if r.get("published_at")]
    eff_start = frm or (min(days) if days else None)
    eff_end = to or (max(days) if days else None)
    if eff_start and eff_end:
        pf, pt = previous_window(eff_start, eff_end)
        prev_rows = _fetch_rows(db, project_id, pf, pt, channel)
    result = theme_breakdown(rows, prev_rows, tax_row.themes, config)
    result["needs_generation"] = False
    result["meta"] = {
        "generated_at": tax_row.created_at.isoformat() if tax_row.created_at else None,
        "model": tax_row.model, "count": len(tax_row.themes),
        "focus": (config.get("weak_signal") or {}).get("focus", "emergent"),
    }
    return result
