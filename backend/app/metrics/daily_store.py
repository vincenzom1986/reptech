"""Aggregato giornaliero materializzato (tabella metrics_daily).

Pattern theme_store/brand_store: rebuild con lock+re-check sulla riga
index_config, marker count su index_config.metrics_daily_ver, self-heal pigro.
L'ORACOLO del giorno e delle misure sono _utc_day_expr / _INTERACTIONS / le CASE
sentiment di sql_summary (importate, non riscritte) -> parita' per costruzione.
Popolato SOLO per lo stato default (spam esclusi, duplicati esclusi).

Nota rispetto al piano: rebuild_metrics_daily crea la riga IndexConfig se manca
(come _get_or_seed_config in app.api.analytics), invece di no-op-are. Il marker
metrics_daily_ver vive su IndexConfig ma lo store deve popolarsi per QUALSIASI
progetto nello stato di default, non solo per progetti che hanno gia' toccato
le impostazioni indici (a differenza di brand_store, dove tracked_brands e'
esplicitamente una scelta utente e l'assenza di config significa "nessun
brand" a ragione)."""
from __future__ import annotations

import copy
from datetime import date, datetime, time, timezone

from sqlalchemy import and_, case, delete, func, select
from sqlalchemy.orm import Session

from app.metrics.indices import DEFAULT_INDEX_CONFIG
from app.metrics.sql_summary import _INTERACTIONS, _utc_day_expr
from app.models import Mention
from app.models.index_config import IndexConfig
from app.models.metrics_daily import MetricsDaily

_BATCH = 1000


def use_metrics_daily(exclude_spam: bool, exclude_duplicates: bool, ids: list[int] | None) -> bool:
    """Gate: lo store copre SOLO lo stato default (spam+dup esclusi) e senza brand.
    Seam monkeypatchabile: i parity-test lo forzano a False per esercitare il path live."""
    return bool(exclude_spam) and bool(exclude_duplicates) and ids is None


def metrics_daily_ver_value(db: Session, project_id: int) -> int:
    return db.query(func.count(Mention.id)).filter(Mention.project_id == project_id).scalar() or 0


def _select_grouped(db: Session, project_id: int):
    """SELECT giornaliero (day, channel) sullo stato default. day via _utc_day_expr
    (NULL se published_at NULL). Misure = le STESSE espressioni del path live."""
    day = case((Mention.published_at.isnot(None), _utc_day_expr(db)), else_=None)
    pos = func.sum(case((Mention.sentiment > 0.33, 1), else_=0))
    neg = func.sum(case((Mention.sentiment < -0.33, 1), else_=0))
    neu = func.sum(case(
        (and_(Mention.sentiment.isnot(None), Mention.sentiment <= 0.33, Mention.sentiment >= -0.33), 1), else_=0))
    unk = func.sum(case((Mention.sentiment.is_(None), 1), else_=0))
    return select(
        day.label("day"), Mention.channel.label("channel"),
        func.count().label("vol"),
        pos.label("pos"), neg.label("neg"), neu.label("neu"), unk.label("unk"),
        func.coalesce(func.sum(case((Mention.sentiment.isnot(None), Mention.sentiment), else_=0.0)), 0.0).label("sent_sum"),
        func.sum(case((Mention.sentiment.isnot(None), 1), else_=0)).label("sent_cnt"),
        func.coalesce(func.sum(func.coalesce(Mention.reach, 0)), 0).label("reach"),
        func.coalesce(func.sum(func.coalesce(Mention.engagement, 0.0)), 0.0).label("eng"),
        func.coalesce(func.sum(_INTERACTIONS), 0.0).label("inter"),
    ).where(Mention.project_id == project_id,
            Mention.spam.isnot(True), Mention.is_duplicate.isnot(True)
    ).group_by(day, Mention.channel)


def _insert_grouped(db: Session, project_id: int) -> None:
    rows = db.execute(_select_grouped(db, project_id)).all()
    payload = [{"project_id": project_id, "day": r.day, "channel": r.channel,
                "mention_count": int(r.vol), "pos_count": int(r.pos or 0), "neu_count": int(r.neu or 0),
                "neg_count": int(r.neg or 0), "unk_count": int(r.unk or 0),
                "sent_sum": float(r.sent_sum or 0.0), "sent_cnt": int(r.sent_cnt or 0),
                "reach_sum": int(r.reach or 0), "engagement_sum": float(r.eng or 0.0),
                "interactions_sum": float(r.inter or 0.0)} for r in rows]
    for i in range(0, len(payload), _BATCH):
        db.bulk_insert_mappings(MetricsDaily, payload[i:i + _BATCH])


