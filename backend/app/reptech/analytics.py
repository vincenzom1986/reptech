"""Indicatori RepTech per le sezioni Home, Social ed Enti (RF-WEB-DASH-HOME/SOC/GEN).

Filtri in SQL su colonne leggere (niente testo), aggregazioni in Python: somme per le quantità,
medie per gli score di sentiment (RF-WEB-DASH-GEN-OBB-002). Spam e duplicati esclusi.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models import DictionaryUpload, EntityStats, Interlocution, Mention, MentionEnrichment, SupervisedEntity
from app.reptech.core.labels import NEGATIVE_CLASSES, SENTIMENT_CLASSES

TOP_N = 10
MIN_VOLUME_FOR_PCT = 5        # classifiche "% negativi": solo enti con almeno N contenuti


@dataclass(frozen=True)
class ReptechFilters:
    period: str | None = None                 # "2026-05" | "2026" | None
    entities: tuple[str, ...] = ()
    categories: tuple[str, ...] = ()
    topics: tuple[str, ...] = ()
    sentiments: tuple[str, ...] = ()
    score_min: float | None = None
    score_max: float | None = None
    channels: tuple[str, ...] = ()
    langs: tuple[str, ...] = ()

    def date_range(self) -> tuple[datetime, datetime] | None:
        if not self.period:
            return None
        if len(self.period) == 4:
            y = int(self.period)
            return datetime(y, 1, 1), datetime(y + 1, 1, 1)
        y, m = (int(x) for x in self.period.split("-"))
        return datetime(y, m, 1), datetime(y + (m == 12), m % 12 + 1, 1)

    def validate(self) -> None:
        if self.period:
            try:
                ok = len(self.period) in (4, 7) and self.date_range() is not None
            except ValueError:
                ok = False
            if not ok:
                raise ValueError("period deve essere AAAA oppure AAAA-MM")
        bad = [s for s in self.sentiments if s not in SENTIMENT_CLASSES]
        if bad:
            raise ValueError(f"classi di sentiment non valide: {bad}")


def entity_meta(db: Session, project_id: int) -> dict[str, dict]:
    """Anagrafica enti dall'ultima versione valida del Dizionario Enti (nome, categoria, ABI)."""
    up = (db.query(DictionaryUpload)
          .filter(DictionaryUpload.project_id == project_id, DictionaryUpload.kind == "enti",
                  DictionaryUpload.status == "valid", DictionaryUpload.deleted_at.is_(None))
          .order_by(DictionaryUpload.effective_from.desc(), DictionaryUpload.id.desc()).first())
    if up is None:
        return {}
    return {e.entity_key: {"key": e.entity_key, "name": e.name, "category": e.category, "abi": e.abi}
            for e in db.query(SupervisedEntity).filter(SupervisedEntity.upload_id == up.id)}


def _entity_filter(f: ReptechFilters, meta: dict[str, dict]) -> set[str] | None:
    if not f.entities and not f.categories:
        return None
    keys = set(f.entities)
    if f.categories:
        keys |= {k for k, m in meta.items() if m.get("category") in f.categories}
    return keys


def fetch_rows(db: Session, project_id: int, f: ReptechFilters, meta: dict[str, dict]):
    E, M = MentionEnrichment, Mention
    q = (db.query(M.id, M.published_at, M.channel, M.language, M.likes, M.shares, M.parent_external_id,
                  E.source_type, E.author_role, E.author_entity, E.is_private_user, E.target_entity,
                  E.mention_kind, E.sentiment_class, E.sentiment_score, E.is_interlocution, E.topic_primary)
         .join(E, E.mention_id == M.id)
         .filter(M.project_id == project_id, M.spam.isnot(True),
                 # promo/duplicati esclusi solo per gli utenti: le risposte standard del customer care
                 # dell'ente ("@utente ci scriva in DM") sono testi ripetuti ma sono risposte vere
                 or_(E.author_role == "ente", M.is_duplicate.isnot(True)),
                 E.target_entity.isnot(None)))
    rng = f.date_range()
    if rng:
        q = q.filter(M.published_at >= rng[0], M.published_at < rng[1])
    keys = _entity_filter(f, meta)
    if keys is not None:
        q = q.filter(E.target_entity.in_(keys))
    if f.topics:
        q = q.filter(E.topic_primary.in_(f.topics))
    if f.sentiments:
        q = q.filter(E.sentiment_class.in_(f.sentiments))
    if f.score_min is not None:
        q = q.filter(E.sentiment_score >= f.score_min)
    if f.score_max is not None:
        q = q.filter(E.sentiment_score <= f.score_max)
    if f.channels:
        q = q.filter(M.channel.in_(f.channels))
    if f.langs:
        q = q.filter(M.language.in_(f.langs))
    return q.all()


