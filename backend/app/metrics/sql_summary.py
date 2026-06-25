from __future__ import annotations

from datetime import date, datetime, time, timezone

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session

from app.models import Mention

# Ibrido interazioni (Onda 4), come app.metrics.aggregate.interactions ma in SQL:
_INTERACTIONS = case(
    (
        or_(Mention.likes.isnot(None), Mention.comments.isnot(None), Mention.shares.isnot(None)),
        func.coalesce(Mention.likes, 0) + func.coalesce(Mention.comments, 0) + func.coalesce(Mention.shares, 0),
    ),
    else_=func.coalesce(Mention.engagement, 0.0),
)


def _summary_where(project_id: int, frm: str | None, to: str | None, channel: str | None) -> list:
    conds = [Mention.project_id == project_id]
    if frm:
        conds.append(Mention.published_at >= datetime.combine(date.fromisoformat(frm), time.min, tzinfo=timezone.utc))
    if to:
        conds.append(Mention.published_at <= datetime.combine(date.fromisoformat(to), time.max, tzinfo=timezone.utc))
    if channel:
        conds.append(Mention.channel == channel)
    return conds


def _utc_day_expr(db: Session):
    """Stringa 'YYYY-MM-DD' della data UTC, equivalente a published_at[:10]."""
    if db.get_bind().dialect.name == "postgresql":
        return func.to_char(func.timezone("UTC", Mention.published_at), "YYYY-MM-DD")
    return func.substr(Mention.published_at, 1, 10)  # SQLite: ISO 'YYYY-MM-DD ...'


def scalars_and_sentiment(db: Session, conds: list) -> dict:
    pos = func.sum(case((Mention.sentiment > 0.33, 1), else_=0))
    neg = func.sum(case((Mention.sentiment < -0.33, 1), else_=0))
    unknown = func.sum(case((Mention.sentiment.is_(None), 1), else_=0))
    neu = func.sum(case(
        (and_(Mention.sentiment.isnot(None), Mention.sentiment <= 0.33, Mention.sentiment >= -0.33), 1),
        else_=0,
    ))
    r = db.execute(
        select(
            func.count().label("n"),
            func.coalesce(func.sum(func.coalesce(Mention.reach, 0)), 0).label("reach"),
            func.coalesce(func.sum(func.coalesce(Mention.engagement, 0.0)), 0.0).label("eng"),
            func.coalesce(func.sum(_INTERACTIONS), 0.0).label("inter"),
            pos.label("pos"), neg.label("neg"), neu.label("neu"), unknown.label("unk"),
        ).where(*conds)
    ).one()
    return {
        "total_mentions": int(r.n),
        "total_reach": int(r.reach or 0),
        "total_engagement": round(float(r.eng or 0.0), 4),
        "total_interactions": round(float(r.inter or 0.0)),
        "sentiment_breakdown": {
            "positive": int(r.pos or 0), "neutral": int(r.neu or 0),
            "negative": int(r.neg or 0), "unknown": int(r.unk or 0),
        },
    }
