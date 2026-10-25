from __future__ import annotations

from collections import Counter
from datetime import date, datetime, time, timedelta, timezone
from types import SimpleNamespace

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session

from app.models import Mention, ProjectThemes
from app.metrics.insights import week_start, _peaks_from_weeks, _POST_TYPE_ORDER, word_cloud, is_placeholder_handle, is_cms_default_handle, is_noise_post, rank_domains, normalize_media_type, normalize_country, normalize_gender
from app.metrics.indices import normalize_series
from app.metrics.themes import _match, interaction_peak, peak_detail
from app.metrics.age import SOCIAL_CHANNELS

# Ibrido interazioni (Onda 4), come app.metrics.aggregate.interactions ma in SQL:
_INTERACTIONS = case(
    (
        or_(Mention.likes.isnot(None), Mention.comments.isnot(None), Mention.shares.isnot(None)),
        func.coalesce(Mention.likes, 0) + func.coalesce(Mention.comments, 0) + func.coalesce(Mention.shares, 0),
    ),
    else_=func.coalesce(Mention.engagement, 0.0),
)


def _summary_where(project_id: int, frm: str | None, to: str | None, channel: str | None,
                   exclude_spam: bool = True, exclude_duplicates: bool = True,
                   ids: list[int] | None = None) -> list:
    conds = [Mention.project_id == project_id]
    if frm:
        conds.append(Mention.published_at >= datetime.combine(date.fromisoformat(frm), time.min, tzinfo=timezone.utc))
    if to:
        conds.append(Mention.published_at <= datetime.combine(date.fromisoformat(to), time.max, tzinfo=timezone.utc))
    if channel:
        conds.append(Mention.channel == channel)
    if exclude_spam:
        conds.append(Mention.spam.isnot(True))
    if exclude_duplicates:
        conds.append(Mention.is_duplicate.isnot(True))
    if ids is not None:
        conds.append(Mention.id.in_(ids))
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
    pos = func.sum(case((Mention.sentiment > 0.33, 1), else_=0))
    neg = func.sum(case((Mention.sentiment < -0.33, 1), else_=0))
    neu = func.sum(case(
        (and_(Mention.sentiment.isnot(None), Mention.sentiment <= 0.33, Mention.sentiment >= -0.33), 1),
        else_=0,
    ))
    rows = db.execute(
        select(Mention.channel.label("ch"), func.count().label("vol"),
               pos.label("pos"), neg.label("neg"), neu.label("neu"))
        .where(*conds).group_by(Mention.channel)
    ).all()
    items = [
        {"channel": r.ch, "volume": int(r.vol),
         "sentiment": {"pos": int(r.pos or 0), "neu": int(r.neu or 0), "neg": int(r.neg or 0)}}
        for r in rows
    ]
    items.sort(key=lambda x: (-x["volume"], str(x["channel"])))
    return items


def _overview_from_daily(drows: list[dict]) -> dict:
    """Aggrega le righe (day, channel, misure) dello store per canale (su TUTTI i
    day incluso il bucket NULL) e produce ESATTAMENTE lo stesso dict del path
    live di sql_overview (stessi round/int/float, stesso sort dei canali)."""
    channels: dict[str | None, dict] = {}
    for r in drows:
        b = channels.setdefault(r["channel"], {
            "vol": 0, "pos": 0, "neu": 0, "neg": 0, "unk": 0,
            "reach": 0, "eng": 0.0, "inter": 0.0,
        })
        b["vol"] += int(r["vol"] or 0)
        b["pos"] += int(r["pos"] or 0)
        b["neu"] += int(r["neu"] or 0)
        b["neg"] += int(r["neg"] or 0)
        b["unk"] += int(r["unk"] or 0)
        b["reach"] += int(r["reach"] or 0)
        b["eng"] += float(r["engagement"] or 0.0)
        b["inter"] += float(r["inter"] or 0.0)
    total_mentions = sum(b["vol"] for b in channels.values())
    total_reach = sum(int(b["reach"]) for b in channels.values())
    total_engagement = round(sum(float(b["eng"]) for b in channels.values()), 4)
    total_interactions = round(sum(float(b["inter"]) for b in channels.values()))
    sentiment_breakdown = {
        "positive": sum(b["pos"] for b in channels.values()),
        "neutral": sum(b["neu"] for b in channels.values()),
        "negative": sum(b["neg"] for b in channels.values()),
        "unknown": sum(b["unk"] for b in channels.values()),
    }
    channels_out = [
        {"channel": ch, "volume": int(b["vol"]),
         "sentiment": {"pos": int(b["pos"]), "neu": int(b["neu"]), "neg": int(b["neg"])}}
        for ch, b in channels.items()
    ]
    channels_out.sort(key=lambda x: (-x["volume"], str(x["channel"])))
    return {
        "total_mentions": total_mentions,
        "total_reach": total_reach,
        "total_engagement": total_engagement,
        "total_interactions": total_interactions,
        "sentiment_breakdown": sentiment_breakdown,
        "channel_breakdown": channels_out,
    }


