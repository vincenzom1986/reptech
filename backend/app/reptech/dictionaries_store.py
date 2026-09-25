"""Dizionari RepTech versionati (RF-DIZ-OBB-001/002, RF-WEB-INTER-OBB-002/004).

- Regola del giorno 10: un caricamento entro il 10 del mese si applica dal 1° del mese successivo,
  dopo il 10 dal 1° del mese seguente. Giorni calcolati in ora italiana (calendario della Banca).
- Cestino abilitato solo nei giorni 1–10 e solo per versioni non ancora in vigore.
- Ogni mention usa la versione in vigore alla sua data di pubblicazione (`active_upload`).
- "Applica subito" (solo demo, Supervisor): validità dal 1° del mese corrente, marcata `applied_now`.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.models import DictionaryUpload, EntityStats, SupervisedEntity
from app.reptech.core.dictionaries import (
    STAT_FIELDS, DictionaryError, Entity, Topic, entities_from_data, parse_json, topics_from_data)

KINDS = ("enti", "tematico")
ROME = ZoneInfo("Europe/Rome")
DAY_LIMIT = 10


def _rome(dt: datetime) -> datetime:
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).astimezone(ROME)


def _add_months(d: date, n: int) -> date:
    m = d.month - 1 + n
    return date(d.year + m // 12, m % 12 + 1, 1)


def effective_from(uploaded_at: datetime) -> date:
    local = _rome(uploaded_at)
    return _add_months(local.date(), 1 if local.day <= DAY_LIMIT else 2)


def can_delete(upload: DictionaryUpload, now: datetime | None = None) -> bool:
    local = _rome(now or datetime.now(timezone.utc))
    return (upload.deleted_at is None and local.day <= DAY_LIMIT
            and upload.effective_from > local.date())


def _parse(kind: str, content: bytes) -> tuple[list, dict]:
    raw = parse_json(content, "dizionario")
    if kind == "enti":
        return entities_from_data(raw), raw if isinstance(raw, dict) else {}
    return topics_from_data(raw), raw if isinstance(raw, dict) else {}


def store_upload(db: Session, project_id: int, kind: str, filename: str, content: bytes,
                 note: str | None, user_id: int | None, *, now: datetime | None = None,
                 apply_now: bool = False, user_label: str | None = None) -> DictionaryUpload:
    """Valida e registra un caricamento. Se valido e di tipo "enti", materializza gli enti della
    versione e aggiorna le statistiche dell'anno di riferimento (`anno_riferimento`, altrimenti
    l'anno precedente a quello di validità) oppure di ogni anno se il file le dà per anno."""
    if kind not in KINDS:
        raise ValueError(f"tipo di dizionario sconosciuto: {kind!r}")
    now = now or datetime.now(timezone.utc)
    eff = date(_rome(now).year, _rome(now).month, 1) if apply_now else effective_from(now)
    text = content.decode("utf-8", errors="replace")
    up = DictionaryUpload(project_id=project_id, kind=kind, filename=filename, content=text,
                          note=(note or None), user_id=user_id, user_label=user_label, uploaded_at=now, effective_from=eff,
                          applied_now=apply_now, status="valid", errors=None)
    try:
        items, raw = _parse(kind, content)
    except DictionaryError as exc:
        up.status, up.errors = "invalid", [str(exc)]
        db.add(up)
        db.commit()
        return up
    db.add(up)
    db.flush()
    if kind == "enti":
        year = int(raw.get("anno_riferimento") or raw.get("reference_year") or (eff.year - 1))
        for e in items:
            db.add(SupervisedEntity(project_id=project_id, upload_id=up.id, entity_key=e.id, name=e.name,
                                    vat=e.vat, abi=e.abi, category=e.category,
                                    accounts={k: list(v) for k, v in e.accounts.items()},
                                    keywords=list(e.keywords)))
            per_year = dict(e.stats_by_year)
            if any(e.stats.get(k) is not None for k in STAT_FIELDS):
                per_year.setdefault(year, e.stats)
            for y, vals in per_year.items():
                if not any(vals.get(k) is not None for k in STAT_FIELDS):
                    continue
                row = (db.query(EntityStats)
                       .filter_by(project_id=project_id, entity_key=e.id, year=y).one_or_none())
                if row is None:
                    row = EntityStats(project_id=project_id, entity_key=e.id, year=y)
                    db.add(row)
                for k in STAT_FIELDS:
                    setattr(row, k, vals.get(k))
    db.commit()
    db.refresh(up)
    return up


def active_upload(db: Session, project_id: int, kind: str, on: date) -> DictionaryUpload | None:
    return (db.query(DictionaryUpload)
            .filter(DictionaryUpload.project_id == project_id, DictionaryUpload.kind == kind,
                    DictionaryUpload.status == "valid", DictionaryUpload.deleted_at.is_(None),
                    DictionaryUpload.effective_from <= on)
            .order_by(DictionaryUpload.effective_from.desc(), DictionaryUpload.id.desc())
            .first())


def entities_of(db: Session, upload: DictionaryUpload) -> list[Entity]:
    rows = (db.query(SupervisedEntity).filter(SupervisedEntity.upload_id == upload.id)
            .order_by(SupervisedEntity.id))
    return [Entity(id=r.entity_key, name=r.name, vat=r.vat, abi=r.abi,
                   accounts={k: tuple(v) for k, v in (r.accounts or {}).items()},
                   keywords=tuple(r.keywords or ()), category=r.category, stats={})
            for r in rows]


def topics_of(upload: DictionaryUpload) -> list[Topic]:
    return topics_from_data(parse_json(upload.content, upload.filename))
