from __future__ import annotations

from datetime import date, datetime, time, timezone

from sqlalchemy import and_, case, func, select
from sqlalchemy.orm import Session

from app.metrics.sql_summary import _summary_where, _utc_day_expr
from app.models import Mention


def visibility_components(db: Session, conds: list) -> list[dict]:
    day = _utc_day_expr(db)
    rows = db.execute(
        select(
            day.label("day"),
            func.coalesce(func.sum(func.coalesce(Mention.reach, 0)), 0).label("reach"),
            func.count().label("vol"),
            func.coalesce(func.sum(func.coalesce(Mention.author_followers, 0)), 0).label("aud"),
            func.coalesce(func.sum(func.coalesce(Mention.shares, 0)), 0).label("amp"),
        ).where(*conds, Mention.published_at.isnot(None)).group_by(day)
    ).all()
    return sorted(
        ({"date": r.day, "reach": float(r.reach), "volume": int(r.vol),
          "audience": float(r.aud), "amplification": float(r.amp)} for r in rows),
        key=lambda d: d["date"],
    )