def sql_overview(db: Session, project_id: int, frm: str | None, to: str | None,
                 channel: str | None, exclude_spam: bool = True, exclude_duplicates: bool = True,
                 ids: list[int] | None = None) -> dict:
    from app.metrics.daily_store import use_metrics_daily, load_daily_rows  # LAZY: evita ciclo daily_store<->sql_summary
    if use_metrics_daily(exclude_spam, exclude_duplicates, ids):
        drows = load_daily_rows(db, project_id, frm, to, channel)
        return _overview_from_daily(drows)
    conds = _summary_where(project_id, frm, to, channel, exclude_spam, exclude_duplicates, ids=ids)
    pos = func.sum(case((Mention.sentiment > 0.33, 1), else_=0))
    neg = func.sum(case((Mention.sentiment < -0.33, 1), else_=0))
    unknown = func.sum(case((Mention.sentiment.is_(None), 1), else_=0))
    neu = func.sum(case(
        (and_(Mention.sentiment.isnot(None), Mention.sentiment <= 0.33, Mention.sentiment >= -0.33), 1),
        else_=0,
    ))
    rows = db.execute(
        select(
            Mention.channel.label("ch"),
            func.count().label("n"),
            func.coalesce(func.sum(func.coalesce(Mention.reach, 0)), 0).label("reach"),
            func.coalesce(func.sum(func.coalesce(Mention.engagement, 0.0)), 0.0).label("eng"),
            func.coalesce(func.sum(_INTERACTIONS), 0.0).label("inter"),
            pos.label("pos"), neg.label("neg"), neu.label("neu"), unknown.label("unk"),
        ).where(*conds).group_by(Mention.channel)
    ).all()
    total_mentions = sum(int(r.n or 0) for r in rows)
    total_reach = sum(int(r.reach or 0) for r in rows)
    total_engagement = round(sum(float(r.eng or 0.0) for r in rows), 4)
    total_interactions = round(sum(float(r.inter or 0.0) for r in rows))
    sentiment_breakdown = {
        "positive": sum(int(r.pos or 0) for r in rows),
        "neutral": sum(int(r.neu or 0) for r in rows),
        "negative": sum(int(r.neg or 0) for r in rows),
        "unknown": sum(int(r.unk or 0) for r in rows),
    }
    channels = [
        {"channel": r.ch, "volume": int(r.n or 0),
         "sentiment": {"pos": int(r.pos or 0), "neu": int(r.neu or 0), "neg": int(r.neg or 0)}}
        for r in rows
    ]
    channels.sort(key=lambda x: (-x["volume"], str(x["channel"])))
    return {
        "total_mentions": total_mentions,
        "total_reach": total_reach,
        "total_engagement": total_engagement,
        "total_interactions": total_interactions,
        "sentiment_breakdown": sentiment_breakdown,
        "channel_breakdown": channels,
    }


def top_authors(db: Session, conds: list, top_n: int = 10) -> list:
    rows = db.execute(
        select(
            Mention.author_handle.label("h"),
            func.count().label("vol"),
            func.coalesce(func.sum(func.coalesce(Mention.reach, 0)), 0).label("reach"),
        ).where(*conds, Mention.author_handle.isnot(None)).group_by(Mention.author_handle)
    ).all()
    items = [{"author_handle": r.h, "volume": int(r.vol), "reach": int(r.reach or 0)}
             for r in rows if not is_placeholder_handle(r.h)]
    items.sort(key=lambda a: (-a["reach"], -a["volume"]))
    return items[:top_n]


_TOP_POSTS_CANDIDATE_FACTOR = 5


def top_posts(db: Session, conds: list, top_n: int = 10) -> list:
    # Noise (CMS signatures, spam domains) is filtered in Python like the pure path, so the
    # query fetches a wider ranked window; if every candidate in the window is noise the
    # window itself is returned, mirroring the pure fallback.
    rows = db.execute(
        select(
            Mention.id, Mention.author_handle, Mention.text, Mention.reach,
            Mention.engagement, Mention.likes, Mention.published_at, Mention.domain,
        ).where(*conds)
        .order_by(func.coalesce(Mention.reach, 0).desc(), func.coalesce(Mention.engagement, 0.0).desc(), Mention.id)
        .limit(top_n * _TOP_POSTS_CANDIDATE_FACTOR)
    ).all()
    clean = [r for r in rows if not is_noise_post(
        {"author_handle": r.author_handle, "domain": r.domain, "text": r.text})]
    out = []
    for r in (clean or rows)[:top_n]:
        dt = r.published_at
        if dt is not None and dt.tzinfo is not None:
            dt = dt.replace(tzinfo=None)
        out.append({
            "id": r.id, "author_handle": r.author_handle, "text": r.text,
            "reach": r.reach, "engagement": r.engagement, "likes": r.likes,
            "published_at": dt.isoformat() if dt is not None else None,
        })
    return out


