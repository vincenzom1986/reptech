from __future__ import annotations

from collections import Counter
from datetime import date, datetime, time, timezone

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session

from app.models import Mention
from app.metrics.insights import week_start, _peaks_from_weeks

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


def _peaks_from_db(db: Session, conds: list, k: float) -> list:
    day = _utc_day_expr(db)
    rows = db.execute(
        select(day.label("day"), Mention.channel.label("ch"), func.count().label("vol"))
        .where(*conds, Mention.published_at.isnot(None)).group_by(day, Mention.channel)
    ).all()
    weeks: dict[str, dict] = {}
    for r in sorted(rows, key=lambda x: x.day):
        w = week_start(r.day)
        b = weeks.setdefault(w, {"volume": 0, "channels": Counter()})
        b["volume"] += int(r.vol)
        if r.ch:
            b["channels"][r.ch] += int(r.vol)
    return _peaks_from_weeks(weeks, k)


def channel_breakdown(db: Session, conds: list) -> list:
    rows = db.execute(
        select(Mention.channel.label("ch"), func.count().label("vol"))
        .where(*conds).group_by(Mention.channel)
    ).all()
    pairs = [(r.ch, int(r.vol)) for r in rows]
    pairs.sort(key=lambda kv: (-kv[1], str(kv[0])))
    return [{"channel": ch, "volume": vol} for ch, vol in pairs]


def top_authors(db: Session, conds: list, top_n: int = 10) -> list:
    rows = db.execute(
        select(
            Mention.author_handle.label("h"),
            func.count().label("vol"),
            func.coalesce(func.sum(func.coalesce(Mention.reach, 0)), 0).label("reach"),
        ).where(*conds, Mention.author_handle.isnot(None)).group_by(Mention.author_handle)
    ).all()
    items = [{"author_handle": r.h, "volume": int(r.vol), "reach": int(r.reach or 0)} for r in rows]
    items.sort(key=lambda a: (-a["reach"], -a["volume"]))
    return items[:top_n]


def top_posts(db: Session, conds: list, top_n: int = 10) -> list:
    rows = db.execute(
        select(
            Mention.id, Mention.author_handle, Mention.text, Mention.reach,
            Mention.engagement, Mention.likes, Mention.published_at,
        ).where(*conds)
        .order_by(func.coalesce(Mention.reach, 0).desc(), func.coalesce(Mention.engagement, 0.0).desc(), Mention.id)
        .limit(top_n)
    ).all()
    out = []
    for r in rows[:top_n]:
        out.append({
            "id": r.id, "author_handle": r.author_handle, "text": r.text,
            "reach": r.reach, "engagement": r.engagement, "likes": r.likes,
            "published_at": r.published_at.isoformat() if r.published_at is not None else None,
        })
    return out


def temporal(db: Session, conds: list, k: float) -> dict:
    day = _utc_day_expr(db)
    pos = func.sum(case((Mention.sentiment > 0.33, 1), else_=0))
    neg = func.sum(case((Mention.sentiment < -0.33, 1), else_=0))
    neu = func.sum(case(
        (and_(Mention.sentiment.isnot(None), Mention.sentiment <= 0.33, Mention.sentiment >= -0.33), 1),
        else_=0,
    ))
    rows = db.execute(
        select(
            day.label("day"),
            func.count().label("vol"),
            func.coalesce(func.sum(case((Mention.sentiment.isnot(None), Mention.sentiment), else_=0.0)), 0.0).label("sent_sum"),
            func.sum(case((Mention.sentiment.isnot(None), 1), else_=0)).label("sent_cnt"),
            pos.label("pos"), neg.label("neg"), neu.label("neu"),
        ).where(*conds, Mention.published_at.isnot(None)).group_by(day)
    ).all()
    # ordina per giorno (parità con sorted(...) delle funzioni pure)
    daily = sorted(({"date": r.day, "vol": int(r.vol), "sent_sum": float(r.sent_sum),
                     "sent_cnt": int(r.sent_cnt), "pos": int(r.pos), "neg": int(r.neg), "neu": int(r.neu)}
                    for r in rows), key=lambda d: d["date"])

    trend = [
        {"date": d["date"], "volume": d["vol"],
         "avg_sentiment": round(d["sent_sum"] / d["sent_cnt"], 4) if d["sent_cnt"] else None}
        for d in daily
    ]

    # rollup a settimana (lunedì) in Python
    wk_vol: dict[str, int] = {}
    wk_sent: dict[str, dict] = {}
    for d in daily:
        w = week_start(d["date"])
        wk_vol[w] = wk_vol.get(w, 0) + d["vol"]
        acc = wk_sent.setdefault(w, {"positive": 0, "negative": 0, "neutral": 0})
        acc["positive"] += d["pos"]; acc["negative"] += d["neg"]; acc["neutral"] += d["neu"]
    weekly_trend = [{"week_start": w, "volume": v} for w, v in sorted(wk_vol.items())]
    sentiment_over_time = [
        {"week_start": w, **wk_sent[w]} for w in sorted(wk_sent)
        if (wk_sent[w]["positive"] or wk_sent[w]["negative"] or wk_sent[w]["neutral"])
    ]

    peaks = _peaks_from_db(db, conds, k)
    return {"trend": trend, "weekly_trend": weekly_trend,
            "sentiment_over_time": sentiment_over_time, "peaks": peaks}
