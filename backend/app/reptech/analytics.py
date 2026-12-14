"""Indicatori RepTech per le sezioni Home, Social ed Enti (RF-WEB-DASH-HOME/SOC/GEN).

Filtri in SQL su colonne leggere (niente testo), aggregazioni in Python: somme per le quantità,
medie per gli score di sentiment (RF-WEB-DASH-GEN-OBB-002). Spam e duplicati esclusi.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import Boolean, literal, or_
from sqlalchemy.orm import Session

from app.models import DictionaryUpload, EntityStats, Interlocution, Mention, MentionEnrichment, SupervisedEntity
from app.reptech.core import outcome as oc
from app.reptech.core.labels import NEGATIVE_CLASSES, SENTIMENT_CLASSES
from app.reptech.pairs import distinct_contents, row_key

TOP_N = 10
_IN_CHUNK = 500               # id per istruzione IN (limite dei parametri: SQLite 999)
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
    model: int | None = None                  # RF-IA-RETR-OBB-001: risultati di un modello del registro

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


def entity_upload_on(db: Session, project_id: int, on: date) -> DictionaryUpload | None:
    """Versione valida del Dizionario Enti in vigore alla data `on`; se nessuna è in vigore, la più
    vecchia valida (il primo dizionario definisce il perimetro anche per lo storico precedente)."""
    from app.reptech.dictionaries_store import active_upload
    up = active_upload(db, project_id, "enti", on)
    if up is None:
        up = (db.query(DictionaryUpload)
              .filter(DictionaryUpload.project_id == project_id, DictionaryUpload.kind == "enti",
                      DictionaryUpload.status == "valid", DictionaryUpload.deleted_at.is_(None))
              .order_by(DictionaryUpload.effective_from, DictionaryUpload.id).first())
    return up


def entity_meta_on(db: Session, project_id: int, on: date) -> dict[str, dict]:
    """Anagrafica enti (come `entity_meta`) della versione in vigore alla data `on` (`entity_upload_on`)."""
    up = entity_upload_on(db, project_id, on)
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


def _where(q, project_id: int, f: ReptechFilters, meta: dict[str, dict], ent, topic, sent, score):
    """Filtri comuni delle due parti di `fetch_rows`, sulle colonne della riga: ente (`ent`),
    argomento (`topic`), giudizio (`sent`) e score (`score`) sono quelli della valutazione della riga."""
    E, M = MentionEnrichment, Mention
    q = q.filter(M.project_id == project_id, M.spam.isnot(True),
                 # promo/duplicati esclusi solo per gli utenti: le risposte standard del customer care
                 # dell'ente ("@utente ci scriva in DM") sono testi ripetuti ma sono risposte vere
                 or_(E.author_role == "ente", M.is_duplicate.isnot(True)),
                 E.excluded_reason.is_(None),        # fuori dal dataset di interesse (RF-NEWS-OBB-002)
                 E.target_entity.isnot(None))
    rng = f.date_range()
    if rng:
        q = q.filter(M.published_at >= rng[0], M.published_at < rng[1])
    keys = _entity_filter(f, meta)
    if keys is not None:
        q = q.filter(ent.in_(keys))
    if f.topics:
        q = q.filter(topic.in_(f.topics))
    if f.sentiments:
        q = q.filter(sent.in_(f.sentiments))
    if f.score_min is not None:
        q = q.filter(score >= f.score_min)
    if f.score_max is not None:
        q = q.filter(score <= f.score_max)
    if f.channels:
        q = q.filter(M.channel.in_(f.channels))
    if f.langs:
        q = q.filter(M.language.in_(f.langs))
    return q


def fetch_rows(db: Session, project_id: int, f: ReptechFilters, meta: dict[str, dict]):
    """Righe per gli indicatori: una per valutazione (coppia contenuto + ente, I4).

    - Una riga per contenuto, come prima delle coppie: ente principale (`target_entity`) e
      valutazione del contenuto, che per la coppia principale ne è la copia (D2); `is_primary` vero.
      Comprende i post degli enti, una riga sola sull'ente autore e senza giudizio (D6).
    - Una riga per ogni altra coppia **valutata** (`classified_at` non vuoto, D5) dei contenuti degli
      utenti (D6): `target_entity` e `mention_kind` della coppia, valutazione della coppia,
      `is_primary` falso. Gli argomenti non supervisionati (`topic_general`) restano del contenuto (D10).

    I filtri per ente e categoria agiscono sull'ente della riga; quelli per argomento, giudizio e score
    sulla valutazione della riga. Con un solo ente per testo le righe sono quelle di prima.

    Con `f.model` sentiment e interlocuzione vengono dalle predizioni di quel modello del registro
    (stesse mention, stessi filtri): confronto tra versioni e verifica del retraining. Le predizioni
    esistono solo per l'ente principale (D10): una riga per contenuto. Enti, topic a regole e
    abbinamento delle risposte restano quelli correnti."""
    from app.models import MentionEntity, MentionPrediction
    E, M, P = MentionEnrichment, Mention, MentionEntity
    S = E if f.model is None else MentionPrediction
    q = (db.query(M.id, M.published_at, M.channel, M.language, M.likes, M.shares, M.parent_external_id,
                  M.author_handle,
                  E.source_type, E.author_role, E.author_entity, E.is_private_user, E.target_entity,
                  E.mention_kind, S.sentiment_class.label("sentiment_class"),
                  S.sentiment_score.label("sentiment_score"), S.is_interlocution.label("is_interlocution"),
                  E.topic_primary, E.topic_evidence, E.topic_general,
                  S.tone.label("tone"), S.sentiment_refined_from.label("sentiment_refined_from"),
                  E.is_repost, E.mentions_user, literal(True, Boolean).label("is_primary"))
         .join(E, E.mention_id == M.id))
    if f.model is not None:
        q = q.outerjoin(S, (S.mention_id == M.id) & (S.model_id == f.model))
    rows = _where(q, project_id, f, meta, E.target_entity, E.topic_primary, S.sentiment_class,
                  S.sentiment_score).all()
    if f.model is not None:
        return rows
    pairs = (db.query(M.id, M.published_at, M.channel, M.language, M.likes, M.shares, M.parent_external_id,
                      M.author_handle,
                      E.source_type, E.author_role, E.author_entity, E.is_private_user,
                      P.entity_key.label("target_entity"), P.kind.label("mention_kind"),
                      P.sentiment_class, P.sentiment_score, P.is_interlocution,
                      P.topic_primary, P.topic_evidence, E.topic_general,
                      P.tone, P.sentiment_refined_from,
                      E.is_repost, E.mentions_user, literal(False, Boolean).label("is_primary"))
             .join(E, E.mention_id == M.id)
             .join(P, P.mention_id == M.id)
             # la coppia dell'ente principale è già la riga del contenuto; il filtro sul progetto della
             # coppia usa l'indice ix_mention_entity_project_classified
             .filter(P.project_id == project_id, E.author_role == "utente", P.classified_at.isnot(None),
                     P.entity_key != E.target_entity))
    return rows + _where(pairs, project_id, f, meta, P.entity_key, P.topic_primary, P.sentiment_class,
                         P.sentiment_score).all()


def positive_after_reiteration(ils) -> set[tuple]:
    """Chiavi (`mention_id`, `entity_key`) delle interlocuzioni (una per coppia contenuto + ente, D3) con esito positivo per cui l'utente ha dovuto
    riscrivere. Vale l'una o l'altra condizione (ogni interlocuzione conta al più una volta):
    - almeno una reiterazione che punta a loro (`reiteration_of`, di qualunque argomento) pubblicata
      prima del contenuto che dà l'esito;
    - sono esse stesse una reiterazione sullo stesso argomento di un'interlocuzione precedente
      (`reiteration_same_topic`, decisione Q15): l'utente ha riscritto sullo stesso argomento e questa
      volta ha ottenuto la soluzione. Una reiterazione su altro argomento non basta da sola.
    In una catena A → B (B riscrive A sullo stesso argomento) B conta per la seconda condizione; A
    conta solo se è positiva e B è pubblicata prima del suo esito. Serve l'intera tabella del
    progetto: la reiterazione può cadere in un altro periodo."""
    ils = list(ils)
    children: dict[int, list] = defaultdict(list)
    for il in ils:
        if il.reiteration_of and il.opened_at is not None:
            children[il.reiteration_of].append(il.opened_at)
    return {(il.mention_id, il.entity_key) for il in ils
            if il.outcome == oc.POSITIVE and il.outcome_at is not None
            and (bool(getattr(il, "reiteration_same_topic", False))
                 or any(t < il.outcome_at for t in children.get(il.id, ())))}


OUTCOME_BY_ENTITY_BEYOND = ("Esito positivo senza risposta: risoluzione dichiarata dall'ente il {date}, "
                            "oltre la finestra di risposta")
OUTCOME_BY_ENTITY_WITHIN = ("Esito positivo senza risposta: risoluzione dichiarata dall'ente il {date}, "
                            "in un post collegato all'interlocuzione ma non abbinato come risposta")


def outcome_roles(db: Session, project_id: int, ils) -> dict[int, str | None]:
    """{id del contenuto che dà l'esito: ruolo del suo autore («ente», «utente»)} per le interlocuzioni date."""
    ids = {il.outcome_mention_id for il in ils if il.outcome_mention_id}
    if not ids:
        return {}
    return dict(db.query(MentionEnrichment.mention_id, MentionEnrichment.author_role)
                .filter(MentionEnrichment.project_id == project_id, MentionEnrichment.mention_id.in_(ids)).all())


def positive_without_response_by_entity(il, outcome_role: str | None) -> bool:
    """Esito positivo senza risposta dell'ente dato da un post dell'ente (decisione Q17): nessuna risposta
    abbinata, esito positivo, contenuto dell'esito pubblicato da un account dell'ente. Si ricava dai dati
    salvati: la regola dell'esito (`interlocutions.detect_outcomes`) non cambia."""
    return (not il.response_mention_id and il.outcome == oc.POSITIVE and il.outcome_mention_id is not None
            and outcome_role == "ente")


def outcome_note(il, outcome_role: str | None, response_window_days: int) -> str | None:
    """Spiegazione per il lettore dei contenuti degli esiti positivi senza risposta dati da un post
    dell'ente, con la data dell'esito (UTC). «Oltre la finestra di risposta» solo se il post dell'ente è
    pubblicato oltre la finestra applicata dall'interlocuzione; prima di quel limite il post è collegato
    all'interlocuzione (stesso thread senza citazione, risposta a un altro post dell'utente) ma non è
    candidato come risposta. Nessuna spiegazione negli altri casi (anche esito dato dall'utente)."""
    if not positive_without_response_by_entity(il, outcome_role) or il.outcome_at is None:
        return None
    beyond = il.opened_at is None or il.outcome_at - il.opened_at > timedelta(days=response_window_days)
    return (OUTCOME_BY_ENTITY_BEYOND if beyond else OUTCOME_BY_ENTITY_WITHIN).format(
        date=il.outcome_at.strftime("%d/%m/%Y"))


def fetch_interlocutions(db: Session, project_id: int, keys) -> dict[tuple, Interlocution]:
    """Interlocuzioni delle righe date, per chiave (`mention_id`, `entity_key`) (D3, `pairs.row_key`).

    `keys` contiene chiavi di riga (`row_key`); un id di contenuto da solo vale per tutte le
    interlocuzioni di quel contenuto. Ogni riga porta `resolved_after_reiteration` (non è una colonna:
    si ricava qui dall'intera tabella del progetto, vedi `positive_after_reiteration`)."""
    keys = set(keys)
    if not keys:
        return {}
    pairs = {k for k in keys if isinstance(k, tuple)}
    ids = keys - pairs
    every = db.query(Interlocution).filter(Interlocution.project_id == project_id).all()
    after = positive_after_reiteration(every)
    out = {}
    for il in every:
        k = (il.mention_id, il.entity_key)
        if k in pairs or il.mention_id in ids:
            il.resolved_after_reiteration = k in after
            out[k] = il
    for k, il in principal_fallback(db, {(il.mention_id, il.entity_key): il for il in every}, pairs).items():
        il.resolved_after_reiteration = (il.mention_id, il.entity_key) in after
        out[k] = il
    return out


def principal_fallback(db: Session, ils: dict[tuple, Interlocution], keys) -> dict[tuple, Interlocution]:
    """Ripiego per la riga dell'ente principale senza la sua interlocuzione: {chiave: interlocuzione}.

    Caso: lo stadio degli enti ha cambiato l'ente principale del contenuto (D13) e la pipeline si è
    fermata prima delle interlocuzioni, che sono ancora sul vecchio ente. Per una chiave richiesta
    (`mention_id`, ente) senza interlocuzione in `ils` (chiave → interlocuzione) si usa l'unica
    interlocuzione del contenuto se: l'ente della chiave è il principale del contenuto e l'ente
    dell'interlocuzione non ha più una coppia (un'interlocuzione di un'altra coppia presente resta
    sua). Con più interlocuzioni sullo stesso contenuto nessun ripiego."""
    from app.models import MentionEntity
    by_mid: dict[int, list] = defaultdict(list)
    for il in ils.values():
        by_mid[il.mention_id].append(il)
    cand = {k for k in keys if k not in ils and len(by_mid.get(k[0], ())) == 1}
    if not cand:
        return {}
    mids = {k[0] for k in cand}
    target = dict(db.query(MentionEnrichment.mention_id, MentionEnrichment.target_entity)
                  .filter(MentionEnrichment.mention_id.in_(mids)))
    named = {tuple(x) for x in db.query(MentionEntity.mention_id, MentionEntity.entity_key)
             .filter(MentionEntity.mention_id.in_(mids))}
    out = {}
    for k in cand:
        il = by_mid[k[0]][0]
        if target.get(k[0]) == k[1] and (il.mention_id, il.entity_key) not in named:
            out[k] = il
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
    """Repost (shares) e like (RF-SOCIAL-OBB-013): totale, media, andamento mensile della media.

    Un valore mancante (la fonte non lo fornisce) non è uno zero: il totale somma i valori noti e la
    media divide per i soli post con valore noto (`available`); senza alcun valore noto la media è
    vuota. Lo zero dichiarato dalla fonte è un valore noto. Stessa regola mese per mese: un mese
    senza valori noti non ha un punto nell'andamento."""
    out = {}
    for key, attr in (("reposts", "shares"), ("likes", "likes")):
        known = [(r, v) for r in rows if (v := getattr(r, attr)) is not None]
        by_m: dict[str, list[int]] = defaultdict(list)
        for r, v in known:
            by_m[_month(r.published_at)].append(v)
        total = sum(v for _, v in known)
        out[key] = {"total": total, "avg": round(total / len(known), 2) if known else None,
                    "available": len(known),
                    "monthly_avg": [{"month": m, "avg": round(sum(v) / len(v), 2)}
                                    for m, v in sorted(by_m.items(), key=lambda x: x[0] or "") if m]}
    return out


def _authors(rows, top_n: int = 10) -> dict:
    """Post dello stesso utente verso uno o più enti (RF-SOCIAL-OBB-015): utenti distinti, utenti
    con più post, utenti che si rivolgono a più enti e i più attivi. L'utente è la coppia fonte +
    account nelle forme normalizzate (fonte senza maiuscole né spazi ai bordi, account senza `@`
    iniziale, maiuscole e spazi ai bordi: `Anna`, `anna` e `@anna` sulla stessa fonte sono un utente);
    lo stesso nome su due fonti sono due utenti. Un autore vuoto dopo la normalizzazione non conta.
    Nell'elenco dei più attivi la fonte accompagna il nome (`channel`); il nome è la forma scritta
    più frequente e, a parità, quella del primo post (data, poi id).

    Con una riga per valutazione (I4) i post si contano per contenuto, una volta sola (D8), e gli enti
    di un utente sono quelli di tutte le sue valutazioni: basta un post che nomina due enti per essere
    un utente che si rivolge a più enti (D12)."""
    from app.reptech.enrich import norm_channel, norm_handle
    posts: Counter = Counter()                      # chiave: (fonte, account) normalizzati
    ents: dict[tuple, set] = defaultdict(set)
    shown: dict[str, str] = {}                      # fonte come scritta nei dati, per l'elenco
    forms: dict[tuple, Counter] = defaultdict(Counter)
    first: dict[tuple, tuple] = {}                  # (utente, forma) → (data, id) del primo post
    seen: set = set()                               # contenuti già contati
    for r in rows:
        h = norm_handle(r.author_handle)
        if not h:
            continue
        ch = (r.channel or "").strip()
        u = (norm_channel(ch), h)
        if r.target_entity:
            ents[u].add(r.target_entity)
        if r.id in seen:
            continue
        seen.add(r.id)
        shown.setdefault(u[0], ch)
        posts[u] += 1
        form = (r.author_handle or "").strip()
        forms[u][form] += 1
        when = (0, r.published_at, r.id) if r.published_at is not None else (1, None, r.id)
        if (u, form) not in first or when < first[(u, form)]:
            first[(u, form)] = when

    def name(u):
        return min(forms[u], key=lambda f: (-forms[u][f], first[(u, f)]))

    top = sorted(posts, key=lambda u: (-posts[u], -len(ents[u]), u[1], u[0]))[:top_n]
    return {"users": len(posts), "multi_post_users": sum(1 for v in posts.values() if v > 1),
            "multi_entity_users": sum(1 for v in ents.values() if len(v) > 1),
            "avg_posts_per_user": round(sum(posts.values()) / len(posts), 2) if posts else None,
            "top": [{"author": name(u), "channel": shown[u[0]], "posts": posts[u], "entities": sorted(ents[u])}
                    for u in top]}


def entity_replies_to_private(db: Session, project_id: int, rows, inter: dict[tuple, Interlocution]) -> set[int]:
    """Post degli enti che rispondono a un post di un utente privato: il post padre (per id) è di un
    utente privato, oppure il post è la risposta abbinata a un'interlocuzione di un utente privato.

    Il periodo che conta è quello della risposta: l'interlocuzione abbinata si cerca nel database per
    `response_mention_id`, anche se è fuori da `rows` (domanda di fine mese, risposta del mese dopo).
    `inter` resta come ripiego per le interlocuzioni già caricate.

    Il risultato è un insieme di post dell'ente: un post che è la risposta di più interlocuzioni
    (RF-SOCIAL-OBB-015) vi compare una volta e conta una volta."""
    by_id = {r.id: r for r in rows}
    out = {il.response_mention_id for il in inter.values()
           if il.response_mention_id and getattr(by_id.get(il.mention_id), "is_private_user", False)}
    ente_ids = sorted({r.id for r in rows if r.author_role == "ente"})
    E, I, M = MentionEnrichment, Interlocution, Mention
    for i in range(0, len(ente_ids), _IN_CHUNK):          # a blocchi: limite dei parametri dei database
        out |= {rid for (rid,) in db.query(I.response_mention_id).join(E, E.mention_id == I.mention_id)
                .filter(I.project_id == project_id, I.response_mention_id.in_(ente_ids[i:i + _IN_CHUNK]),
                        E.is_private_user.is_(True))}
    parents = sorted({r.parent_external_id for r in rows if r.author_role == "ente" and r.parent_external_id})
    private_ext: set = set()
    for i in range(0, len(parents), _IN_CHUNK):
        private_ext |= {ext for (ext,) in db.query(M.external_id).join(E, E.mention_id == M.id)
                        .filter(M.project_id == project_id, M.external_id.in_(parents[i:i + _IN_CHUNK]),
                                E.is_private_user.is_(True))}
    out |= {r.id for r in rows if r.author_role == "ente" and r.parent_external_id in private_ext}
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
    return sorted(out, key=lambda x: (x["topic"] == "__none__", -x["count"], x["topic"]))   # "nessun topic" in fondo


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

def _general_breakdown(rows, general: dict[int, dict]) -> list[dict]:
    by: dict[int, list] = defaultdict(list)
    for r in rows:
        if r.topic_general is not None:
            by[r.topic_general].append(r)
    out = [{"topic": t, "label": (general.get(t) or {}).get("label", f"Topic {t}"),
            "keywords": (general.get(t) or {}).get("keywords", []), "count": len(v),
            "sentiment": _sentiment_split(v), "avg_score": _avg(x.sentiment_score for x in v)}
           for t, v in by.items()]
    return _with_pct(sorted(out, key=lambda x: (-x["count"], x["topic"])), len(rows))


def outcome_stats(il_rows) -> dict:
    """Esito sul totale delle interlocuzioni che hanno ricevuto risposta (RF-WEB-DASH-SOC-OBB-009).

    Quota di esito positivo e tempo medio di risoluzione contano solo le interlocuzioni con risposta,
    al numeratore come al denominatore. Gli esiti rilevati anche senza risposta dell'ente si contano
    a parte (`outcomes_all`, `resolved_all`), su tutte le interlocuzioni; `resolved_after_reiteration`
    conta, tra queste ultime, gli esiti positivi arrivati dopo che l'utente ha dovuto riscrivere
    (vedi `positive_after_reiteration`)."""
    il_rows = list(il_rows)
    answered = [il for il in il_rows if il.response_mention_id]
    c = Counter(il.outcome or oc.UNKNOWN for il in answered)
    c_all = Counter(il.outcome or (oc.UNKNOWN if il.response_mention_id else None) for il in il_rows)
    return {
        "outcomes_all": {k: c_all.get(k, 0) for k in oc.OUTCOMES}, "resolved_all": c_all.get(oc.POSITIVE, 0),
        # di cui dopo che l'utente ha dovuto riscrivere: reiterazione pubblicata prima dell'esito, oppure
        # interlocuzione che è essa stessa una reiterazione sullo stesso argomento (con o senza risposta)
        "resolved_after_reiteration": sum(1 for il in il_rows if il.outcome == oc.POSITIVE
                                          and getattr(il, "resolved_after_reiteration", False)),
        "answered": len(answered),
        "outcomes": {k: c.get(k, 0) for k in oc.OUTCOMES},
        "resolved": c.get(oc.POSITIVE, 0), "resolved_pct": _pct(c.get(oc.POSITIVE, 0), len(answered)),
        "private_handoff": sum(bool(il.private_handoff) for il in answered),
        "avg_resolution_minutes": _avg(il.resolution_minutes for il in answered if il.outcome == oc.POSITIVE),
        # tre tempi: intervento e le due componenti della risoluzione, sulle interlocuzioni che hanno il valore
        "avg_intervention_minutes": _avg(il.intervention_minutes for il in answered),
        "avg_entity_resolution_minutes": _avg(il.entity_resolution_minutes for il in answered),
        "avg_user_confirmation_minutes": _avg(il.user_confirmation_minutes for il in answered),
    }


def tone_breakdown(rows) -> list[dict]:
    """Ripartizione per tono (RF-SOCIAL-QUAL-001) con sentiment medio e % negativi per tono;
    "neutro" e i contenuti senza tono in fondo."""
    from app.reptech.core.tone import NEUTRAL, TONES
    by: dict[str, list] = defaultdict(list)
    for r in rows:
        t = getattr(r, "tone", None)
        if t:
            by[t].append(r)
    total = sum(len(v) for v in by.values())
    out = [{"tone": t, "label": TONES.get(t, {}).get("label", t), "count": len(v), "pct": _pct(len(v), total),
            "avg_score": _avg(x.sentiment_score for x in v),
            "negative_pct": _pct(sum(_is_neg(x) for x in v), len(v))} for t, v in by.items()]
    return sorted(out, key=lambda x: (x["tone"] == NEUTRAL, -x["count"], x["tone"]))


def social(rows, inter: dict[tuple, Interlocution], general: dict[int, dict] | None = None,
           anomalies: list[dict] | None = None, replies_to_private: set[int] | None = None) -> dict:
    """Sezione social. `rows` ha una riga per valutazione (`fetch_rows`), `inter` è per chiave di riga
    (`fetch_interlocutions`). D8: volumi, tipo di menzione, popolarità, utenti e argomenti non
    supervisionati si contano per contenuto (`distinct_contents`); giudizi, score, argomenti, tono e
    interlocuzioni (con risposte ed esiti) per valutazione. `posts.evaluations` è il numero di valutazioni.

    `replies_to_private`: da `entity_replies_to_private` (serve il DB per i post padre e per le
    interlocuzioni fuori periodo). Se assente, il ripiego è limitato alle interlocuzioni passate in
    `inter` il cui post è tra `rows`: una risposta a un'interlocuzione di un altro periodo non è
    riconosciuta. Chi ha il database deve passare `replies_to_private`."""
    user = [r for r in rows if _is_user_post(r)]                 # valutazioni
    posts = distinct_contents(user)                              # contenuti
    private_ev = [r for r in user if r.is_private_user]
    private = [r for r in posts if r.is_private_user]
    explicit = [r for r in posts if r.mention_kind == "explicit"]
    implicit = [r for r in posts if r.mention_kind == "implicit"]
    ente_posts = [r for r in rows if r.source_type == "post" and r.author_role == "ente"]
    if replies_to_private is None:
        by_id = {r.id: r for r in rows}
        replies_to_private = {il.response_mention_id for il in inter.values()
                              if il.response_mention_id
                              and getattr(by_id.get(il.mention_id), "is_private_user", False)}
    to_users = [r for r in ente_posts if r.parent_external_id or getattr(r, "mentions_user", None)
                or r.id in replies_to_private]
    no_repost = [r for r in ente_posts if not getattr(r, "is_repost", None)]
    by_m_ente = Counter(_month(r.published_at) for r in ente_posts)
    ils = [r for r in user if r.is_interlocution]
    il_rows = [inter[row_key(r)] for r in ils if row_key(r) in inter]
    ex_ils = [r for r in ils if r.mention_kind == "explicit"]
    answered_ex = [r for r in ex_ils if row_key(r) in inter and inter[row_key(r)].response_mention_id]
    answered_all = [r for r in ils if row_key(r) in inter and inter[row_key(r)].response_mention_id]
    ils_contents = distinct_contents(ils)
    reiter = [il for il in il_rows if il.reiteration_of]
    reiter_topic = [il for il in reiter if getattr(il, "reiteration_same_topic", False)]
    return {
        "posts": {
            "total": len(posts), "evaluations": len(user), "private": len(private),
            "explicit": len(explicit), "implicit": len(implicit),
            "explicit_private": sum(r.is_private_user for r in explicit),
            "implicit_private": sum(r.is_private_user for r in implicit),
            "implicit_pct": _pct(len(implicit), len(posts)),
            "monthly": _monthly_by_kind(posts),
            "sentiment": _sentiment_split(user), "avg_score": _avg(r.sentiment_score for r in user),
            "avg_score_private": _avg(r.sentiment_score for r in private_ev),
            "topics": _topics_breakdown(user),
            "topics_private": _topics_breakdown(private_ev),
            "general_topics": _general_breakdown(posts, general or {}),
            "tones": tone_breakdown(user),
            "authors": _authors(user),
            "tone_refined": sum(1 for r in user if getattr(r, "sentiment_refined_from", None)),
            "popularity": {"explicit": _popularity(explicit), "implicit": _popularity(implicit),
                           "all": _popularity(posts),
                           "explicit_private": _popularity([r for r in explicit if r.is_private_user]),
                           "implicit_private": _popularity([r for r in implicit if r.is_private_user]),
                           "private": _popularity(private)},
        },
        "entity_posts": {
            "total": len(ente_posts), "to_users": len(to_users), "to_users_pct": _pct(len(to_users), len(ente_posts)),
            "replies_to_private": sum(1 for r in ente_posts if r.id in replies_to_private),
            "no_repost": len(no_repost), "reposts": len(ente_posts) - len(no_repost),
            "citing_users": sum(1 for r in ente_posts if getattr(r, "mentions_user", None)),
            "monthly": [{"month": m, "count": c} for m, c in sorted(by_m_ente.items()) if m],
        },
        "interlocutions": {
            "total": len(ils), "explicit": len(ex_ils), "implicit": len(ils) - len(ex_ils),
            "monthly": _monthly_by_kind(ils),
            "reiterations": len(reiter), "reiterations_pct": _pct(len(reiter), len(ils)),
            "reiterations_same_topic": len(reiter_topic),
            "topics": _topics_breakdown(ils), "sentiment": _sentiment_split(ils),
            "general_topics": _general_breakdown(ils_contents, general or {}),
            "tones": tone_breakdown(ils),
            "authors": _authors(ils),
            "avg_score": _avg(r.sentiment_score for r in ils),
            "popularity": _popularity(ils_contents),
            "explicit_answered": len(answered_ex), "explicit_answered_pct": _pct(len(answered_ex), len(ex_ils)),
            "avg_first_response_minutes": _avg(inter[row_key(r)].response_minutes for r in answered_ex),
            # le stesse due misure su TUTTE le interlocuzioni (esplicite e implicite); il conteggio è `answered`
            "answered_pct": _pct(len(answered_all), len(ils)),
            "avg_first_response_minutes_all": _avg(inter[row_key(r)].response_minutes for r in answered_all),
            "response_methods": dict(Counter(il.match_method for il in il_rows)),
            **outcome_stats(il_rows),
            # esito positivo su TUTTE le interlocuzioni (con o senza risposta); `resolved_pct` resta su quelle con risposta
            "resolved_all_pct": _pct(sum(il.outcome == oc.POSITIVE for il in il_rows), len(ils)),
        },
        "anomalies": anomalies or [],
    }


def home(rows, inter: dict[tuple, Interlocution], meta: dict, stats: dict[str, dict]) -> dict:
    """Home. Totali di post e articoli per contenuto, interlocuzioni e argomenti per valutazione (D8);
    classifiche per ente sulle righe di quell'ente (D7)."""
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
        unanswered = sum(1 for r in v if not (row_key(r) in inter and inter[row_key(r)].response_mention_id))
        explicit_chart.append({"entity": k, "name": meta.get(k, {}).get("name", k), "explicit": len(v),
                               "unanswered": unanswered, "reclami": (stats.get(k) or {}).get("reclami"),
                               "negative_pct": _pct(sum(_is_neg(r) for r in v), len(v))})
    explicit_chart.sort(key=lambda x: (-x["explicit"], x["entity"]))
    return {
        "totals": {"posts": len(distinct_contents(user)), "interlocutions": len(ils),
                   "articles": len(distinct_contents(news))},
        "posts": {"top_volume": posts_vol, "top_negative": posts_neg},
        "interlocutions": {"top_volume": il_vol, "top_negative": il_neg},
        "explicit_chart": explicit_chart[:TOP_N],
        "articles": {"top_volume": news_vol, "top_negative": news_neg, "topics": _topics_breakdown(news)[:TOP_N]},
        "topics": _topics_breakdown(user)[:TOP_N],
    }


def entities_table(rows, inter: dict[tuple, Interlocution], meta: dict) -> list[dict]:
    """Una riga per ente, con tutte le valutazioni di quell'ente (D7): un contenuto vi compare al più una volta."""
    by: dict[str, list] = defaultdict(list)
    for r in rows:
        by[r.target_entity].append(r)
    out = []
    for k in sorted(set(by) | set(meta)):
        v = by.get(k, [])
        user = [r for r in v if _is_user_post(r)]
        ils = [r for r in user if r.is_interlocution]
        ex = [r for r in ils if r.mention_kind == "explicit"]
        answered = [r for r in ex if row_key(r) in inter and inter[row_key(r)].response_mention_id]
        outc = outcome_stats([inter[row_key(r)] for r in ils if row_key(r) in inter])
        m = meta.get(k, {})
        out.append({
            "entity": k, "name": m.get("name", k), "category": m.get("category"), "abi": m.get("abi"),
            "posts": len(user), "explicit": sum(r.mention_kind == "explicit" for r in user),
            "implicit": sum(r.mention_kind == "implicit" for r in user),
            "interlocutions": len(ils), "negative_pct": _pct(sum(_is_neg(r) for r in user), len(user)),
            "articles": sum(r.source_type == "news" for r in v),
            "avg_score": _avg(r.sentiment_score for r in user),
            "response_rate": _pct(len(answered), len(ex)),
            "avg_first_response_minutes": _avg(inter[row_key(r)].response_minutes for r in answered),
            "resolved_pct": outc["resolved_pct"], "avg_resolution_minutes": outc["avg_resolution_minutes"],
        })
    return sorted(out, key=lambda x: (-x["posts"], -x["articles"], x["entity"]))


# --- news, comparativa, approfondimento topic (ondata 2) -------------------------------------

ANOMALY_MIN_HISTORY = 3        # mesi precedenti necessari per stimare la norma
ANOMALY_MIN_COUNT = 3          # articoli minimi nel mese per segnalare una crescita
ANOMALY_Z = 2.0
SENTIMENT_DROP = 0.4           # calo dello score medio rispetto alla norma
SENTIMENT_NEG_AREA = -0.3      # ...fino all'area negativa
TOP_SOURCES = 5
TOP_TOPIC_SERIES = 5


def _is_news(r) -> bool:
    return r.source_type == "news"


def _with_pct(items: list[dict], total: int) -> list[dict]:
    return [{**i, "pct": _pct(i["count"], total)} for i in items]


def _keywords(rows) -> list[dict]:
    c = Counter(k for r in rows for k in (r.topic_evidence or []))
    return [{"keyword": k, "count": v} for k, v in sorted(c.items(), key=lambda x: (-x[1], x[0]))]


def _months_span(months: list[str]) -> list[str]:
    """Mesi consecutivi dal primo all'ultimo (i mesi senza articoli contano come zero)."""
    if not months:
        return []
    y, m = (int(x) for x in min(months).split("-"))
    end, out = max(months), []
    while f"{y:04d}-{m:02d}" <= end:
        out.append(f"{y:04d}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def _mean_std(v: list[float]) -> tuple[float, float]:
    mu = sum(v) / len(v)
    return mu, (sum((x - mu) ** 2 for x in v) / len(v)) ** 0.5


def detect_anomalies(articles, meta: dict, months_in_scope: set[str] | None = None) -> list[dict]:
    """Anomalie sugli articoli per ente (RF-NEWS-QUAN-002): crescita repentina degli articoli su
    tematiche di tutela (z-score sulla storia precedente, varianza minima 1 per non esplodere su
    serie piatte) e transizione dello score medio verso l'area negativa."""
    by_ent: dict[str, list] = defaultdict(list)
    for r in articles:
        if r.target_entity and r.published_at:
            by_ent[r.target_entity].append(r)
    span = _months_span(sorted({_month(r.published_at) for r in articles if r.published_at}))
    out = []
    for ent, rows in by_ent.items():
        name = meta.get(ent, {}).get("name", ent)
        vol = Counter(_month(r.published_at) for r in rows if r.topic_primary)
        scores: dict[str, list[float]] = defaultdict(list)
        for r in rows:
            if r.sentiment_score is not None:
                scores[_month(r.published_at)].append(r.sentiment_score)
        for i, m in enumerate(span):
            if months_in_scope is not None and m not in months_in_scope:
                continue
            hist = span[:i]
            if len(hist) >= ANOMALY_MIN_HISTORY:
                mu, sd = _mean_std([vol.get(h, 0) for h in hist])
                z = (vol.get(m, 0) - mu) / max(sd, 1.0)
                if vol.get(m, 0) >= ANOMALY_MIN_COUNT and z >= ANOMALY_Z:
                    out.append({"kind": "volume", "entity": ent, "name": name, "month": m,
                                "value": vol[m], "baseline": round(mu, 1), "severity": round(z, 1)})
            prev = [x for h in hist for x in scores.get(h, [])]
            cur = scores.get(m, [])
            if len(cur) >= ANOMALY_MIN_COUNT and len({h for h in hist if scores.get(h)}) >= 2:
                a, b = sum(cur) / len(cur), sum(prev) / len(prev)
                if a <= SENTIMENT_NEG_AREA and b - a >= SENTIMENT_DROP:
                    out.append({"kind": "sentiment", "entity": ent, "name": name, "month": m,
                                "value": round(a, 2), "baseline": round(b, 2), "severity": round(b - a, 2)})
    return sorted(out, key=lambda x: (x["month"], x["severity"]), reverse=True)[:20]


SOCIAL_ANOMALY_MIN = {"interlocutions": ANOMALY_MIN_COUNT, "reposts": 10, "likes": 10}
SOCIAL_ANOMALY_GROWTH = 2.0    # "repentina crescita": almeno il doppio della media dei mesi precedenti


def detect_social_anomalies(rows, meta: dict, months_in_scope: set[str] | None = None) -> list[dict]:
    """Anomalie sui post degli utenti per ente (RF-SOCIAL-QUAN-002): crescita repentina delle
    interlocuzioni, dei repost e dei like del mese rispetto ai mesi precedenti. Più prudente delle news
    (molti enti × 3 indicatori × mesi = molti confronti): deviazione minima pari al rumore di un
    conteggio (radice della media), valore almeno doppio della media e soglia minima assoluta."""
    user = [r for r in rows if _is_user_post(r) and r.target_entity and r.published_at]
    span = _months_span(sorted({_month(r.published_at) for r in user}))
    by_ent: dict[str, list] = defaultdict(list)
    for r in user:
        by_ent[r.target_entity].append(r)
    out = []
    for ent, rs in by_ent.items():
        name = meta.get(ent, {}).get("name", ent)
        series: dict[str, Counter] = {k: Counter() for k in SOCIAL_ANOMALY_MIN}
        for r in rs:
            m = _month(r.published_at)
            series["interlocutions"][m] += 1 if r.is_interlocution else 0
            series["reposts"][m] += r.shares or 0
            series["likes"][m] += r.likes or 0
        for i, m in enumerate(span):
            if (months_in_scope is not None and m not in months_in_scope) or i < ANOMALY_MIN_HISTORY:
                continue
            for kind, ser in series.items():
                mu, sd = _mean_std([ser.get(h, 0) for h in span[:i]])
                v = ser.get(m, 0)
                z = (v - mu) / max(sd, mu ** 0.5, 1.0)
                if v >= SOCIAL_ANOMALY_MIN[kind] and v >= SOCIAL_ANOMALY_GROWTH * mu and z >= ANOMALY_Z:
                    out.append({"kind": kind, "entity": ent, "name": name, "month": m,
                                "value": v, "baseline": round(mu, 1), "severity": round(z, 1)})
    return sorted(out, key=lambda x: (x["month"], x["severity"]), reverse=True)[:20]


def news(rows, general: dict[int, dict], anomalies: list[dict] | None = None) -> dict:
    """Sezione news database (RF-WEB-DASH-NEWS-OBB-001…004, RF-NEWS-OBB-006).
    Ambiti di tutela = topic del Dizionario Tematico; topic generali = cluster non supervisionati.

    Un articolo che nomina più enti ha una valutazione per ente (I16): articoli, articoli di tutela e
    topic generali si contano per articolo (D8, D10); giudizi, score e ambiti per valutazione, con le
    percentuali sul numero di valutazioni."""
    arts = [r for r in rows if _is_news(r)]                      # valutazioni
    contents = distinct_contents(arts)                           # articoli
    total, n_eval = len(contents), len(arts)
    tutela = [r for r in arts if r.topic_primary]
    split = _sentiment_split(arts)
    ambiti = _topics_breakdown(arts)
    by_topic: dict[str, list] = defaultdict(list)
    for r in arts:
        by_topic[r.topic_primary or "__none__"].append(r)
    ambiti = [{**a, "pct": _pct(a["count"], n_eval), "keywords": _keywords(by_topic[a["topic"]])[:15]}
              for a in ambiti]
    gen = _general_breakdown(contents, general)
    by_m: dict[str, Counter] = defaultdict(Counter)
    for r in arts:
        m = _month(r.published_at)
        if m:
            by_m[m][r.sentiment_class or "__none__"] += 1
    monthly = [{"month": m, **{c: cnt.get(c, 0) for c in SENTIMENT_CLASSES}, "total": sum(cnt.values())}
               for m, cnt in sorted(by_m.items())]
    series = [a["topic"] for a in ambiti if a["topic"] != "__none__"][:TOP_TOPIC_SERIES]
    by_mt: dict[str, Counter] = defaultdict(Counter)
    for r in arts:
        m = _month(r.published_at)
        if m:
            t = r.topic_primary if r.topic_primary in series else ("__other__" if r.topic_primary else "__none__")
            by_mt[m][t] += 1
    n_tutela = len(distinct_contents(tutela))
    return {
        "totals": {"articles": total, "tutela": n_tutela, "tutela_pct": _pct(n_tutela, total),
                   "avg_score": _avg(r.sentiment_score for r in arts),
                   "avg_score_tutela": _avg(r.sentiment_score for r in tutela),
                   "sentiment_tutela": _sentiment_split(tutela),
                   "unassigned_general": total - sum(g["count"] for g in gen)},
        "sentiment": [{"class": c, "count": split[c], "pct": _pct(split[c], n_eval)} for c in SENTIMENT_CLASSES],
        "ambiti": ambiti,
        "general": gen,
        "monthly_sentiment": monthly,
        "monthly_topics": {"series": series + ["__other__", "__none__"],
                           "rows": [{"month": m, **{t: c.get(t, 0) for t in series + ["__other__", "__none__"]}}
                                    for m, c in sorted(by_mt.items())]},
        "anomalies": anomalies or [],
    }


def _top_counts(values, n=TOP_SOURCES) -> list[dict]:
    c = Counter(v or "(sconosciuta)" for v in values)
    top = sorted(c.items(), key=lambda x: (-x[1], x[0]))
    out = [{"source": k, "count": v} for k, v in top[:n]]
    rest = sum(v for _, v in top[n:])
    return out + ([{"source": "altre", "count": rest}] if rest else [])


def comparison(rows) -> dict:
    """Sezione comparativa (RF-WEB-DASH-COMP-OBB-001): post degli utenti vs articoli nel tempo e per
    classe di sentiment, con i volumi per fonte (canale social / testata). Volumi per contenuto, score e
    classi di sentiment (con i volumi per fonte) per valutazione (D8)."""
    posts = [r for r in rows if _is_user_post(r)]
    arts = [r for r in rows if _is_news(r)]
    by_m: dict[str, dict[str, list]] = defaultdict(lambda: {"posts": [], "articles": []})
    for key, items in (("posts", posts), ("articles", arts)):
        for r in items:
            m = _month(r.published_at)
            if m:
                by_m[m][key].append(r)
    monthly = [{"month": m, "posts": len(distinct_contents(v["posts"])),
                "articles": len(distinct_contents(v["articles"])),
                "posts_score": _avg(r.sentiment_score for r in v["posts"]),
                "articles_score": _avg(r.sentiment_score for r in v["articles"])}
               for m, v in sorted(by_m.items())]
    sentiment = []
    for c in SENTIMENT_CLASSES:
        p = [r for r in posts if r.sentiment_class == c]
        a = [r for r in arts if r.sentiment_class == c]
        sentiment.append({"class": c, "posts": len(p), "articles": len(a),
                          "posts_pct": _pct(len(p), len(posts)), "articles_pct": _pct(len(a), len(arts)),
                          "posts_by_source": _top_counts(r.channel for r in p),
                          "articles_by_source": _top_counts(r.author_handle for r in a)})
    return {"totals": {"posts": len(distinct_contents(posts)), "articles": len(distinct_contents(arts)),
                       "posts_score": _avg(r.sentiment_score for r in posts),
                       "articles_score": _avg(r.sentiment_score for r in arts)},
            "monthly": monthly, "sentiment": sentiment}


def topic_detail(rows, topic: str, meta: dict) -> dict:
    """Approfondimento su un ambito di tutela (RF-WEB-DASH-HOME-OBB-005): concentrazione degli enti,
    andamento di post e articoli, sentiment e parole chiave che hanno determinato la classificazione.
    L'ambito è quello della valutazione: post e articoli (anche nel mese) si contano per contenuto,
    interlocuzioni, sentiment, enti e parole chiave per valutazione (D8)."""
    sel = [r for r in rows if r.topic_primary == topic and (_is_user_post(r) or _is_news(r))]
    posts = [r for r in sel if _is_user_post(r)]
    arts = [r for r in sel if _is_news(r)]
    by_ent: dict[str, list] = defaultdict(list)
    for r in sel:
        by_ent[r.target_entity].append(r)
    ents = [{"entity": k, "name": meta.get(k, {}).get("name", k), "posts": sum(_is_user_post(x) for x in v),
             "articles": sum(_is_news(x) for x in v), "count": len(v), "share_pct": _pct(len(v), len(sel)),
             "negative_pct": _pct(sum(_is_neg(x) for x in v), len(v)), "avg_score": _avg(x.sentiment_score for x in v)}
            for k, v in by_ent.items() if k]
    by_m: dict[str, Counter] = defaultdict(Counter)
    for r in distinct_contents(sel):
        m = _month(r.published_at)
        if m:
            by_m[m]["articles" if _is_news(r) else "posts"] += 1
    return {"topic": topic, "totals": {"posts": len(distinct_contents(posts)), "articles": len(distinct_contents(arts)),
                                       "interlocutions": sum(bool(r.is_interlocution) for r in posts),
                                       "avg_score": _avg(r.sentiment_score for r in sel)},
            "sentiment": _sentiment_split(sel),
            "entities": sorted(ents, key=lambda x: (-x["count"], x["entity"])),
            "monthly": [{"month": m, "posts": c.get("posts", 0), "articles": c.get("articles", 0)}
                        for m, c in sorted(by_m.items())],
            "keywords": _keywords(sel)[:20]}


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
    """Valori disponibili per i menu dei filtri. Gli argomenti comprendono quelli delle coppie valutate (I4)."""
    from app.models import MentionEntity
    E, M = MentionEnrichment, Mention
    base = db.query(M).join(E, E.mention_id == M.id).filter(M.project_id == project_id, E.target_entity.isnot(None))
    months = sorted({_month(d) for (d,) in base.with_entities(M.published_at).distinct() if d})
    return {
        "entities": sorted(meta.values(), key=lambda m: m["name"]),
        "categories": sorted({m["category"] for m in meta.values() if m.get("category")}),
        "topics": sorted({t for (t,) in base.with_entities(E.topic_primary).distinct() if t}
                         | {t for (t,) in db.query(MentionEntity.topic_primary).distinct()
                            .filter(MentionEntity.project_id == project_id, MentionEntity.classified_at.isnot(None))
                            if t}),
        "channels": sorted({c for (c,) in base.with_entities(M.channel).distinct() if c}),
        "langs": sorted({x for (x,) in base.with_entities(M.language).distinct() if x}),
        "months": months, "years": sorted({m[:4] for m in months}),
        "sentiments": list(SENTIMENT_CLASSES),
        "topic_names": topic_names(db, project_id),
        "models": _models_meta(db, project_id),
    }


def _models_meta(db: Session, project_id: int) -> list[dict]:
    from app.reptech.registry import list_models
    return [{"id": m["id"], "label": m["label"], "version": m["version"], "active": m["active"],
             "predictions": m["predictions"]} for m in list_models(db, project_id) if m["predictions"]]
