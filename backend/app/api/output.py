from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.digest import build_digest
from app.ai.insight import InsightGenerator, LiteLLMInsightGenerator
from app.ai.models import available_models, resolve_default_model
from app.ai.errors import AiUnavailableError
from app.api.analytics import (_EXPORT_COLUMNS, _fetch_rows, _get_or_seed_config, _iter_rows, _rows_stmt,
                               _require_project, _resolve_brand_ids)
from app.ai.policy import require_ai_enabled
from app.ai.usage import ai_context
from app.api.deps import get_current_user, AuthCtx
from app.db import get_db
from app.exports.csv import mentions_csv_iter
from app.exports.excel import mentions_workbook
from app.metrics.aggregate import daily_visibility_components, summarize
from app.metrics.indices import reputational_impact_index, visibility_index
from app.api.themes import _latest_taxonomy
from app.exports.pptx import build_deck
from app.models import AiInsight, Project
from app.schemas.output import InsightOut

from app.ai.policy import ai_enabled  # noqa: E402

router = APIRouter(tags=["output"])


@router.get("/ai/models")
def ai_models(db: Session = Depends(get_db),
              ctx: AuthCtx = Depends(get_current_user)) -> dict:
    if not ai_enabled(db, ctx.org_id):
        return {"default": None, "models": []}
    try:
        default = resolve_default_model(db, ctx.org_id)
    except AiUnavailableError:
        default = None
    return {"default": default, "models": available_models(db, ctx.org_id)}


def get_insight_generator() -> InsightGenerator:
    return LiteLLMInsightGenerator()


def _indices_block(rows: list[dict], config: dict) -> dict:
    vis = visibility_index(daily_visibility_components(rows), config["visibility_weights"])
    rep = reputational_impact_index(rows, config)
    return {"visibility": {"value": vis["value"]},
            "reputational_impact": {"value": rep["value"], "coverage": rep["coverage"]}}


def _mentions_now(db: Session, project_id: int, filters: dict | None) -> int:
    """Mention (non spam, non duplicate) che oggi rispondono ai filtri con cui e' stata fatta la sintesi:
    stessa selezione di `select_insight_input`, ma conta in SQL invece di caricare le righe."""
    f = filters or {}
    stmt = _rows_stmt(project_id, f.get("from"), f.get("to"), f.get("channel"), True, True, ("id",), None)
    return int(db.execute(select(func.count()).select_from(stmt.subquery())).scalar() or 0)


def _insight_out(row: AiInsight, db: Session) -> InsightOut:
    dt = row.created_at
    if dt is not None and dt.tzinfo is not None:
        dt = dt.replace(tzinfo=None)
    saved = (row.filters or {}).get("n_mentions")
    return InsightOut(
        content=row.content, filters=row.filters,
        created_at=dt.isoformat() if dt is not None else None,
        mentions_saved=saved if isinstance(saved, int) else None,
        mentions_now=_mentions_now(db, row.project_id, row.filters),
    )


def select_insight_input(db: Session, project_id: int, frm: str | None, to: str | None,
                         channel: str | None) -> tuple[list[dict], dict]:
    """(righe, config) della sintesi AI: stessa selezione per l'azione vera e per la stima.
    Nessuna riga → nessuna chiamata LLM. Il digest si costruisce con `build_digest(rows, config)`."""
    config = _get_or_seed_config(db, project_id).config
    rows = _fetch_rows(db, project_id, frm, to, channel)
    return rows, config


