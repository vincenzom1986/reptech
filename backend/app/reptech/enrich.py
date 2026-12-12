"""Arricchimento RepTech — stadio A: enti menzionati, fonte, ruolo dell'autore.

Per ogni mention si usa la versione del Dizionario Enti in vigore alla data di pubblicazione
(le mention precedenti alla prima versione usano la prima: perimetro dello storico).
- post di un ACCOUNT dell'ente (handle nel dizionario): author_role="ente", target = ente autore;
- post di un utente: target = prima menzione esplicita, altrimenti prima implicita;
- utente privato (MVP) = non ente e non fonte news.
Se il target di una mention cambia (nuovo dizionario), sentiment/topic "verso l'ente" vengono
azzerati e ricalcolati dallo stadio B; se non cambia si conservano (niente costo LLM ripetuto).

Lingua (RF-SOCIAL-OBB-011): questo stadio scorre già tutti i contenuti del progetto e crea la riga di
arricchimento, quindi fissa qui anche la lingua. Se la fonte la indica resta quella (origine
«fonte»); se manca si deduce dal testo con la regola di `core/language.py` e si scrive in
`Mention.language` (origine «dedotta»; `und` quando il testo non basta). A ogni esecuzione le lingue
dedotte si ricalcolano, quelle della fonte non si toccano.
"""
from __future__ import annotations

import bisect
import re
from dataclasses import dataclass
from datetime import date, datetime, timezone

from sqlalchemy.orm import Session

from app.models import DictionaryUpload, Mention, MentionEnrichment, MentionEntity
from app.reptech.core.dictionaries import Entity
from app.reptech.core import language as lg
from app.reptech.core.entities import EntityHit, EntityMatcher, target_of
from app.reptech.core.sources import content_of, source_type_of
from app.reptech.dictionaries_store import entities_of

BATCH = 1000
_RESET_ON_TARGET_CHANGE = ("sentiment_class", "sentiment_score", "sentiment_score_method", "sentiment_rationale", "is_interlocution",
                           "topic_primary", "topics", "topic_evidence", "model_versions", "classified_at",
                           "tone", "tone_confidence", "tone_evidence", "tone_source", "sentiment_refined_from")


@dataclass
class EntityResult:
    hits: list[EntityHit]
    target: str | None
    kind: str | None
    source_type: str
    author_role: str
    author_entity: str | None
    is_private_user: bool


def handle_index(entities: list[Entity]) -> dict[str, str]:
    return {h: e.id for e in entities for hs in e.accounts.values() for h in hs}


def norm_handle(h: str | None) -> str:
    return (h or "").strip().lstrip("@").lower()


_HANDLE_RE = re.compile(r"(?<![\w.@])@([A-Za-z0-9_][A-Za-z0-9_.]{1,49})")
_RT_RE = re.compile(r"^\s*RT\s+@", re.IGNORECASE)


def entity_post_flags(text: str | None, post_type: str | None, handles: dict[str, str]) -> tuple[bool, bool]:
    """Per i post degli ENTI (RF-SOCIAL-OBB-014): (è un repost, cita con @ un utente che non è un
    account di un ente). Il "RT @utente" iniziale del repost non conta come citazione."""
    t = text or ""
    is_repost = (post_type or "").lower() == "repost" or bool(_RT_RE.match(t))
    body = _RT_RE.sub("", t, count=1) if is_repost else t
    if is_repost:
        body = re.sub(r"^[A-Za-z0-9_.]+:?", "", body, count=1)
    cited = {h.rstrip(".").lower() for h in _HANDLE_RE.findall(body)}
    return is_repost, any(h and h not in handles for h in cited)


def classify_entities(text: str | None, author_handle: str | None, channel: str | None,
                      matcher: EntityMatcher, handles: dict[str, str]) -> EntityResult:
    source_type = source_type_of(channel)
    hits = matcher.match(text or "")
    author_entity = handles.get(norm_handle(author_handle))
    if author_entity is not None:
        return EntityResult(hits, author_entity, None, source_type, "ente", author_entity, False)
    t = target_of(hits)
    return EntityResult(hits, t.entity_id if t else None, t.kind if t else None, source_type, "utente", None,
                        source_type == "post")


