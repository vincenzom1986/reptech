"""Arricchimento RepTech — stadio A2: esclusioni dal dataset di interesse.

Post sponsorizzati (RF-SOCIAL-OBB-002) e articoli non rilevanti (RF-NEWS-OBB-002: corpo o titolo
più corti di 3 caratteri, rubriche/rassegne/quotazioni, articoli che citano troppi enti, duplicati).
Idempotente: ricalcola il motivo di tutte le righe a ogni run. Le righe escluse non vengono
classificate (niente costo LLM) e sono fuori da tutti gli indicatori.
"""
from __future__ import annotations

import hashlib
import re
from collections import Counter

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import Mention, MentionEnrichment, MentionEntity
from app.reptech.core.sources import exclusion_reason

BATCH = 1000
_URL_RE = re.compile(r"https?://\S+")
_WORD_RE = re.compile(r"\w+", re.UNICODE)


def _norm(t: str | None) -> str:
    return " ".join(_WORD_RE.findall(_URL_RE.sub(" ", (t or "").lower())))


def news_dup_key(title: str | None, text: str | None) -> str:
    """Stesso titolo e stesso corpo (normalizzati: minuscole, niente link/punteggiatura)."""
    return hashlib.sha1(f"{_norm(title)}\x00{_norm(text)}".encode()).hexdigest()


def pick_duplicates(items: list[tuple[str, object, int]]) -> set[int]:
    """items = (chiave, published_at, id): per ogni chiave resta il più vecchio (poi id minore)."""
    groups: dict[str, list[tuple[object, int]]] = {}
    for key, at, mid in items:
        groups.setdefault(key, []).append((at, mid))
    dup: set[int] = set()
    for rows in groups.values():
        if len(rows) > 1:
            rows.sort(key=lambda x: (x[0] is None, x[0] or 0, x[1]))
            dup.update(mid for _, mid in rows[1:])
    return dup


def run_exclusions(db: Session, project_id: int) -> dict[str, int]:
    E, M = MentionEnrichment, Mention
    base = (db.query(E, M.title, M.text, M.published_at)
            .join(M, M.id == E.mention_id).filter(E.project_id == project_id))
    news_keys: list[tuple[str, object, int]] = []
    counts: Counter = Counter()
    last_id = 0
    while True:   # keyset per id: commit tra i batch senza cursori aperti
        chunk = base.filter(E.mention_id > last_id).order_by(E.mention_id).limit(BATCH).all()
        if not chunk:
            break
        last_id = chunk[-1][0].mention_id
        ids = [e.mention_id for e, *_ in chunk]
        n_ent = dict(db.query(MentionEntity.mention_id, func.count(MentionEntity.id))
                     .filter(MentionEntity.mention_id.in_(ids)).group_by(MentionEntity.mention_id).all())
        for enr, title, text, published in chunk:
            reason = exclusion_reason(enr.source_type, title, text, n_ent.get(enr.mention_id, 0))
            enr.excluded_reason = reason
            if reason:
                counts[reason] += 1
            elif enr.source_type == "news":
                news_keys.append((news_dup_key(title, text), published, enr.mention_id))
        db.commit()
    dup = sorted(pick_duplicates(news_keys))
    for i in range(0, len(dup), BATCH):
        (db.query(E).filter(E.mention_id.in_(dup[i:i + BATCH]))
         .update({E.excluded_reason: "duplicate"}, synchronize_session=False))
    db.commit()
    if dup:
        counts["duplicate"] = len(dup)
    return dict(counts)