def temporal(db: Session, conds: list, k: float, daily_rows: list[dict] | None = None) -> dict:
    if daily_rows is not None:
        # Bucket day=NULL escluso: parita' col predicato live published_at.isnot(None).
        rows = [
            SimpleNamespace(day=r["day"], ch=r["channel"], vol=r["vol"],
                            sent_sum=r["sent_sum"], sent_cnt=r["sent_cnt"],
                            pos=r["pos"], neg=r["neg"], neu=r["neu"], inter=r["inter"])
            for r in daily_rows if r["day"] is not None
        ]
    else:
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
                Mention.channel.label("ch"),
                func.count().label("vol"),
                func.coalesce(func.sum(case((Mention.sentiment.isnot(None), Mention.sentiment), else_=0.0)), 0.0).label("sent_sum"),
                func.sum(case((Mention.sentiment.isnot(None), 1), else_=0)).label("sent_cnt"),
                pos.label("pos"), neg.label("neg"), neu.label("neu"),
                func.coalesce(func.sum(_INTERACTIONS), 0).label("inter"),
            ).where(*conds, Mention.published_at.isnot(None)).group_by(day, Mention.channel)
            .order_by(day, Mention.channel)
        ).all()
    daily_by_day: dict[str, dict] = {}
    weeks: dict[str, dict] = {}
    for r in rows:
        d = daily_by_day.setdefault(r.day, {
            "date": r.day, "vol": 0, "sent_sum": 0.0, "sent_cnt": 0,
            "pos": 0, "neg": 0, "neu": 0, "inter": 0.0,
        })
        vol = int(r.vol)
        d["vol"] += vol
        d["sent_sum"] += float(r.sent_sum)
        d["sent_cnt"] += int(r.sent_cnt)
        d["pos"] += int(r.pos or 0)
        d["neg"] += int(r.neg or 0)
        d["neu"] += int(r.neu or 0)
        d["inter"] += float(r.inter or 0.0)

        w = week_start(r.day)
        b = weeks.setdefault(w, {"volume": 0, "channels": Counter()})
        b["volume"] += vol
        if r.ch:
            b["channels"][r.ch] += vol

    # ordina per giorno (parità con sorted(...) delle funzioni pure)
    daily = sorted(daily_by_day.values(), key=lambda d: d["date"])

    trend = [
        {"date": d["date"], "volume": d["vol"],
         "avg_sentiment": round(d["sent_sum"] / d["sent_cnt"], 4) if d["sent_cnt"] else None}
        for d in daily
    ]

    # rollup a settimana (lunedì) in Python
    wk_vol: dict[str, int] = {}
    wk_sent: dict[str, dict] = {}
    wk_inter: dict[str, float] = {}
    for d in daily:
        w = week_start(d["date"])
        wk_vol[w] = wk_vol.get(w, 0) + d["vol"]
        wk_inter[w] = wk_inter.get(w, 0.0) + d["inter"]
        acc = wk_sent.setdefault(w, {"positive": 0, "negative": 0, "neutral": 0})
        acc["positive"] += d["pos"]; acc["negative"] += d["neg"]; acc["neutral"] += d["neu"]
    weekly_trend = [{"week_start": w, "volume": v} for w, v in sorted(wk_vol.items())]
    sentiment_over_time = [
        {"week_start": w, **wk_sent[w]} for w in sorted(wk_sent)
        if (wk_sent[w]["positive"] or wk_sent[w]["negative"] or wk_sent[w]["neutral"])
    ]

    weekly_interactions = [{"week_start": w, "interactions": round(v)} for w, v in sorted(wk_inter.items())]

    peaks = _peaks_from_weeks(weeks, k)
    return {"trend": trend, "weekly_trend": weekly_trend,
            "sentiment_over_time": sentiment_over_time, "peaks": peaks,
            "weekly_interactions": weekly_interactions}