def fetch_interlocutions(db: Session, project_id: int, row_ids: set[int]) -> dict[int, Interlocution]:
    if not row_ids:
        return {}
    out = {}
    for il in db.query(Interlocution).filter(Interlocution.project_id == project_id):
        if il.mention_id in row_ids:
            out[il.mention_id] = il
    return out


# --- helper --------------------------------------------------------------------------------

def _month(dt) -> str | None:
    return dt.strftime("%Y-%m") if dt else None


def _pct(a: float, b: float) -> float | None:
    return round(100.0 * a / b, 1) if b else None


def _avg(values) -> float | None:
    vals = [v for v in values if v is not None]
    return round(sum(vals) / len(vals), 2) if vals else None


def _is_user_post(r) -> bool:
    return r.source_type == "post" and r.author_role == "utente"


def _is_neg(r) -> bool:
    return r.sentiment_class in NEGATIVE_CLASSES


def _sentiment_split(rows) -> dict[str, int]:
    c = Counter(r.sentiment_class for r in rows if r.sentiment_class)
    return {k: c.get(k, 0) for k in SENTIMENT_CLASSES}


def _popularity(rows) -> dict:
    """Repost (shares) e like: totale, media per contenuto, andamento mensile della media."""
    out = {}
    for key, attr in (("reposts", "shares"), ("likes", "likes")):
        by_m: dict[str, list[int]] = defaultdict(list)
        for r in rows:
            by_m[_month(r.published_at)].append(getattr(r, attr) or 0)
        total = sum(getattr(r, attr) or 0 for r in rows)
        out[key] = {"total": total, "avg": round(total / len(rows), 2) if rows else None,
                    "monthly_avg": [{"month": m, "avg": round(sum(v) / len(v), 2)}
                                    for m, v in sorted(by_m.items()) if m]}
    return out


def _monthly_by_kind(rows) -> list[dict]:
    by = defaultdict(lambda: {"explicit": 0, "implicit": 0})
    for r in rows:
        m = _month(r.published_at)
        if m and r.mention_kind in ("explicit", "implicit"):
            by[m][r.mention_kind] += 1
    return [{"month": m, **v, "total": v["explicit"] + v["implicit"]} for m, v in sorted(by.items())]


def _topics_breakdown(rows) -> list[dict]:
    by: dict[str, list] = defaultdict(list)
    for r in rows:
        by[r.topic_primary or "__none__"].append(r)
    out = [{"topic": t, "count": len(v), "sentiment": _sentiment_split(v), "avg_score": _avg(x.sentiment_score for x in v)}
           for t, v in by.items()]
    return sorted(out, key=lambda x: (-x["count"], x["topic"]))


def _rank(rows, meta, key_attr="target_entity", n=TOP_N) -> tuple[list[dict], list[dict]]:
    """(per volume, per % negativi) — la seconda solo con almeno MIN_VOLUME_FOR_PCT contenuti."""
    by: dict[str, list] = defaultdict(list)
    for r in rows:
        by[getattr(r, key_attr)].append(r)

    def item(k, v):
        return {"entity": k, "name": meta.get(k, {}).get("name", k), "count": len(v),
                "negative": sum(_is_neg(x) for x in v), "negative_pct": _pct(sum(_is_neg(x) for x in v), len(v))}
    items = [item(k, v) for k, v in by.items() if k]
    by_vol = sorted(items, key=lambda x: (-x["count"], x["entity"]))[:n]
    by_neg = sorted((i for i in items if i["count"] >= MIN_VOLUME_FOR_PCT),
                    key=lambda x: (-(x["negative_pct"] or 0), -x["count"], x["entity"]))[:n]
    return by_vol, by_neg


