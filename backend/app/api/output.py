from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.ai.digest import build_digest
from app.ai.insight import InsightGenerator, LiteLLMInsightGenerator
from app.api.analytics import _fetch_rows, _get_or_seed_config, _require_project
from app.db import get_db
from app.models import AiInsight
from app.schemas.output import InsightOut

router = APIRouter(tags=["output"])


def get_insight_generator() -> InsightGenerator:
    return LiteLLMInsightGenerator()


def _insight_out(row: AiInsight) -> InsightOut:
    return InsightOut(
        content=row.content, filters=row.filters,
        created_at=row.created_at.isoformat() if row.created_at else None,
    )


@router.post("/projects/{project_id}/insight", response_model=InsightOut)
def generate_insight(
    project_id: int,
    frm: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    channel: str | None = Query(None),
    db: Session = Depends(get_db),
    generator: InsightGenerator = Depends(get_insight_generator),
) -> InsightOut:
    _require_project(db, project_id)
    config = _get_or_seed_config(db, project_id).config
    rows = _fetch_rows(db, project_id, frm, to, channel)
    filters = {"from": frm, "to": to, "channel": channel}
    if not rows:
        content = {"summary": "", "themes": [], "anomalies": [], "recommendations": [],
                   "caveats": ["Nessun dato per i filtri selezionati."]}
    else:
        content = generator.generate(build_digest(rows, config))
    existing = db.query(AiInsight).filter(AiInsight.project_id == project_id).first()
    if existing is None:
        existing = AiInsight(project_id=project_id, filters=filters, content=content)
        db.add(existing)
    else:
        existing.filters = filters
        existing.content = content
        db.add(existing)
    db.commit()
    db.refresh(existing)
    return _insight_out(existing)


@router.get("/projects/{project_id}/insight", response_model=InsightOut | None)
def get_insight(project_id: int, db: Session = Depends(get_db)) -> InsightOut | None:
    _require_project(db, project_id)
    row = db.query(AiInsight).filter(AiInsight.project_id == project_id).first()
    return _insight_out(row) if row else None