def enriched_top_authors(db: Session, conds: list, top_n: int = 10) -> list:
    pos = func.sum(case((Mention.sentiment > 0.33, 1), else_=0))
    neg = func.sum(case((Mention.sentiment < -0.33, 1), else_=0))
    neu = func.sum(case(
        (and_(Mention.sentiment.isnot(None), Mention.sentiment <= 0.33, Mention.sentiment >= -0.33), 1),
        else_=0,
    ))
    agg = db.execute(
        select(
            Mention.author_handle.label("h"),
            func.count().label("m"),
            pos.label("pos"), neg.label("neg"), neu.label("neu"),
            func.coalesce(func.sum(func.coalesce(Mention.reach, 0)), 0).label("reach"),
            func.coalesce(func.sum(_INTERACTIONS), 0.0).label("inter"),
        ).where(*conds, Mention.author_handle.isnot(None)).group_by(Mention.author_handle)
    ).all()
    authors = [{"author_handle": r.h, "mentions": int(r.m), "pos": int(r.pos or 0),
                "neg": int(r.neg or 0), "neu": int(r.neu or 0),
                "reach_sum": float(r.reach or 0), "int_sum": float(r.inter or 0.0)}
               for r in agg if not is_placeholder_handle(r.h)]
    authors.sort(key=lambda x: (-x["neg"], -x["mentions"]))
    top = authors[:top_n]

    # canale dominante (mode) per i soli top, con tie-break per ordine-riga (id) come Counter
    handles = [a["author_handle"] for a in top]
    ch_by_handle: dict = {}
    if handles:
        ch_rows = db.execute(
            select(Mention.author_handle, Mention.channel)
            .where(*conds, Mention.author_handle.in_(handles)).order_by(Mention.id)
        ).all()
        for h, ch in ch_rows:
            ch_by_handle.setdefault(h, Counter())
            if ch:
                ch_by_handle[h][ch] += 1

    out = []
    for a in top:
        m = a["mentions"]
        counter = ch_by_handle.get(a["author_handle"], Counter())
        out.append({
            "author_handle": a["author_handle"],
            "channel": counter.most_common(1)[0][0] if counter else None,
            "mentions": m, "pos": a["pos"], "neg": a["neg"], "neu": a["neu"],
            "reach_avg": round(a["reach_sum"] / m) if m else 0,
            "interactions_avg": round(a["int_sum"] / m, 2) if m else 0.0,
        })
    return out


def conversation_types(db: Session, conds: list) -> list:
    pos = func.sum(case((Mention.sentiment > 0.33, 1), else_=0))
    neg = func.sum(case((Mention.sentiment < -0.33, 1), else_=0))
    neu = func.sum(case(
        (and_(Mention.sentiment.isnot(None), Mention.sentiment <= 0.33, Mention.sentiment >= -0.33), 1),
        else_=0,
    ))
    pt = func.coalesce(func.nullif(Mention.post_type, ""), "unknown")
    rows = db.execute(
        select(
            pt.label("pt"), func.count().label("vol"),
            pos.label("pos"), neg.label("neg"), neu.label("neu"),
            func.coalesce(func.sum(_INTERACTIONS), 0.0).label("inter"),
        ).where(*conds).group_by(pt)
    ).all()
    total = sum(int(r.vol) for r in rows)
    acc = {r.pt: r for r in rows}
    out = []
    for name in _POST_TYPE_ORDER:
        if name not in acc:
            continue
        r = acc[name]
        vol = int(r.vol)
        out.append({
            "post_type": name, "volume": vol,
            "share": round(vol / total, 4) if total else 0.0,
            "sentiment": {"pos": int(r.pos or 0), "neu": int(r.neu or 0), "neg": int(r.neg or 0)},
            "interactions_total": round(float(r.inter or 0.0)),
            "interactions_avg": round(float(r.inter or 0.0) / vol, 2) if vol else 0.0,
        })
    return out


def _top_theme(rows: list[dict], taxonomy: list[dict] | None, name_by_id: dict,
               assignments: dict[int, list[str]] | None = None) -> str | None:
    if not rows:
        return None
    if taxonomy:
        by_theme, _ = _match(rows, taxonomy, assignments)
        best = max(by_theme, key=lambda tid: len(by_theme[tid])) if by_theme else None
        if best is not None and by_theme.get(best):
            return name_by_id.get(best, best)
    wc = word_cloud(rows, top_n=1)
    return wc[0]["term"] if wc else None


def _peak_week_rows(db: Session, conds: list, week_start_str: str, week_end: str, limit: int | None = None) -> list[dict]:
    frm = datetime.combine(date.fromisoformat(week_start_str), time.min, tzinfo=timezone.utc)
    to = datetime.combine(date.fromisoformat(week_end), time.max, tzinfo=timezone.utc)
    stmt = (
        select(Mention.id, Mention.text, Mention.sentiment, Mention.published_at)
        .where(*conds, Mention.published_at >= frm, Mention.published_at <= to)
    )
    if limit is not None:
        stmt = stmt.limit(limit)
    rows = db.execute(stmt).all()
    result = []
    for r in rows:
        dt = r.published_at
        if dt is not None and dt.tzinfo is not None:
            dt = dt.replace(tzinfo=None)
        result.append({"id": r.id, "text": r.text, "sentiment": r.sentiment,
                       "published_at": dt.isoformat() if dt is not None else None})
    return result


def _load_taxonomy(db: Session, project_id: int):
    tax_row = (
        db.query(ProjectThemes).filter(ProjectThemes.project_id == project_id)
        .order_by(ProjectThemes.created_at.desc(), ProjectThemes.id.desc()).first()
    )
    taxonomy = tax_row.themes if tax_row else None
    name_by_id = {t["id"]: t.get("name", t["id"]) for t in (taxonomy or [])}
    return taxonomy, name_by_id


def _week_end(week_start: str) -> str:
    return (date.fromisoformat(week_start) + timedelta(days=6)).isoformat()