# --- sezioni -------------------------------------------------------------------------------

def social(rows, inter: dict[int, Interlocution]) -> dict:
    user = [r for r in rows if _is_user_post(r)]
    private = [r for r in user if r.is_private_user]
    explicit = [r for r in user if r.mention_kind == "explicit"]
    implicit = [r for r in user if r.mention_kind == "implicit"]
    ente_posts = [r for r in rows if r.source_type == "post" and r.author_role == "ente"]
    to_users = [r for r in ente_posts if r.parent_external_id]
    by_m_ente = Counter(_month(r.published_at) for r in ente_posts)
    ils = [r for r in user if r.is_interlocution]
    il_rows = [inter[r.id] for r in ils if r.id in inter]
    ex_ils = [r for r in ils if r.mention_kind == "explicit"]
    answered_ex = [r for r in ex_ils if r.id in inter and inter[r.id].response_mention_id]
    reiter = [il for il in il_rows if il.reiteration_of]
    return {
        "posts": {
            "total": len(user), "private": len(private),
            "explicit": len(explicit), "implicit": len(implicit),
            "explicit_private": sum(r.is_private_user for r in explicit),
            "implicit_private": sum(r.is_private_user for r in implicit),
            "implicit_pct": _pct(len(implicit), len(user)),
            "monthly": _monthly_by_kind(user),
            "sentiment": _sentiment_split(user), "avg_score": _avg(r.sentiment_score for r in user),
            "avg_score_private": _avg(r.sentiment_score for r in private),
            "topics": _topics_breakdown(user),
            "popularity": {"explicit": _popularity(explicit), "implicit": _popularity(implicit),
                           "all": _popularity(user)},
        },
        "entity_posts": {
            "total": len(ente_posts), "to_users": len(to_users), "to_users_pct": _pct(len(to_users), len(ente_posts)),
            "monthly": [{"month": m, "count": c} for m, c in sorted(by_m_ente.items()) if m],
        },
        "interlocutions": {
            "total": len(ils), "explicit": len(ex_ils), "implicit": len(ils) - len(ex_ils),
            "monthly": _monthly_by_kind(ils),
            "reiterations": len(reiter), "reiterations_pct": _pct(len(reiter), len(ils)),
            "topics": _topics_breakdown(ils), "sentiment": _sentiment_split(ils),
            "avg_score": _avg(r.sentiment_score for r in ils),
            "popularity": _popularity(ils),
            "explicit_answered": len(answered_ex), "explicit_answered_pct": _pct(len(answered_ex), len(ex_ils)),
            "avg_first_response_minutes": _avg(inter[r.id].response_minutes for r in answered_ex),
            "response_methods": dict(Counter(il.match_method for il in il_rows)),
            # esito favorevole / risoluzione: seconda fase (passaggio in privato + NLP di risoluzione)
            "resolved": None, "avg_resolution_minutes": None,
        },
    }


def home(rows, inter: dict[int, Interlocution], meta: dict, stats: dict[str, dict]) -> dict:
    user = [r for r in rows if _is_user_post(r)]
    ils = [r for r in user if r.is_interlocution]
    news = [r for r in rows if r.source_type == "news"]
    posts_vol, posts_neg = _rank(user, meta)
    il_vol, il_neg = _rank(ils, meta)
    news_vol, news_neg = _rank(news, meta)
    ex_by: dict[str, list] = defaultdict(list)
    for r in ils:
        if r.mention_kind == "explicit":
            ex_by[r.target_entity].append(r)
    explicit_chart = []
    for k, v in ex_by.items():
        unanswered = sum(1 for r in v if not (r.id in inter and inter[r.id].response_mention_id))
        explicit_chart.append({"entity": k, "name": meta.get(k, {}).get("name", k), "explicit": len(v),
                               "unanswered": unanswered, "reclami": (stats.get(k) or {}).get("reclami"),
                               "negative_pct": _pct(sum(_is_neg(r) for r in v), len(v))})
    explicit_chart.sort(key=lambda x: (-x["explicit"], x["entity"]))
    return {
        "totals": {"posts": len(user), "interlocutions": len(ils), "articles": len(news)},
        "posts": {"top_volume": posts_vol, "top_negative": posts_neg},
        "interlocutions": {"top_volume": il_vol, "top_negative": il_neg},
        "explicit_chart": explicit_chart[:TOP_N],
        "articles": {"top_volume": news_vol, "top_negative": news_neg, "topics": _topics_breakdown(news)[:TOP_N]},
        "topics": _topics_breakdown(user)[:TOP_N],
    }


