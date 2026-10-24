from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.api.analytics import _require_project, _resolve_brand_ids
from app.api.deps import get_current_user, AuthCtx
from app.db import get_db
from app.metrics.sql_summary import _INTERACTIONS, _summary_where
from app.models import Mention
from app.schemas.mention import MentionOut

router = APIRouter(tags=["mentions"])

UNKNOWN_LABEL = "(sconosciuto)"


def _like_escape(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _validate_day(value: str | None) -> None:
    if value:
        try:
            date.fromisoformat(value)
        except ValueError:
            raise HTTPException(status_code=422, detail="Data non valida (usa AAAA-MM-GG)") from None


@router.get("/projects/{project_id}/mentions", response_model=list[MentionOut])
def list_mentions(
    project_id: int,
    response: Response,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    channel: str | None = Query(None),
    author: str | None = Query(None),
    domain: str | None = Query(None),
    sentiment: str | None = Query(None, pattern="^(pos|neu|neg)$"),
    q: str | None = Query(None),
    order: str = Query("date", pattern="^(date|interactions)$"),
    frm: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    exclude_spam: bool | None = Query(None),
    exclude_duplicates: bool | None = Query(None),
    brand: str | None = Query(None),
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(get_current_user),
) -> list[Mention]:
    """Lista dei post, con filtri opzionali additivi.

    Regola dei default: senza NESSUN filtro la tabella è completa (sezione Dati, come prima).
    Appena è presente un filtro, spam e duplicati sono esclusi come negli endpoint analytics,
    salvo `exclude_spam` / `exclude_duplicates` passati esplicitamente. Così il totale del
    drawer coincide col numero del widget da cui si arriva (stesse soglie, stessi filtri).
    """
    _require_project(db, project_id, ctx)
    _validate_day(frm)
    _validate_day(to)
    filtered = any(v is not None for v in (channel, author, domain, sentiment, q, frm, to, brand))
    spam = exclude_spam if exclude_spam is not None else filtered
    dup = exclude_duplicates if exclude_duplicates is not None else filtered
    ids = _resolve_brand_ids(db, project_id, brand)
    conds = _summary_where(project_id, frm, to, None, spam, dup, ids)
    if channel:
        conds.append(Mention.channel.is_(None) if channel == UNKNOWN_LABEL else Mention.channel == channel)
    if author:
        if author == UNKNOWN_LABEL:
            conds.append(Mention.author_handle.is_(None))
        else:
            conds.append(Mention.author_handle == author)
    if domain:
        conds.append(func.trim(Mention.domain) == domain.strip())
    if sentiment == "pos":
        conds.append(Mention.sentiment > 0.33)
    elif sentiment == "neg":
        conds.append(Mention.sentiment < -0.33)
    elif sentiment == "neu":
        conds.append(and_(Mention.sentiment.isnot(None), Mention.sentiment <= 0.33, Mention.sentiment >= -0.33))
    if q and q.strip():
        conds.append(func.lower(Mention.text).like(f"%{_like_escape(q.strip().lower())}%", escape="\\"))
    total = db.scalar(select(func.count()).select_from(Mention).where(*conds)) or 0
    response.headers["X-Total-Count"] = str(int(total))
    if order == "interactions":
        ordering = (_INTERACTIONS.desc(), Mention.id.desc())
    else:
        ordering = (Mention.published_at.desc().nullslast(), Mention.id.desc())
    stmt = select(Mention).where(*conds).order_by(*ordering).limit(limit).offset(offset)
    return list(db.scalars(stmt))
