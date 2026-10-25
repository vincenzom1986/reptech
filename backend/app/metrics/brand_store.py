"""Assegnazioni brand->mention materializzate (tabella mention_brand).

Pattern identico a theme_store.py (Milestone C-alfa): l'ORACOLO resta
assign_themes, eseguito su una pseudo-taxonomy con una entry per brand
tracciato (id = nome normalizzato lower). rebuild_brand_assignments (self-heal
+ generazione) e append_brand_assignments (post-confirm ingest) persistono
l'output; load_brand_ids serve _resolve_brand_ids al posto dello scan live dei
testi (353MB su Test01) -> parita' per costruzione con lo scan.

Marker di staleness: brands_sig (sha1 di tracked_brands) + brand_data_ver
(count(Mention) al popolamento) su IndexConfig, mirror di assignments_data_ver
su ProjectThemes.
"""
from __future__ import annotations

import hashlib
import json

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.metrics.themes import assign_themes
from app.models import IndexConfig, Mention, MentionBrand

_BATCH = 1000


def brands_sig(tracked_brands: list | None) -> str:
    return hashlib.sha1(json.dumps(tracked_brands or [], sort_keys=True).encode()).hexdigest()


def _pseudo_taxonomy(tracked_brands: list) -> list[dict]:
    return [{"id": str(b["name"]).strip().lower(), "name": b["name"], "keywords": b["keywords"]}
            for b in tracked_brands]


def _mention_count(db: Session, project_id: int) -> int:
    return db.query(func.count(Mention.id)).filter(Mention.project_id == project_id).scalar() or 0


def _latest_config(db: Session, project_id: int) -> IndexConfig | None:
    return db.query(IndexConfig).filter(IndexConfig.project_id == project_id).first()


def _match_rows(db: Session, project_id: int, tracked_brands: list,
                mention_ids: list[int] | None = None) -> dict[int, list[str]]:
    """Esegue l'oracolo su (id, text) e ritorna {mention_id: [brand_key,...]}."""
    stmt = select(Mention.id, Mention.text).where(Mention.project_id == project_id)
    if mention_ids is not None:
        stmt = stmt.where(Mention.id.in_(mention_ids))
    rows = [{"id": i, "text": t} for i, t in db.execute(stmt)]
    by_brand, _ = assign_themes(rows, _pseudo_taxonomy(tracked_brands))
    out: dict[int, list[str]] = {}
    for bkey, brows in by_brand.items():
        for r in brows:
            out.setdefault(r["id"], []).append(bkey)
    return out


def _write(db: Session, project_id: int, mapping: dict[int, list[str]]) -> None:
    payload = [{"project_id": project_id, "mention_id": mid, "brand_key": bk}
               for mid, bks in mapping.items() for bk in bks]
    for i in range(0, len(payload), _BATCH):
        db.bulk_insert_mappings(MentionBrand, payload[i:i + _BATCH])


def rebuild_brand_assignments(db: Session, project_id: int) -> None:
    """Rebuild completo: DELETE + match integrale + marker. Committa.

    Lock sulla riga IndexConfig + ri-check del marker: due self-heal concorrenti
    non possono piu' inserire doppioni (il secondo trova il marker gia' valido e
    si limita a rilasciare il lock; la UNIQUE uq_mention_brand_pair resta come
    rete di sicurezza). with_for_update e' no-op tollerato su SQLite
    (single-writer comunque)."""
    cfg = _latest_config(db, project_id)
    if cfg is None:
        return
    locked = db.query(IndexConfig).filter(IndexConfig.id == cfg.id).with_for_update().one()
    tb = (locked.config or {}).get("tracked_brands") or []
    sig, current = brands_sig(tb), _mention_count(db, project_id)
    if locked.brands_sig == sig and locked.brand_data_ver == current:
        db.commit()  # un altro healer ha appena ricostruito: rilascia il lock e basta
        return
    db.execute(delete(MentionBrand).where(MentionBrand.project_id == project_id))
    if tb:
        _write(db, project_id, _match_rows(db, project_id, tb))
    locked.brands_sig = sig
    locked.brand_data_ver = current
    db.add(locked)
    db.commit()


def load_brand_ids(db: Session, project_id: int, brand_key: str) -> list[int]:
    """Id mention del brand (brand_key gia' normalizzato lower) dallo store.

    Self-heal se la firma di tracked_brands o il count mention sono stantii,
    o se il progetto non ha mai popolato lo store."""
    cfg = _latest_config(db, project_id)
    if cfg is None:
        return []
    tb = (cfg.config or {}).get("tracked_brands") or []
    if cfg.brands_sig != brands_sig(tb) or cfg.brand_data_ver != _mention_count(db, project_id):
        rebuild_brand_assignments(db, project_id)
    return [mid for (mid,) in db.execute(
        select(MentionBrand.mention_id).where(
            MentionBrand.project_id == project_id,
            MentionBrand.brand_key == brand_key))]


def append_brand_assignments(db: Session, project_id: int, dataset_ids: list[int]) -> None:
    """Append incrementale al confirm (post-commit). No-op senza config o senza
    store mai popolato (brands_sig None = "mai popolato" = gia' stantio).

    Se gli assignments correnti sono GIA' invalidi non appende (lascerebbe un
    marker valido con buchi): il self-heal fara' il rebuild completo al
    prossimo load_brand_ids."""
    cfg = _latest_config(db, project_id)
    if cfg is None or cfg.brands_sig is None or not dataset_ids:
        return
    tb = (cfg.config or {}).get("tracked_brands") or []
    if cfg.brands_sig != brands_sig(tb):
        return
    new_ids = [i for (i,) in db.execute(
        select(Mention.id).where(Mention.project_id == project_id,
                                 Mention.dataset_id.in_(dataset_ids)))]
    if not new_ids:
        return
    expected_before = _mention_count(db, project_id) - len(new_ids)
    if cfg.brand_data_ver != expected_before:
        return  # gia' stantio: rebuild al prossimo load
    if tb:
        _write(db, project_id, _match_rows(db, project_id, tb, mention_ids=new_ids))
    cfg.brand_data_ver = expected_before + len(new_ids)
    db.add(cfg)
    db.commit()


def match_counts(texts: list[str], brands: list[dict]) -> dict[str, int]:
    """Quanti testi corrispondono a ciascun brand (chiave = nome), con lo stesso
    motore (assign_themes) usato per il filtro brand. Nessun accesso al DB."""
    counts = {b["name"]: 0 for b in brands}
    if not texts or not brands:
        return counts
    rows = [{"id": i, "text": t} for i, t in enumerate(texts)]
    by_brand, _ = assign_themes(rows, _pseudo_taxonomy(brands))
    for b in brands:
        counts[b["name"]] = len(by_brand.get(str(b["name"]).strip().lower(), []))
    return counts