# Cap delle righe usate per rilevare il tema dominante di una settimana estrema:
# il tema dominante è stabile su un campione, evitando di leggere ~15k righe del picco.
_THEME_SAMPLE_CAP = 400


def _weekly_extremes(db: Session, conds: list, weekly_trend: list[dict], taxonomy, name_by_id,
                     assignments: dict[int, list[str]] | None = None) -> dict | None:
    if not weekly_trend:
        return None
    def block(w: dict) -> dict:
        theme = _top_theme(_peak_week_rows(db, conds, w["week_start"], _week_end(w["week_start"]), limit=_THEME_SAMPLE_CAP), taxonomy, name_by_id, assignments=assignments)
        return {"week_start": w["week_start"], "volume": w["volume"], "theme": theme}
    mx = max(weekly_trend, key=lambda w: (w["volume"], w["week_start"]))
    mn = min(weekly_trend, key=lambda w: (w["volume"], w["week_start"]))
    return {"max": block(mx), "min": block(mn)}


def peak_context(db: Session, project_id: int, week_start: str,
                 frm: str | None, to: str | None, channel: str | None,
                 exclude_spam: bool = True, exclude_duplicates: bool = True,
                 polarity: str | None = None, ids: list[int] | None = None) -> tuple[str | None, list[dict]]:
    """Tema dominante + righe campione della settimana del picco (per la sintesi LLM).
    Riusa gli stessi filtri del summary. Con `polarity` filtra alle mention positive
    (sentiment>0.33) o negative (<-0.33). Ritorna (None, []) se nessuna riga."""
    conds = _summary_where(project_id, frm, to, channel, exclude_spam, exclude_duplicates, ids=ids)
    rows = _peak_week_rows(db, conds, week_start, _week_end(week_start), limit=_THEME_SAMPLE_CAP)
    if polarity == "positive":
        rows = [r for r in rows if r.get("sentiment") is not None and r["sentiment"] > 0.33]
    elif polarity == "negative":
        rows = [r for r in rows if r.get("sentiment") is not None and r["sentiment"] < -0.33]
    if not rows:
        return None, []
    taxonomy, name_by_id = _load_taxonomy(db, project_id)
    from app.metrics.theme_store import load_theme_assignments_nowait
    assignments = load_theme_assignments_nowait(db, project_id)
    return _top_theme(rows, taxonomy, name_by_id, assignments=assignments), rows


def _interaction_peak_rows(db: Session, conds: list, week_start_str: str, week_end: str) -> list[dict]:
    frm = datetime.combine(date.fromisoformat(week_start_str), time.min, tzinfo=timezone.utc)
    to = datetime.combine(date.fromisoformat(week_end), time.max, tzinfo=timezone.utc)
    stmt = (
        select(Mention.id, Mention.text, Mention.sentiment, Mention.published_at, Mention.likes,
               Mention.comments, Mention.shares, Mention.engagement, Mention.author_handle,
               Mention.url, Mention.media_type, Mention.domain)
        .where(*conds, Mention.published_at >= frm, Mention.published_at <= to)
    )
    result = []
    for r in db.execute(stmt).all():
        dt = r.published_at
        if dt is not None and dt.tzinfo is not None:
            dt = dt.replace(tzinfo=None)
        result.append({"id": r.id, "text": r.text, "sentiment": r.sentiment,
                       "published_at": dt.isoformat() if dt is not None else None,
                       "likes": r.likes, "comments": r.comments, "shares": r.shares,
                       "engagement": r.engagement, "author_handle": r.author_handle,
                       "url": r.url, "media_type": r.media_type, "domain": r.domain})
    return result


def interaction_peak_context(db: Session, project_id: int, week_start: str,
                             frm: str | None, to: str | None, channel: str | None,
                             exclude_spam: bool = True, exclude_duplicates: bool = True,
                             ids: list[int] | None = None) -> dict:
    conds = _summary_where(project_id, frm, to, channel, exclude_spam, exclude_duplicates, ids=ids)
    rows = _interaction_peak_rows(db, conds, week_start, _week_end(week_start))
    taxonomy, name_by_id = _load_taxonomy(db, project_id)
    from app.metrics.theme_store import load_theme_assignments_nowait
    assignments = load_theme_assignments_nowait(db, project_id)
    return interaction_peak(rows, taxonomy, name_by_id, assignments=assignments)


def sentiment_peak_context(db: Session, project_id: int, week_start: str, polarity: str,
                           frm: str | None, to: str | None, channel: str | None,
                           exclude_spam: bool = True, exclude_duplicates: bool = True,
                           ids: list[int] | None = None) -> dict:
    conds = _summary_where(project_id, frm, to, channel, exclude_spam, exclude_duplicates, ids=ids)
    rows = _interaction_peak_rows(db, conds, week_start, _week_end(week_start))
    if polarity == "positive":
        rows = [r for r in rows if r.get("sentiment") is not None and r["sentiment"] > 0.33]
    elif polarity == "negative":
        rows = [r for r in rows if r.get("sentiment") is not None and r["sentiment"] < -0.33]
    taxonomy, name_by_id = _load_taxonomy(db, project_id)
    from app.metrics.theme_store import load_theme_assignments_nowait
    assignments = load_theme_assignments_nowait(db, project_id)
    return peak_detail(rows, taxonomy, name_by_id, assignments=assignments)