def _get_or_create_config(db: Session, project_id: int) -> IndexConfig:
    cfg = db.query(IndexConfig).filter(IndexConfig.project_id == project_id).first()
    if cfg is None:
        cfg = IndexConfig(project_id=project_id, config=copy.deepcopy(DEFAULT_INDEX_CONFIG))
        db.add(cfg)
        db.commit()
        db.refresh(cfg)
    return cfg


def rebuild_metrics_daily(db: Session, project_id: int, force: bool = False) -> None:
    """DELETE + ripopola per il progetto. Lock sulla riga index_config + re-check
    marker (healer concorrenti serializzano; il 2o e' no-op).

    Se il progetto non ha ancora una riga IndexConfig (mai toccate le
    impostazioni indici), ne crea una di default: lo store deve popolarsi per
    QUALSIASI progetto nello stato base, non solo per chi ha gia' aperto le
    impostazioni (mirror di _get_or_seed_config in app.api.analytics).

    force=True bypassa il corto-circuito marker==count: serve per le mutazioni
    count-invarianti (es. UPDATE in-place del sentiment) che il marker basato
    su count(Mention) non puo' rilevare. Il lock+DELETE-prima-insert restano
    invariati -> resta idempotente e concorrency-safe anche forzato."""
    cfg = _get_or_create_config(db, project_id)
    locked = db.query(IndexConfig).filter(IndexConfig.id == cfg.id).with_for_update().one()
    current = metrics_daily_ver_value(db, project_id)
    if not force and locked.metrics_daily_ver == current:
        db.commit(); return
    db.execute(delete(MetricsDaily).where(MetricsDaily.project_id == project_id))
    _insert_grouped(db, project_id)
    locked.metrics_daily_ver = current
    db.add(locked); db.commit()


def load_daily_rows(db: Session, project_id: int, frm: str | None, to: str | None,
                    channel: str | None) -> list[dict]:
    """Righe (day, channel, misure) dallo store, filtrate per data/canale. Self-heal
    se marker stantio o mai popolato. Filtro-data esclude il bucket day=NULL
    (come il predicato live published_at BETWEEN, che esclude le righe NULL)."""
    cfg = db.query(IndexConfig).filter(IndexConfig.project_id == project_id).first()
    if cfg is None or cfg.metrics_daily_ver != metrics_daily_ver_value(db, project_id):
        rebuild_metrics_daily(db, project_id)
    q = db.query(MetricsDaily).filter(MetricsDaily.project_id == project_id)
    if frm:
        q = q.filter(MetricsDaily.day.isnot(None), MetricsDaily.day >= frm)
    if to:
        q = q.filter(MetricsDaily.day.isnot(None), MetricsDaily.day <= to)
    if channel:
        q = q.filter(MetricsDaily.channel == channel)
    return [{"day": r.day, "channel": r.channel, "vol": r.mention_count,
             "pos": r.pos_count, "neu": r.neu_count, "neg": r.neg_count, "unk": r.unk_count,
             "sent_sum": r.sent_sum, "sent_cnt": r.sent_cnt, "reach": r.reach_sum,
             "engagement": r.engagement_sum, "inter": r.interactions_sum} for r in q.all()]


def _live_daily_rows(db: Session, project_id: int, frm: str | None, to: str | None,
                     channel: str | None) -> list[dict]:
    """SOLO per il test di parita': stesso _select_grouped (oracolo) con in piu'
    il filtro data/canale del path live (stesso predicato di _summary_where),
    incollato sopra lo stesso Select -> nessuna CASE riscritta a mano. Un
    filtro-data esclude implicitamente il bucket day=NULL (published_at
    confrontato con un valore non-NULL non puo' mai matchare una riga NULL),
    stesso comportamento del filtro esplicito di load_daily_rows."""
    stmt = _select_grouped(db, project_id)
    if frm:
        stmt = stmt.where(Mention.published_at >= datetime.combine(date.fromisoformat(frm), time.min, tzinfo=timezone.utc))
    if to:
        stmt = stmt.where(Mention.published_at <= datetime.combine(date.fromisoformat(to), time.max, tzinfo=timezone.utc))
    if channel:
        stmt = stmt.where(Mention.channel == channel)
    rows = db.execute(stmt).all()
    return [{"day": r.day, "channel": r.channel, "vol": int(r.vol),
             "pos": int(r.pos or 0), "neu": int(r.neu or 0), "neg": int(r.neg or 0), "unk": int(r.unk or 0),
             "sent_sum": float(r.sent_sum or 0.0), "sent_cnt": int(r.sent_cnt or 0),
             "reach": int(r.reach or 0), "engagement": float(r.eng or 0.0), "inter": float(r.inter or 0.0)}
            for r in rows]
