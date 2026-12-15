"""Arricchimento RepTech — stadio A: enti menzionati, fonte, ruolo dell'autore.

Per ogni mention si usa la versione del Dizionario Enti in vigore alla data di pubblicazione
(le mention precedenti alla prima versione usano la prima: perimetro dello storico).
- post di un ACCOUNT dell'ente (handle nel dizionario): author_role="ente", target = ente autore;
- post di un utente: target = prima menzione esplicita, altrimenti prima implicita;
- utente privato = autore di un post che non è un ente, non è nell'elenco degli account non privati
  del progetto (coppia fonte + account, forme normalizzate) e che la fonte non dichiara con un tipo
  di account tra quelli «non privati» del progetto (`private_status`). Il motivo resta scritto in
  `non_private_reason`: «elenco:<categoria>» o «fonte:<tipo dichiarato>»; l'elenco prevale. Enti e
  articoli non cambiano. Elenco e parametro si leggono una volta a ogni esecuzione: tolta una voce
  e rieseguito lo stadio, l'autore torna privato.
Le coppie contenuto + ente (`mention_entity`) si aggiornano per (contenuto, ente) e non si ricreano:
la valutazione di ogni coppia si conserva, e si cancellano solo le coppie di enti non più nominati.
Se il target di una mention cambia (nuovo dizionario), sul contenuto si copia la valutazione della
coppia del nuovo ente principale (D13), che può anche essere vuota: in quel caso la ricalcola lo
stadio B. Le predizioni del registro di quel contenuto (tutti i modelli) si cancellano: valgono per il
testo mascherato verso il vecchio ente. Se il target non cambia la valutazione si conserva (niente
costo LLM ripetuto).

Lingua (RF-SOCIAL-OBB-011): questo stadio scorre già tutti i contenuti del progetto e crea la riga di
arricchimento, quindi fissa qui anche la lingua. Se la fonte la indica resta quella (origine
«fonte»), portata al codice a due lettere minuscolo quando è riconoscibile (`IT`, `ita`, `it-IT`,
`it_IT` → `it`; un valore non riconoscibile resta com'è, in minuscolo); se manca, o vale `und`, si
deduce dal testo con la regola di `core/language.py` e si scrive in
`Mention.language` (origine «dedotta»; `und` quando il testo non basta). A ogni esecuzione le lingue
dedotte si ricalcolano, quelle della fonte non si toccano.
"""
from __future__ import annotations

import bisect
import re
from dataclasses import dataclass
from datetime import date, datetime, timezone

from sqlalchemy.orm import Session

from app.models import DictionaryUpload, Mention, MentionEnrichment, MentionEntity, MentionPrediction
from app.reptech.core.dictionaries import Entity
from app.reptech.core import language as lg
from app.reptech.core.entities import EntityHit, EntityMatcher, target_of
from app.reptech.core.sources import content_of, source_type_of
from app.reptech.dictionaries_store import entities_of
from app.reptech.pairs import EVAL_FIELDS, copy_eval

BATCH = 1000


@dataclass
class EntityResult:
    hits: list[EntityHit]
    target: str | None
    kind: str | None
    source_type: str
    author_role: str
    author_entity: str | None
    is_private_user: bool       # prima dell'elenco e del tipo dichiarato: decide `private_status`


def handle_index(entities: list[Entity]) -> dict[str, str]:
    return {h: e.id for e in entities for hs in e.accounts.values() for h in hs}


def norm_handle(h: str | None) -> str:
    return (h or "").strip().lstrip("@").lower()


def norm_channel(c: str | None) -> str:
    """Fonte nella forma usata per riconoscere lo stesso utente (come `interlocutions._ch`)."""
    return (c or "").strip().lower()


REASON_LIST, REASON_SOURCE = "elenco", "fonte"
_REASON_MAX = 80        # lunghezza della colonna non_private_reason