@router.post("/projects/{project_id}/insight", response_model=InsightOut)
def generate_insight(
    project_id: int,
    frm: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    channel: str | None = Query(None),
    model: str | None = Query(None),
    db: Session = Depends(get_db),
    generator: InsightGenerator = Depends(get_insight_generator),
    ctx: AuthCtx = Depends(get_current_user),
    _ai: AuthCtx = Depends(require_ai_enabled),
) -> InsightOut:
    _require_project(db, project_id, ctx)
    rows, config = select_insight_input(db, project_id, frm, to, channel)
    filters = {"from": frm, "to": to, "channel": channel, "n_mentions": len(rows)}
    if not rows:
        content = {"summary": "", "themes": [], "anomalies": [], "recommendations": [],
                   "caveats": ["Nessun dato per i filtri selezionati."]}
    else:
        try:
            with ai_context("insight", project_id=project_id, user_id=ctx.user.id):
                content = generator.generate(build_digest(rows, config), model=model,
                                             db=db, org_id=ctx.org_id)
        except AiUnavailableError:
            raise
        except Exception:
            raise HTTPException(status_code=502, detail="Generazione insight non riuscita (LLM non disponibile o errore).")
    existing = db.query(AiInsight).filter(AiInsight.project_id == project_id).first()
    if existing is None:
        existing = AiInsight(project_id=project_id, filters=filters, content=content)
        db.add(existing)
    else:
        existing.filters = filters
        existing.content = content
    db.commit()
    db.refresh(existing)
    return _insight_out(existing, db)


@router.get("/projects/{project_id}/insight", response_model=InsightOut | None)
def get_insight(project_id: int, db: Session = Depends(get_db),
                ctx: AuthCtx = Depends(get_current_user)) -> InsightOut | None:
    _require_project(db, project_id, ctx)
    row = db.query(AiInsight).filter(AiInsight.project_id == project_id).first()
    return _insight_out(row, db) if row else None


@router.get("/projects/{project_id}/export.csv")
def export_csv(
    project_id: int,
    frm: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    channel: str | None = Query(None),
    exclude_spam: bool = Query(True),
    exclude_duplicates: bool = Query(True),
    brand: str | None = Query(None),
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(get_current_user),
) -> StreamingResponse:
    _require_project(db, project_id, ctx)
    ids = _resolve_brand_ids(db, project_id, brand)
    rows = _iter_rows(db, project_id, frm, to, channel, exclude_spam, exclude_duplicates,
                      columns=_EXPORT_COLUMNS, ids=ids)
    return StreamingResponse(
        mentions_csv_iter(rows), media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="project-{project_id}-mentions.csv"'},
    )


@router.get("/projects/{project_id}/export.xlsx")
def export_xlsx(
    project_id: int,
    frm: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    channel: str | None = Query(None),
    exclude_spam: bool = Query(True),
    exclude_duplicates: bool = Query(True),
    brand: str | None = Query(None),
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(get_current_user),
) -> Response:
    _require_project(db, project_id, ctx)
    config = _get_or_seed_config(db, project_id).config
    ids = _resolve_brand_ids(db, project_id, brand)
    rows = _fetch_rows(db, project_id, frm, to, channel, exclude_spam, exclude_duplicates,
                       columns=_EXPORT_COLUMNS, ids=ids)
    data = mentions_workbook(rows, summarize(rows), _indices_block(rows, config))
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="project-{project_id}.xlsx"'},
    )


@router.get("/projects/{project_id}/export.pptx")
def export_pptx(
    project_id: int,
    frm: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    channel: str | None = Query(None),
    exclude_spam: bool = Query(True),
    exclude_duplicates: bool = Query(True),
    brand: str | None = Query(None),
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(get_current_user),
) -> Response:
    project = _require_project(db, project_id, ctx)
    config = _get_or_seed_config(db, project_id).config
    ids = _resolve_brand_ids(db, project_id, brand)
    rows = _fetch_rows(db, project_id, frm, to, channel, exclude_spam, exclude_duplicates, ids=ids)
    insight_row = db.query(AiInsight).filter(AiInsight.project_id == project_id).first()
    tax_row = _latest_taxonomy(db, project_id)
    data = build_deck(
        rows, config, project.name, {"from": frm, "to": to, "channel": channel},
        insight=insight_row.content if insight_row else None,
        taxonomy=tax_row.themes if tax_row else None,
    )
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        headers={"Content-Disposition": f'attachment; filename="project-{project_id}.pptx"'},
    )
