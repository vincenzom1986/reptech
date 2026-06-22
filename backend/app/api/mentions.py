from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Mention
from app.schemas.mention import MentionOut

router = APIRouter(tags=["mentions"])


@router.get("/projects/{project_id}/mentions", response_model=list[MentionOut])
def list_mentions(
    project_id: int,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
) -> list[Mention]:
    stmt = (
        select(Mention)
        .where(Mention.project_id == project_id)
        .order_by(Mention.published_at.desc().nullslast(), Mention.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(db.scalars(stmt))