def private_status(source_type: str, author_role: str, channel: str | None, author_handle: str | None,
                   author_type: str | None, listed: dict[tuple[str, str], str],
                   non_private_types: frozenset[str] | set[str]) -> tuple[bool, str | None]:
    """(è un utente privato, motivo per cui non lo è).

    `listed`: account non privati del progetto, (fonte normalizzata, account normalizzato) →
    categoria. `non_private_types`: valori del tipo di account dichiarato dalla fonte che significano
    «non privato», già senza maiuscole né spazi ai bordi. Per enti e articoli la distinzione non si
    applica: (False, None)."""
    if source_type != "post" or author_role != "utente":
        return False, None
    category = listed.get((norm_channel(channel), norm_handle(author_handle)))
    if category is not None:
        return False, f"{REASON_LIST}:{category}"[:_REASON_MAX]
    declared = (author_type or "").strip()
    if declared and declared.lower() in non_private_types:
        return False, f"{REASON_SOURCE}:{declared}"[:_REASON_MAX]
    return True, None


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
    from app.reptech import non_private, params as rp
    versions = _Versions(db, project_id)
    # elenco degli account non privati e tipi «non privati» del progetto: letti una volta
    par = rp.load(db, project_id)
    non_private_rev = rp.non_private_revision(db, project_id)     # prima di leggere l'elenco
    listed = non_private.index(db, project_id)
    non_private_types = frozenset(par["non_private_author_types"])
    base = (db.query(Mention.id, Mention.text, Mention.title, Mention.author_handle, Mention.channel,
                     Mention.published_at, Mention.post_type, Mention.language, Mention.author_type)
            .filter(Mention.project_id == project_id))
    if job is not None:
        job["total"] = base.count()
    done = 0

    def flush(chunk):
        ids = [r.id for r in chunk]
        existing = {e.mention_id: e for e in
                    db.query(MentionEnrichment).filter(MentionEnrichment.mention_id.in_(ids))}
        # coppie già scritte: si aggiornano per (contenuto, ente) e conservano la valutazione (I4)
        pairs = {(p.mention_id, p.entity_key): p for p in
                 db.query(MentionEntity).filter(MentionEntity.mention_id.in_(ids))}
        seen: set[tuple[int, str]] = set()
        retargeted: list[int] = []  # contenuti con un nuovo ente principale: predizioni da cancellare
        lang_updates = []          # lingue da scrivere su Mention (dedotte o normalizzate)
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
                key = (r.id, h.entity_id)
                if key in seen:          # stesso ente due volte nei risultati: vale il primo
                    continue
                seen.add(key)
                pair = pairs.get(key)
                if pair is None:
                    pair = pairs[key] = MentionEntity(project_id=project_id, mention_id=r.id,
                                                      entity_key=h.entity_id)
                    db.add(pair)
                pair.kind, pair.is_target = h.kind, (h.entity_id == res.target)
                pair.upload_id = up.id if up else None
            enr = existing.get(r.id)
            if enr is None:
                enr = MentionEnrichment(mention_id=r.id, project_id=project_id)
                db.add(enr)
            elif enr.target_entity != res.target:
                # D13: il contenuto prende la valutazione della coppia del nuovo ente principale;
                # se la coppia non c'è (o il target è vuoto) i campi tornano vuoti, come prima
                retargeted.append(r.id)
                new_pair = pairs.get((r.id, res.target)) if res.target is not None else None
                if new_pair is not None:
                    copy_eval(new_pair, enr)
                else:
                    for col in EVAL_FIELDS:
                        setattr(enr, col, None)
            enr.source_type, enr.author_role = res.source_type, res.author_role
            enr.author_entity = res.author_entity
            enr.is_private_user, enr.non_private_reason = private_status(
                res.source_type, res.author_role, r.channel, r.author_handle, r.author_type, listed,
                non_private_types)
            enr.target_entity, enr.mention_kind = res.target, res.kind
            if res.author_role == "ente" and res.source_type == "post":
                enr.is_repost, enr.mentions_user = entity_post_flags(r.text, r.post_type, handles)
            else:
                enr.is_repost, enr.mentions_user = None, None
            # lingua (RF-SOCIAL-OBB-011): quella della fonte non si tocca; se manca si deduce dal testo, e
            # una lingua già dedotta si ricalcola a ogni esecuzione
            # Una lingua indicata dalla fonte si porta alla forma dei dati (`lg.normalize_source`: `IT`,
            # `ita`, `it-IT` → `it`); `und` o vuota vale «non indicata»
            source_lang = lg.normalize_source(r.language) if enr.language_origin != lg.DEDUCED else None
            if source_lang is not None:
                enr.language_origin = lg.SOURCE
                if source_lang != r.language:
                    lang_updates.append({"id": r.id, "language": source_lang})
            else:
                lang = lg.detect(content_of(r.title, r.text, source_type_of(r.channel))) or lg.UNDETERMINED
                enr.language_origin = lg.DEDUCED
                if lang != r.language:
                    lang_updates.append({"id": r.id, "language": lang})
        # predizioni del registro (tutti i modelli) dei contenuti con un nuovo ente principale: valgono
        # per il testo mascherato verso il vecchio ente, né il confronto tra modelli (D10) né
        # `registry.activate` (D14) devono portarle sul nuovo
        if retargeted:
            db.query(MentionPrediction).filter(MentionPrediction.mention_id.in_(retargeted)) \
                .delete(synchronize_session=False)
        # coppie di enti non più nominati: dopo gli aggiornamenti, chiavi diverse da quelle scritte
        for key, pair in pairs.items():
            if key not in seen:
                db.delete(pair)
        if lang_updates:
            db.bulk_update_mappings(Mention, lang_updates)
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
    rp.mark_applied(db, project_id, par, rp.ENTITY_STAGE_KEYS, stage="entities", non_private_rev=non_private_rev)
    db.commit()
    return done