class _Versions:
    """Versioni valide del Dizionario Enti ordinate per validità, con matcher costruiti al bisogno."""

    def __init__(self, db: Session, project_id: int):
        self.uploads = (db.query(DictionaryUpload)
                        .filter(DictionaryUpload.project_id == project_id, DictionaryUpload.kind == "enti",
                                DictionaryUpload.status == "valid", DictionaryUpload.deleted_at.is_(None))
                        .order_by(DictionaryUpload.effective_from, DictionaryUpload.id).all())
        self._starts = [u.effective_from for u in self.uploads]
        self._db = db
        self._cache: dict[int, tuple[EntityMatcher, dict[str, str]]] = {}

    def for_date(self, d: date | None):
        if not self.uploads:
            return None, None, None
        if d is None:
            d = datetime.now(timezone.utc).date()
        # a parità di data vince l'ultimo caricato (bisect_right → ultimo con start <= d); le mention
        # precedenti alla prima versione usano la prima (il primo dizionario definisce il perimetro
        # anche per lo storico importato)
        i = max(0, bisect.bisect_right(self._starts, d) - 1)
        up = self.uploads[i]
        if up.id not in self._cache:
            ents = entities_of(self._db, up)
            self._cache[up.id] = (EntityMatcher(ents), handle_index(ents))
        m, h = self._cache[up.id]
        return up, m, h


def run_entities(db: Session, project_id: int, job: dict | None = None) -> int:
    """Stadio A per tutte le mention del progetto. Ritorna il numero di mention elaborate."""
    versions = _Versions(db, project_id)
    base = (db.query(Mention.id, Mention.text, Mention.title, Mention.author_handle, Mention.channel,
                     Mention.published_at, Mention.post_type, Mention.language)
            .filter(Mention.project_id == project_id))
    if job is not None:
        job["total"] = base.count()
    done = 0

    def flush(chunk):
        ids = [r.id for r in chunk]
        existing = {e.mention_id: e for e in
                    db.query(MentionEnrichment).filter(MentionEnrichment.mention_id.in_(ids))}
        db.query(MentionEntity).filter(MentionEntity.mention_id.in_(ids)).delete(synchronize_session=False)
        deduced = []
        for r in chunk:
            day = r.published_at.date() if r.published_at else None
            up, matcher, handles = versions.for_date(day)
            if up is None:
                res = EntityResult([], None, None, source_type_of(r.channel), "utente", None,
                                   source_type_of(r.channel) == "post")
            else:
                res = classify_entities(content_of(r.title, r.text, source_type_of(r.channel)), r.author_handle,
                                        r.channel, matcher, handles)
            for h in res.hits:
                db.add(MentionEntity(project_id=project_id, mention_id=r.id, entity_key=h.entity_id,
                                     kind=h.kind, is_target=(h.entity_id == res.target),
                                     upload_id=up.id if up else None))
            enr = existing.get(r.id)
            if enr is None:
                enr = MentionEnrichment(mention_id=r.id, project_id=project_id)
                db.add(enr)
            elif enr.target_entity != res.target:
                for col in _RESET_ON_TARGET_CHANGE:
                    setattr(enr, col, None)
            enr.source_type, enr.author_role = res.source_type, res.author_role
            enr.author_entity, enr.is_private_user = res.author_entity, res.is_private_user
            enr.target_entity, enr.mention_kind = res.target, res.kind
            if res.author_role == "ente" and res.source_type == "post":
                enr.is_repost, enr.mentions_user = entity_post_flags(r.text, r.post_type, handles)
            else:
                enr.is_repost, enr.mentions_user = None, None
            # lingua (RF-SOCIAL-OBB-011): quella della fonte non si tocca; se manca si deduce dal testo, e
            # una lingua già dedotta si ricalcola a ogni esecuzione
            if (r.language or "").strip() and enr.language_origin != lg.DEDUCED:
                enr.language_origin = lg.SOURCE
            else:
                lang = lg.detect(content_of(r.title, r.text, source_type_of(r.channel))) or lg.UNDETERMINED
                enr.language_origin = lg.DEDUCED
                if lang != r.language:
                    deduced.append({"id": r.id, "language": lang})
        if deduced:
            db.bulk_update_mappings(Mention, deduced)
        db.commit()

    last_id = 0
    while True:   # keyset per id: commit tra i batch senza cursori aperti (sicuro su Postgres)
        chunk = base.filter(Mention.id > last_id).order_by(Mention.id).limit(BATCH).all()
        if not chunk:
            break
        flush(chunk)
        last_id = chunk[-1].id
        done += len(chunk)
        if job is not None:
            job["done"] = done
    return done