def _sentiment_extremes(db: Session, conds: list, sot: list[dict], taxonomy, name_by_id,
                        assignments: dict[int, list[str]] | None = None) -> dict | None:
    if not sot:
        return None
    def block(w: dict, key: str) -> dict:
        theme = _top_theme(_peak_week_rows(db, conds, w["week_start"], _week_end(w["week_start"]), limit=_THEME_SAMPLE_CAP), taxonomy, name_by_id, assignments=assignments)
        return {"week_start": w["week_start"], "count": w[key], "theme": theme}
    pos = max(sot, key=lambda w: (w["positive"], w["week_start"]))
    neg = max(sot, key=lambda w: (w["negative"], w["week_start"]))
    return {"positive": block(pos, "positive"), "negative": block(neg, "negative")}


def _peaks_without_theme(peaks: list) -> list:
    return [{**p, "top_theme": None} for p in peaks]


def _weekly_extremes_without_theme(weekly_trend: list[dict]) -> dict | None:
    if not weekly_trend:
        return None
    def block(w: dict) -> dict:
        return {"week_start": w["week_start"], "volume": w["volume"], "theme": None}
    mx = max(weekly_trend, key=lambda w: (w["volume"], w["week_start"]))
    mn = min(weekly_trend, key=lambda w: (w["volume"], w["week_start"]))
    return {"max": block(mx), "min": block(mn)}


def _sentiment_extremes_without_theme(sot: list[dict]) -> dict | None:
    if not sot:
        return None
    def block(w: dict, key: str) -> dict:
        return {"week_start": w["week_start"], "count": w[key], "theme": None}
    pos = max(sot, key=lambda w: (w["positive"], w["week_start"]))
    neg = max(sot, key=lambda w: (w["negative"], w["week_start"]))
    return {"positive": block(pos, "positive"), "negative": block(neg, "negative")}


def sql_top_influencers(db: Session, conds: list, top_n: int = 10, w_aud: float = 0.6, w_res: float = 0.4) -> list:
    # GROUP BY sulla COLONNA PIANA author_handle (Postgres-valido).
    # followers: MAX clampato a 0 (NULL → 0, negativo → 0).
    # interactions: SUM ibrido identico a _INTERACTIONS.
    pos = func.sum(case((Mention.sentiment > 0.33, 1), else_=0))
    neg = func.sum(case((Mention.sentiment < -0.33, 1), else_=0))
    neu = func.sum(case(
        (and_(Mention.sentiment.isnot(None), Mention.sentiment <= 0.33, Mention.sentiment >= -0.33), 1),
        else_=0,
    ))
    rows = db.execute(
        select(
            Mention.author_handle.label("h"),
            func.max(case((Mention.author_followers > 0, Mention.author_followers), else_=0)).label("followers_max"),
            func.coalesce(func.sum(_INTERACTIONS), 0.0).label("inter_sum"),
            func.count().label("posts"),
            pos.label("pos"), neg.label("neg"), neu.label("neu"),
        ).where(*conds)
        .group_by(Mention.author_handle)
    ).all()
    # Filtra placeholder in Python (come la pura)
    data = []
    for r in rows:
        key = r.h or "(sconosciuto)"
        if is_placeholder_handle(key):
            continue
        data.append({
            "author_handle": key,
            "followers": float(r.followers_max or 0),
            "interactions": float(r.inter_sum or 0.0),
            "posts": int(r.posts),
            "pos": int(r.pos or 0),
            "neg": int(r.neg or 0),
            "neu": int(r.neu or 0),
        })
    # Normalizza e calcola impact con codice IDENTICO alla pura
    if not data:
        return []
    norm_f = normalize_series([d["followers"] for d in data])
    norm_i = normalize_series([d["interactions"] for d in data])
    out = []
    for i, d in enumerate(data):
        impact = round(100.0 * (w_aud * norm_f[i] + w_res * norm_i[i]), 1)
        er = round(d["interactions"] / d["followers"], 4) if d["followers"] > 0 else None
        out.append({"author_handle": d["author_handle"], "impact": impact,
                    "followers": round(d["followers"]),
                    "posts": d["posts"], "interactions": round(d["interactions"]),
                    "engagement_rate": er, "pos": d["pos"], "neg": d["neg"], "neu": d["neu"]})
    out.sort(key=lambda x: (-x["impact"], -x["interactions"], x["author_handle"]))
    return out[:top_n]


