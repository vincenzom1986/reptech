from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.analytics import _require_project
from app.api.deps import get_current_user, AuthCtx
from app.db import get_db
from app.models import Mention
from app.schemas.mention import MentionOut

router = APIRouter(tags=["mentions"])


@router.get("/projects/{project_id}/mentions", response_model=list[MentionOut])
def list_mentions(
    project_id: int,
    response: Response,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(get_current_user),
) -> list[Mention]:
    _require_project(db, project_id, ctx)
    total = db.scalar(select(func.count()).select_from(Mention).where(Mention.project_id == project_id)) or 0
    response.headers["X-Total-Count"] = str(int(total))
    stmt = (
        select(Mention)
        .where(Mention.project_id == project_id)
        .order_by(Mention.published_at.desc().nullslast(), Mention.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(db.scalars(stmt))