def entities_table(rows, inter: dict[int, Interlocution], meta: dict) -> list[dict]:
    by: dict[str, list] = defaultdict(list)
    for r in rows:
        by[r.target_entity].append(r)
    out = []
    for k in sorted(set(by) | set(meta)):
        v = by.get(k, [])
        user = [r for r in v if _is_user_post(r)]
        ils = [r for r in user if r.is_interlocution]
        ex = [r for r in ils if r.mention_kind == "explicit"]
        answered = [r for r in ex if r.id in inter and inter[r.id].response_mention_id]
        m = meta.get(k, {})
        out.append({
            "entity": k, "name": m.get("name", k), "category": m.get("category"), "abi": m.get("abi"),
            "posts": len(user), "explicit": sum(r.mention_kind == "explicit" for r in user),
            "implicit": sum(r.mention_kind == "implicit" for r in user),
            "interlocutions": len(ils), "negative_pct": _pct(sum(_is_neg(r) for r in user), len(user)),
            "articles": sum(r.source_type == "news" for r in v),
            "avg_score": _avg(r.sentiment_score for r in user),
            "response_rate": _pct(len(answered), len(ex)),
            "avg_first_response_minutes": _avg(inter[r.id].response_minutes for r in answered),
        })
    return sorted(out, key=lambda x: (-x["posts"], -x["articles"], x["entity"]))


def latest_stats(db: Session, project_id: int, year: int | None) -> dict[str, dict]:
    """Statistiche interne più recenti per ente, fino all'anno indicato."""
    q = db.query(EntityStats).filter(EntityStats.project_id == project_id)
    if year is not None:
        q = q.filter(EntityStats.year <= year)
    out: dict[str, dict] = {}
    for s in q.order_by(EntityStats.year):
        out[s.entity_key] = {"year": s.year, "reclami": s.reclami, "esposti": s.esposti,
                             "ricorsi_abf": s.ricorsi_abf, "rapporti": s.rapporti}
    return out


def topic_names(db: Session, project_id: int) -> dict[str, str]:
    """id → nome dei topic dall'ultima versione valida del Dizionario Tematico."""
    from app.reptech.dictionaries_store import topics_of
    up = (db.query(DictionaryUpload)
          .filter(DictionaryUpload.project_id == project_id, DictionaryUpload.kind == "tematico",
                  DictionaryUpload.status == "valid", DictionaryUpload.deleted_at.is_(None))
          .order_by(DictionaryUpload.effective_from.desc(), DictionaryUpload.id.desc()).first())
    return {t.id: t.name for t in topics_of(up)} if up else {}


def filters_meta(db: Session, project_id: int, meta: dict) -> dict:
    """Valori disponibili per i menu dei filtri."""
    E, M = MentionEnrichment, Mention
    base = db.query(M).join(E, E.mention_id == M.id).filter(M.project_id == project_id, E.target_entity.isnot(None))
    months = sorted({_month(d) for (d,) in base.with_entities(M.published_at).distinct() if d})
    return {
        "entities": sorted(meta.values(), key=lambda m: m["name"]),
        "categories": sorted({m["category"] for m in meta.values() if m.get("category")}),
        "topics": sorted({t for (t,) in base.with_entities(E.topic_primary).distinct() if t}),
        "channels": sorted({c for (c,) in base.with_entities(M.channel).distinct() if c}),
        "langs": sorted({x for (x,) in base.with_entities(M.language).distinct() if x}),
        "months": months, "years": sorted({m[:4] for m in months}),
        "sentiments": list(SENTIMENT_CLASSES),
        "topic_names": topic_names(db, project_id),
    }