def sql_domain_breakdown(db: Session, conds: list, top_n: int = 10) -> list:
    # GROUP BY sul valore RAW, poi ri-aggrega in Python con la STESSA .strip()
    # della pure domain_breakdown: così ' x.com ' e 'x.com' collassano nello stesso
    # gruppo (parità garantita anche su valori paddati).
    # GROUP BY (domain, author_handle) così la quota di post firmati da account CMS
    # predefiniti si calcola in Python con lo stesso is_cms_default_handle della pura.
    rows = db.execute(
        select(Mention.domain, Mention.author_handle, func.count().label("vol"))
        .where(*conds).group_by(Mention.domain, Mention.author_handle)
    ).all()
    counts: dict[str, dict[str, int]] = {}
    for dom, handle, vol in rows:
        d = (dom or "").strip()
        if not d:
            continue
        c = counts.setdefault(d, {"total": 0, "cms": 0})
        c["total"] += int(vol)
        if is_cms_default_handle(handle):
            c["cms"] += int(vol)
    return rank_domains(counts, top_n)


def sql_media_type_breakdown(db: Session, conds: list) -> list:
    # GROUP BY sul valore RAW (Postgres-valido), poi ri-aggrega in Python con
    # lo STESSO normalize_media_type della pura → parità byte-identica.
    rows = db.execute(
        select(Mention.media_type, func.count().label("vol")).where(*conds).group_by(Mention.media_type)
    ).all()
    c: dict[str, int] = {}
    for mt, vol in rows:
        cat = normalize_media_type(mt)
        c[cat] = c.get(cat, 0) + int(vol)
    out = [{"media_type": k, "volume": v} for k, v in c.items()]
    out.sort(key=lambda x: (-x["volume"], x["media_type"]))
    return out


def sql_country_breakdown(db: Session, conds: list, top_n: int = 10) -> dict:
    rows = db.execute(
        select(Mention.country, func.count().label("vol")).where(*conds).group_by(Mention.country)
    ).all()
    c: dict[str, int] = {}
    total = 0
    known = 0
    for country, vol in rows:
        v = int(vol)
        total += v
        cat = normalize_country(country)
        if cat == "(sconosciuto)":
            continue
        known += v
        c[cat] = c.get(cat, 0) + v
    items = sorted(({"label": k, "volume": v} for k, v in c.items()),
                   key=lambda x: (-x["volume"], x["label"]))[:top_n]
    return {"items": items, "known": known, "total": total}


def sql_gender_breakdown(db: Session, conds: list) -> dict:
    # Social rows are eligible regardless of the value; non-social rows only when the
    # normalized gender is known, which is decided in Python per raw value (parity).
    social = case((func.lower(Mention.channel).in_(tuple(SOCIAL_CHANNELS)), 1), else_=0)
    rows = db.execute(
        select(Mention.gender, func.count().label("vol"), func.sum(social).label("soc"))
        .where(*conds).group_by(Mention.gender)
    ).all()
    c: dict[str, int] = {}
    total = 0
    known = 0
    eligible = 0
    for gender, vol, soc in rows:
        v = int(vol)
        total += v
        cat = normalize_gender(gender)
        if cat == "(sconosciuto)":
            eligible += int(soc or 0)
            continue
        eligible += v
        known += v
        c[cat] = c.get(cat, 0) + v
    items = sorted(({"label": k, "volume": v} for k, v in c.items()),
                   key=lambda x: (-x["volume"], x["label"]))
    return {"items": items, "known": known, "total": total, "eligible": eligible}


def sql_age_breakdown(db: Session, conds: list) -> dict:
    # eligible = righe age-capable: canale social (persone) o già stimate. Mirror del
    # ramo pure `channel.lower() in SOCIAL_CHANNELS or band is not None` (parità).
    elig = case((or_(func.lower(Mention.channel).in_(tuple(SOCIAL_CHANNELS)),
                     Mention.estimated_age_band.isnot(None)), 1), else_=0)
    rows = db.execute(
        select(Mention.estimated_age_band, func.count().label("vol"),
               func.sum(Mention.age_confidence).label("csum"),
               func.sum(case((Mention.age_source == "llm", 1), else_=0)).label("llm"),
               func.sum(elig).label("elig"))
        .where(*conds).group_by(Mention.estimated_age_band)
    ).all()
    c: dict[str, int] = {}
    total = 0
    known = 0
    eligible = 0
    conf_sum = 0.0
    llm_count = 0
    for band, vol, csum, llm, eg in rows:
        v = int(vol)
        total += v
        llm_count += int(llm or 0)
        eligible += int(eg or 0)
        if band is None:
            continue
        known += v
        c[band] = c.get(band, 0) + v
        conf_sum += float(csum or 0.0)
    items = sorted(({"label": k, "volume": v} for k, v in c.items()),
                   key=lambda x: (-x["volume"], x["label"]))
    return {"items": items, "known": known, "total": total, "eligible": eligible,
            "avg_confidence": round(conf_sum / known, 3) if known else None,
            "llm_count": llm_count}


def _enrich_peaks_with_theme(db: Session, project_id: int, peaks: list, conds: list,
                             assignments: dict[int, list[str]] | None = None) -> list:
    if not peaks:
        return peaks
    taxonomy, name_by_id = _load_taxonomy(db, project_id)
    for p in peaks:
        week_rows = _peak_week_rows(db, conds, p["week_start"], p["week_end"], limit=_THEME_SAMPLE_CAP)
        p["top_theme"] = _top_theme(week_rows, taxonomy, name_by_id, assignments=assignments)
    return peaks


def _empty_audience_breakdowns() -> dict:
    return {
        "top_authors": [],
        "top_posts": [],
        "top_authors_enriched": [],
        "top_influencers": [],
        "domain_breakdown": [],
        "media_type_breakdown": [],
        "country_breakdown": {"items": [], "known": 0, "total": 0},
        "gender_breakdown": {"items": [], "known": 0, "total": 0, "eligible": 0},
        "age_breakdown": {"items": [], "known": 0, "total": 0, "eligible": 0, "avg_confidence": None, "llm_count": 0},
    }


def _audience_breakdowns(db: Session, conds: list, config: dict) -> dict:
    iw = config.get("influencer_weights") or {}
    w_aud_i = float(iw.get("followers", 0.6))
    w_res_i = float(iw.get("interactions", 0.4))
    return {
        "top_authors": top_authors(db, conds),
        "top_posts": top_posts(db, conds),
        "top_authors_enriched": enriched_top_authors(db, conds),
        "top_influencers": sql_top_influencers(db, conds, top_n=25, w_aud=w_aud_i, w_res=w_res_i),
        "domain_breakdown": sql_domain_breakdown(db, conds, top_n=25),
        "media_type_breakdown": sql_media_type_breakdown(db, conds),
        "country_breakdown": sql_country_breakdown(db, conds),
        "gender_breakdown": sql_gender_breakdown(db, conds),
        "age_breakdown": sql_age_breakdown(db, conds),
    }


def sql_audience_breakdowns(db: Session, project_id: int, frm: str | None, to: str | None,
                            channel: str | None, config: dict,
                            exclude_spam: bool = True, exclude_duplicates: bool = True,
                            ids: list[int] | None = None) -> dict:
    conds = _summary_where(project_id, frm, to, channel, exclude_spam, exclude_duplicates, ids=ids)
    return _audience_breakdowns(db, conds, config)


def sql_summary(db: Session, project_id: int, frm: str | None, to: str | None,
                channel: str | None, config: dict, exclude_spam: bool = True, exclude_duplicates: bool = True,
                ids: list[int] | None = None, include_audience: bool = True,
                include_theme_context: bool | None = None,
                assignments: dict[int, list[str]] | None = None) -> dict:
    if include_theme_context is None:
        include_theme_context = include_audience
    conds = _summary_where(project_id, frm, to, channel, exclude_spam, exclude_duplicates, ids=ids)
    base = scalars_and_sentiment(db, conds)
    from app.metrics.daily_store import use_metrics_daily, load_daily_rows  # LAZY: evita ciclo daily_store<->sql_summary
    daily = load_daily_rows(db, project_id, frm, to, channel) if use_metrics_daily(exclude_spam, exclude_duplicates, ids) else None
    temp = temporal(db, conds, k=float(config.get("peak_sensitivity", 2.0)), daily_rows=daily)
    if include_theme_context:
        from app.metrics.theme_store import load_theme_assignments_nowait
        assignments = assignments if assignments is not None else load_theme_assignments_nowait(db, project_id)
    peaks = (_enrich_peaks_with_theme(db, project_id, temp["peaks"], conds, assignments=assignments)
             if include_theme_context else _peaks_without_theme(temp["peaks"]))
    taxonomy = name_by_id = None
    if include_theme_context:
        taxonomy, name_by_id = _load_taxonomy(db, project_id)
    out = {
        "total_mentions": base["total_mentions"],
        "total_reach": base["total_reach"],
        "total_engagement": base["total_engagement"],
        "total_interactions": base["total_interactions"],
        "sentiment_breakdown": base["sentiment_breakdown"],
        "trend": temp["trend"],
        "channel_breakdown": channel_breakdown(db, conds),
        "weekly_trend": temp["weekly_trend"],
        "weekly_interactions": temp["weekly_interactions"],
        "peaks": peaks,
        "sentiment_over_time": temp["sentiment_over_time"],
        "conversation_types": conversation_types(db, conds),
        "weekly_extremes": (_weekly_extremes(db, conds, temp["weekly_trend"], taxonomy, name_by_id, assignments=assignments)
                            if include_theme_context else _weekly_extremes_without_theme(temp["weekly_trend"])),
        "sentiment_extremes": (_sentiment_extremes(db, conds, temp["sentiment_over_time"], taxonomy, name_by_id, assignments=assignments)
                               if include_theme_context else _sentiment_extremes_without_theme(temp["sentiment_over_time"])),
    }
    out.update(_audience_breakdowns(db, conds, config) if include_audience else _empty_audience_breakdowns())
    return out
