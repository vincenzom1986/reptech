"""Arricchimento RepTech — stadio C: prima risposta dell'ente e reiterazioni (RF-SOCIAL-OBB-004…006).

Abbinamento interlocuzione → prima risposta dell'ente (al più una per interlocuzione):
1. metadati: post dell'account dell'ente con `parent_external_id` = id del post dell'utente,
   oppure stesso `thread_id` e menzione dell'utente sulla stessa fonte;
2. euristica: post dell'account dell'ente, stessa fonte, che menziona @utente entro 7 giorni.
La menzione `@nome` indica l'utente solo sulla fonte del post che la contiene (l'utente è fonte + account).
Ogni interlocuzione prende, tra i post candidati validi (metadati a qualunque distanza, euristica entro
la finestra), il primo nel tempo, qualunque sia il metodo (decisione Q16); a parità di istante i
metadati prima dell'euristica, poi l'id più basso. Un post dell'ente pubblicato prima
dell'interlocuzione non è mai una sua risposta.
Lo stesso post dell'ente può essere la prima risposta di più interlocuzioni (RF-SOCIAL-OBB-015): di
utenti diversi tutti citati nel post, e dello stesso utente per tutte le sue interlocuzioni
precedenti che ricadono nei criteri. Il tempo di prima risposta si misura da ciascuna
interlocuzione. Il metodo è salvato (`match_method`) per la spiegabilità.

Reiterazione (RF-SOCIAL-OBB-006): stesso utente → stesso ente entro 7 giorni dall'interlocuzione
precedente; ognuna punta alla precedente (catena). L'utente è la coppia fonte + account: la fonte
è la piattaforma su cui vive l'account (`Mention.channel`, confrontata senza maiuscole né spazi),
quindi lo stesso nome su due fonti diverse sono due utenti. L'argomento non entra nella regola; a parte si
registra se esiste, nella stessa finestra, una precedente con lo stesso argomento principale
(`reiteration_same_topic`). «Stesso argomento» richiede un argomento presente e uguale in entrambe:
un'interlocuzione senza argomento non è mai sullo stesso argomento di un'altra, nemmeno di una
anch'essa senza argomento; resta una reiterazione nel conteggio generale.

Esito (RF-SOCIAL-OBB-008, RF-WEB-DASH-SOC-OBB-009): se la risposta abbinata dichiara la risoluzione
(`entity_signal` positivo) l'esito è positivo e il contenuto che lo dà è la risposta stessa, salvo
smentita: un post collegato dell'utente con segnale negativo, o una reiterazione sullo stesso
argomento, nella finestra dell'esito dopo la risposta rende l'esito negativo (contenuto: la prima
smentita); un segnale positivo dell'utente non cambia nulla. Altrimenti vale il primo segnale decisivo (regole in
`core/outcome.py`) nei 14 giorni successivi alla risposta dell'ente oppure, per le interlocuzioni
senza risposta, nei 14 giorni successivi all'interlocuzione, tra i contenuti collegati allo
scambio: post dello stesso utente (stessa fonte e stesso account) in risposta alla risposta, nello stesso thread o verso lo stesso ente
sullo stesso canale; post dell'ente che citano l'utente sulla stessa fonte dell'interlocuzione o
stanno nello stesso thread.
La reiterazione sullo stesso argomento è di per sé un esito negativo. Un'interlocuzione successiva
dello stesso utente su altro argomento (o senza argomento) è un problema nuovo e non dice nulla sulla
precedente, qualunque sia la distanza: non è collegata per il solo fatto di essere rivolta allo
stesso ente sullo stesso canale; conta, valutata come ogni altro post dell'utente, solo se è una
risposta diretta nello scambio o sta nello stesso thread. Un'interlocuzione successiva sullo stesso
argomento oltre la finestra di reiterazione resta collegata e si valuta dal testo. Il confronto è per
coppia (interlocuzione valutata, post successivo), non per post.
Con risposta e senza segnali l'esito è «in privato» (la risposta sposta altrove la conversazione)
o «non determinato»; senza risposta e senza segnali l'interlocuzione resta senza esito, e non
esiste «in privato». Il tempo di risoluzione si valorizza solo dove c'è una risposta.

Tre tempi (RF-SOCIAL-OBB-005), in minuti dall'interlocuzione e solo dove c'è una risposta:
- prima risposta (`response_minutes`);
- intervento (`intervention_*`): il primo post dell'ente collegato all'interlocuzione, cioè la
  risposta stessa oppure un post successivo dell'ente collegato con gli stessi criteri dell'esito ed
  entro la stessa finestra, che mostra una presa in carico concreta: invita a proseguire in
  privato oppure dichiara la risoluzione (`entity_signal` positivo);
- risoluzione, divisa in due: dichiarata dall'ente (`entity_resolution_minutes`: primo post dell'ente
  collegato, risposta compresa, con `entity_signal` positivo; il solo invito in privato non conta) e
  confermata dall'utente (`user_confirmation_minutes`: primo post successivo dello stesso utente,
  collegato, con segnale positivo). Ciascuna si valorizza se l'evento esiste nella finestra,
  qualunque dei due abbia dato l'esito e anche se l'esito è negativo.
`resolution_minutes` resta il tempo fino al contenuto che dà l'esito positivo.

Le tre durate citate sopra (7 giorni per la risposta per vicinanza, 7 per la reiterazione, 14 per
l'esito) sono i valori predefiniti: per ciascun progetto le decide il RepTech Supervisor
(`app/reptech/params.py`, parametri `response_window_days`, `reiteration_window_days`,
`resolution_window_days`) e valgono dal ricalcolo successivo.

Contenuto che nomina più enti (I4, D3, D9): l'interlocuzione è per coppia contenuto + ente. Un post
che interpella due enti dà due interlocuzioni (una riga `interlocution` per (`mention_id`,
`entity_key`)), ciascuna con la propria risposta, le proprie reiterazioni e il proprio esito. Nei
dizionari delle funzioni qui sotto l'«id» di un'interlocuzione è la chiave della coppia e
`mention_id` è l'id del post (se manca, l'id è anche l'id del post: un ente per testo); ogni
confronto con un post usa l'id del post. Il collegamento «stesso ente, stesso canale» di un post
successivo vale se il post nomina l'ente (ha una coppia per quell'ente) e il segnale usa il giudizio
di quella coppia, se c'è, altrimenti quello del contenuto (D9).
"""
from __future__ import annotations

import re
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from app.models import Interlocution, Mention, MentionEnrichment, MentionEntity
from app.reptech import params as rp
from app.reptech.core import outcome as oc

# Predefiniti delle tre finestre: per progetto le decide il Supervisore (`app/reptech/params.py`)
RESPONSE_WINDOW = timedelta(days=7)
REITERATION_WINDOW = timedelta(days=7)
RESOLUTION_WINDOW = timedelta(days=14)
_MENTION_RE = re.compile(r"(?<![\w@])@([A-Za-z0-9_][A-Za-z0-9_.]*[A-Za-z0-9_]|[A-Za-z0-9_])")


def extract_mentions(text: str | None) -> set[str]:
    return {m.lower() for m in _MENTION_RE.findall(text or "")}


def _naive(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt


def _ch(c: str | None) -> str:
    return (c or "").strip().lower()


def _post_id(il: dict):
    """Id del post di un'interlocuzione: `mention_id` se l'id è quello della coppia, altrimenti l'id."""
    return il.get("mention_id", il["id"])


def _named(u: dict) -> dict:
    """{ente: giudizio della coppia o None} degli enti nominati dal post `u` (D9). Senza la chiave
    `entities` il post nomina solo il suo ente principale (`target_entity`), senza giudizio di coppia."""
    if "entities" in u:
        return u["entities"]
    return {u["target_entity"]: None} if u.get("target_entity") else {}


def _user(d: dict) -> tuple[str, str]:
    """Chiave dell'utente: fonte (piattaforma dell'account) + nome dell'account, entrambi nelle forme
    normalizzate (`_ch`, `_handle`). Un account vuoto dopo la normalizzazione non è nessuno."""
    return (_ch(d.get("channel")), _handle(d.get("author")))


def match_responses(interlocutions: list[dict], entity_posts: list[dict],
                    response_window: timedelta = RESPONSE_WINDOW) -> dict[int, tuple[int, str]]:
    """{id dell'interlocuzione: (id del post dell'ente, metodo)}: la prima risposta di ciascuna.

    Candidati validi, sempre post dell'ente interpellato pubblicati dopo l'interlocuzione:
    - collegamento dichiarato dalla fonte («metadata»: risposta diretta, oppure stesso thread con
      citazione dell'utente sulla stessa fonte), a qualunque distanza;
    - vicinanza («heuristic»: citazione dell'utente sulla stessa fonte), solo entro `response_window`.

    La prima risposta è il candidato valido pubblicato per primo (decisione Q16), qualunque sia il
    metodo; a parità di istante prevale il collegamento dichiarato, poi l'id più basso. Il metodo
    restituito è quello del post scelto. Un post dell'ente non è riservato a una sola interlocuzione:
    può comparire come risposta di più d'una."""
    out: dict[int, tuple[int, str]] = {}
    for il in interlocutions:
        t0 = il["published_at"]
        best: tuple[float, int, int, str] | None = None    # (secondi, metodo: 0 dichiarato, post, metodo)
        for p in entity_posts:
            if p["entity_key"] != il["entity_key"] or p["published_at"] is None or t0 is None:
                continue
            dt = (p["published_at"] - t0).total_seconds()
            if dt <= 0:
                continue
            by_parent = bool(il.get("external_id")) and p.get("parent_external_id") == il["external_id"]
            cited = _ch(p["channel"]) == _ch(il["channel"]) and _user(il)[1] in p["mentions"]   # fonte + account
            by_thread = bool(il.get("thread_id")) and p.get("thread_id") == il["thread_id"] and cited
            if by_parent or by_thread:
                cand = (dt, 0, p["id"], "metadata")
            elif dt <= response_window.total_seconds() and cited:
                cand = (dt, 1, p["id"], "heuristic")
            else:
                continue
            if best is None or cand < best:
                best = cand
        if best is not None:
            out[il["id"]] = (best[2], best[3])
    return out


def find_reiterations(interlocutions: list[dict], same_topic: bool = False,
                      reiteration_window: timedelta = REITERATION_WINDOW) -> dict[int, int]:
    """{id: id dell'interlocuzione precedente}. Senza `same_topic` la precedente è la più recente
    dello stesso utente (fonte + account) verso lo stesso ente entro `reiteration_window` (7 giorni
    se non indicata, RF-SOCIAL-OBB-006); con `same_topic`
    è la più recente che ha anche lo stesso argomento principale, presente in entrambe (due
    argomenti assenti non sono lo stesso argomento)."""
    groups: dict[tuple, list[dict]] = {}
    for il in interlocutions:
        if il["published_at"] is not None and _user(il)[1]:
            groups.setdefault((_user(il), il["entity_key"]), []).append(il)
    out: dict[int, int] = {}
    for items in groups.values():
        items.sort(key=lambda x: (x["published_at"], x["id"]))
        for i, cur in enumerate(items):
            for prev in reversed(items[:i]):
                gap = cur["published_at"] - prev["published_at"]
                if gap > reiteration_window:
                    break
                if gap > timedelta(0) and (not same_topic or (cur.get("topic") and prev.get("topic") == cur["topic"])):
                    out[cur["id"]] = prev["id"]
                    break
    return out


def _same_topic(a: str | None, b: str | None) -> bool:
    """Stesso argomento principale: presente in entrambi e uguale."""
    return bool(a) and a == b


def _handle(h: str | None) -> str:
    return (h or "").strip().lstrip("@").lower()


_NO_TOPIC = object()      # il post non è un'interlocuzione verso l'ente valutato


def detect_outcomes(interlocutions: list[dict], responses: dict[int, tuple[int, str]],
                    entity_posts: list[dict], user_posts: list[dict], reiterations: dict[int, int],
                    interlocution_topics: dict[int, str | None] | None = None,
                    resolution_window: timedelta = RESOLUTION_WINDOW) -> dict[int, dict]:
    """Esito delle interlocuzioni → {id: {outcome, mention_id, at, private_handoff, intervention_id,
    intervention_at, entity_resolution_at, user_confirmation_at}}.

    Le ultime quattro chiavi (intervento, risoluzione dichiarata dall'ente, conferma dell'utente) sono
    valorizzate solo per le interlocuzioni con risposta, quando l'evento esiste.

    Le finestre qui sotto durano `resolution_window` (14 giorni se non indicata).
    Con risposta: finestra di 14 giorni dalla risposta; senza segnali decisivi l'esito è «in privato»
    o «non determinato». Senza risposta: finestra di 14 giorni dall'interlocuzione, stessi criteri di
    collegamento e stessi segnali; senza segnali decisivi l'interlocuzione non compare nel risultato
    (resta senza esito) e non è mai «in privato».

    `reiterations`: reiterazioni sullo stesso argomento (esito negativo della precedente), fra chiavi
    di interlocuzioni dello stesso ente.
    `interlocution_topics`: argomento principale dei post dell'utente che sono a loro volta
    interlocuzioni, per coppia ({(id del post, ente): argomento}) oppure, con un ente per testo, per
    post ({id del post: argomento}). Per questi il collegamento generico «stesso ente e stesso canale»
    vale solo se l'argomento della coppia verso l'ente valutato è presente e uguale a quello
    dell'interlocuzione valutata (come per la reiterazione sullo stesso argomento); restano la
    risposta diretta e il thread. Gli altri post dell'utente sono collegati come sempre.

    Post dell'utente (`user_posts`): il collegamento «stesso ente» vale se il post nomina l'ente
    dell'interlocuzione (`entities`, D9); il segnale usa il giudizio della coppia per quell'ente se
    c'è, altrimenti `sentiment_class` del contenuto."""
    topics = interlocution_topics or {}
    ep = {p["id"]: p for p in entity_posts}
    by_author: dict[tuple[str, str], list[dict]] = defaultdict(list)     # utente = fonte + account
    for u in user_posts:
        if u["published_at"] is not None and _user(u)[1]:          # autore vuoto: nessuno
            by_author[_user(u)].append(u)
    post_of = {il["id"]: _post_id(il) for il in interlocutions}
    children: dict = defaultdict(set)              # {interlocuzione: id dei post che la reiterano}
    for cur, prev in reiterations.items():
        children[prev].add(post_of.get(cur, cur))
    out: dict[int, dict] = {}
    for il in interlocutions:
        resp = responses.get(il["id"])
        if resp:
            r = ep.get(resp[0])
            if r is None or r["published_at"] is None:
                continue
            t0 = r["published_at"]
        else:
            r, t0 = None, il["published_at"]
            if t0 is None:
                continue
        t1 = t0 + resolution_window
        refs = {x for x in ((r or {}).get("external_id"), il.get("external_id")) if x}
        events: list[tuple] = []
        entity_events: list[tuple] = []      # (quando, id, segnale, testo) dei post dell'ente collegati
        mine = set()
        for u in by_author.get(_user(il), []) if _user(il)[1] else ():
            if u["id"] == _post_id(il) or not (t0 < u["published_at"] <= t1):
                continue
            reit = u["id"] in children[il["id"]]
            named = _named(u)
            tkey = (u["id"], il["entity_key"])
            u_topic = topics[tkey] if tkey in topics else topics.get(u["id"], _NO_TOPIC)
            linked = (reit or (u.get("parent_external_id") in refs)
                      or (il.get("thread_id") and u.get("thread_id") == il["thread_id"])
                      or (il["entity_key"] in named and _ch(u["channel"]) == _ch(il["channel"])
                          and (u_topic is _NO_TOPIC or _same_topic(u_topic, il.get("topic")))))
            if not linked:
                continue
            if u.get("external_id"):
                mine.add(u["external_id"])
            judgment = named.get(il["entity_key"])
            sig = oc.NEGATIVE if reit else oc.user_signal(
                u.get("text"), judgment if judgment is not None else u.get("sentiment_class"))
            events.append((u["published_at"], u["id"], sig))
        user_events = list(events)
        for p in entity_posts:
            if ((r is not None and p["id"] == r["id"]) or p["entity_key"] != il["entity_key"]
                    or p["published_at"] is None
                    or not (t0 < p["published_at"] <= t1)):
                continue
            cited = _ch(p["channel"]) == _ch(il["channel"]) and _user(il)[1] in p["mentions"]   # fonte + account
            if (cited or (il.get("thread_id") and p.get("thread_id") == il["thread_id"])
                    or (p.get("parent_external_id") and p["parent_external_id"] in mine)):
                sig = oc.entity_signal(p.get("text"))
                events.append((p["published_at"], p["id"], sig))
                entity_events.append((p["published_at"], p["id"], sig, p.get("text")))
        private = r is not None and oc.is_private_handoff(r.get("text"))
        if r is not None and oc.entity_signal(r.get("text")) == oc.POSITIVE:
            # la risposta dichiara la risoluzione: esito positivo dalla risposta stessa, salvo smentita
            # dell'utente nella finestra (post collegato negativo o reiterazione sullo stesso argomento)
            hit = next((e for e in sorted(user_events, key=lambda e: (e[0], e[1])) if e[2] == oc.NEGATIVE),
                       (t0, r["id"], oc.POSITIVE))
        else:
            hit = next((e for e in sorted(events, key=lambda e: (e[0], e[1])) if e[2]), None)
        if hit:
            out[il["id"]] = {"outcome": hit[2], "mention_id": hit[1], "at": hit[0], "private_handoff": private}
        elif r is not None:
            out[il["id"]] = {"outcome": oc.PRIVATE if private else oc.UNKNOWN, "mention_id": None, "at": None,
                             "private_handoff": private}
        if il["id"] in out:
            times = {"intervention_id": None, "intervention_at": None, "entity_resolution_at": None,
                     "user_confirmation_at": None}
            if r is not None:
                # post dell'ente collegati, risposta compresa: (quando, id, invita in privato, dichiara risolto)
                ents = sorted([(r["published_at"], r["id"], private, oc.entity_signal(r.get("text")) == oc.POSITIVE)]
                              + [(at, pid, oc.is_private_handoff(text), sig == oc.POSITIVE)
                                 for at, pid, sig, text in entity_events])
                first = next((e for e in ents if e[2] or e[3]), None)
                if first:
                    times["intervention_id"], times["intervention_at"] = first[1], first[0]
                times["entity_resolution_at"] = next((e[0] for e in ents if e[3]), None)
                times["user_confirmation_at"] = min((at for at, _, sig in user_events if sig == oc.POSITIVE),
                                                    default=None)
            out[il["id"]].update(times)
    return out


def run_interlocutions(db: Session, project_id: int, job: dict | None = None) -> int:
    """Ricostruisce la tabella `interlocution` del progetto (idempotente).

    Stesso perimetro degli indicatori (`analytics.fetch_rows`): fuori lo spam; fuori i duplicati dei
    post degli utenti, non quelli degli enti (le risposte standard sono testi ripetuti ma vere).

    Un'interlocuzione è per definizione un post di un utente: sono candidate solo le righe con
    `author_role == "utente"` e `source_type == "post"`. L'etichetta `is_interlocution` da sola non
    basta: resta sul contenuto anche quando una versione successiva del Dizionario Enti riconosce
    l'autore come account di un ente.

    Un candidato per coppia contenuto + ente con `is_interlocution` vero, e una riga `interlocution`
    per coppia (D3). Un contenuto valutato solo sulla propria riga (la coppia dell'ente principale non è
    valutata o manca) vale per l'ente principale, come prima della valutazione per coppia; non si
    duplica quando la coppia principale è valutata. Il numero restituito conta le coppie.

    Le tre finestre (risposta per vicinanza, reiterazione, esito) sono i parametri del progetto
    (`app/reptech/params.py`); a fine ricostruzione i valori usati e la versione delle regole vengono
    annotati sulla riga dei parametri (creata se manca)."""
    par = rp.load(db, project_id)
    response_window = timedelta(days=par["response_window_days"])
    reiteration_window = timedelta(days=par["reiteration_window_days"])
    resolution_window = timedelta(days=par["resolution_window_days"])
    scope = (MentionEnrichment.project_id == project_id, MentionEnrichment.excluded_reason.is_(None),
             MentionEnrichment.author_role == "utente", MentionEnrichment.source_type == "post",
             Mention.spam.isnot(True), Mention.is_duplicate.isnot(True))
    cols = (Mention.id, Mention.external_id, Mention.thread_id, Mention.author_handle, Mention.channel,
            Mention.published_at)
    # candidati per coppia (D3): ogni coppia con `is_interlocution` vero; una coppia non valutata ha
    # `is_interlocution` vuoto e non ne genera (D5)
    by_pair = (db.query(*cols, MentionEntity.entity_key, MentionEntity.kind, MentionEntity.topic_primary)
               .join(MentionEnrichment, MentionEnrichment.mention_id == Mention.id)
               .join(MentionEntity, MentionEntity.mention_id == Mention.id)
               .filter(*scope, MentionEntity.is_interlocution.is_(True)).all())
    # contenuti valutati solo sulla riga del contenuto (dati precedenti alla valutazione per coppia, o
    # scritti a mano): vale il contenuto per l'ente principale, se la sua coppia non è valutata o manca
    primary = and_(MentionEntity.mention_id == Mention.id, MentionEntity.entity_key == MentionEnrichment.target_entity,
                   MentionEntity.is_target.is_(True))
    by_content = (db.query(*cols, MentionEnrichment.target_entity, MentionEnrichment.mention_kind,
                           MentionEnrichment.topic_primary)
                  .join(MentionEnrichment, MentionEnrichment.mention_id == Mention.id)
                  .outerjoin(MentionEntity, primary)
                  .filter(*scope, MentionEnrichment.is_interlocution.is_(True),
                          MentionEnrichment.target_entity.isnot(None),
                          or_(MentionEntity.id.is_(None),
                              and_(MentionEntity.classified_at.is_(None), MentionEntity.is_interlocution.is_(None))))
                  .all())
    cand = {(r[0], r[6]): r for r in by_content}
    cand.update({(r[0], r[6]): r for r in by_pair})
    posts = (db.query(Mention.id, Mention.external_id, Mention.parent_external_id, Mention.thread_id, Mention.channel,
                      Mention.published_at, Mention.text, MentionEnrichment.author_entity)
             .join(MentionEnrichment, MentionEnrichment.mention_id == Mention.id)
             .filter(MentionEnrichment.project_id == project_id, MentionEnrichment.author_role == "ente",
                     MentionEnrichment.excluded_reason.is_(None), Mention.spam.isnot(True)).all())
    # id = chiave della coppia (id del post, ente); mention_id = id del post
    ils = [{"id": key, "mention_id": r.id, "external_id": (r.external_id or "").strip() or None,
            "thread_id": (r.thread_id or "").strip() or None, "entity_key": key[1],
            "author": _handle(r.author_handle), "channel": r.channel,
            "published_at": _naive(r.published_at), "topic": r[8], "kind": r[7] or "implicit"}
           for key, r in sorted(cand.items())]
    eps = [{"id": r.id, "entity_key": r.author_entity, "text": r.text,
            "external_id": (r.external_id or "").strip() or None,
            "parent_external_id": (r.parent_external_id or "").strip() or None,
            "thread_id": (r.thread_id or "").strip() or None, "channel": r.channel,
            "published_at": _naive(r.published_at), "mentions": extract_mentions(r.text)} for r in posts]
    responses = match_responses(ils, eps, response_window=response_window)
    reiter = find_reiterations(ils, reiteration_window=reiteration_window)
    reiter_topic = find_reiterations(ils, same_topic=True, reiteration_window=reiteration_window)
    post_at = {p["id"]: p["published_at"] for p in eps}
    # post successivi degli utenti delle interlocuzioni (anche di chi non ha avuto risposta). Lo stesso
    # utente è fonte + account nelle forme normalizzate, che in SQL non si scrivono in modo identico su
    # SQLite e PostgreSQL: si leggono le sole colonne leggere dei post degli utenti, si sceglie in
    # Python per forma normalizzata, poi si caricano i post scelti per id, a blocchi
    users = {_user(il) for il in ils if _user(il)[1]}
    wanted = [r.id for r in (db.query(Mention.id, Mention.author_handle, Mention.channel)
                             .join(MentionEnrichment, MentionEnrichment.mention_id == Mention.id)
                             .filter(MentionEnrichment.project_id == project_id,
                                     MentionEnrichment.author_role == "utente",
                                     MentionEnrichment.excluded_reason.is_(None), Mention.author_handle.isnot(None),
                                     Mention.spam.isnot(True), Mention.is_duplicate.isnot(True)))
              if (_ch(r.channel), _handle(r.author_handle)) in users]
    # enti nominati da ciascun post, con il giudizio della coppia (D9). Una coppia non principale entra
    # solo se è valutata (D5): prima del ricalcolo il post resta collegato come oggi, al solo ente
    # principale
    named: dict[int, dict] = defaultdict(dict)
    for i in range(0, len(wanted), 500):
        for r in (db.query(MentionEntity.mention_id, MentionEntity.entity_key, MentionEntity.sentiment_class)
                  .join(MentionEnrichment, MentionEnrichment.mention_id == MentionEntity.mention_id)
                  .filter(MentionEntity.mention_id.in_(wanted[i:i + 500]),
                          or_(MentionEntity.classified_at.isnot(None),
                              and_(MentionEntity.is_target.is_(True),
                                   MentionEntity.entity_key == MentionEnrichment.target_entity)))):
            named[r.mention_id][r.entity_key] = r.sentiment_class
    ups = []
    for i in range(0, len(wanted), 500):
        for r in (db.query(Mention.id, Mention.external_id, Mention.parent_external_id, Mention.thread_id,
                           Mention.author_handle, Mention.channel, Mention.published_at, Mention.text,
                           MentionEnrichment.target_entity, MentionEnrichment.sentiment_class)
                  .join(MentionEnrichment, MentionEnrichment.mention_id == Mention.id)
                  .filter(Mention.id.in_(wanted[i:i + 500]))):
            entities = dict(named.get(r.id, {}))
            if r.target_entity:
                entities.setdefault(r.target_entity, None)      # ente principale senza coppia: il contenuto
            ups.append({"id": r.id, "external_id": (r.external_id or "").strip() or None,
                        "parent_external_id": (r.parent_external_id or "").strip() or None,
                        "thread_id": (r.thread_id or "").strip() or None, "author": _handle(r.author_handle),
                        "channel": r.channel, "published_at": _naive(r.published_at), "text": r.text,
                        "target_entity": r.target_entity, "sentiment_class": r.sentiment_class,
                        "entities": entities})
    outcomes = detect_outcomes(ils, responses, eps, ups, reiter_topic,   # negativo solo sullo stesso argomento
                               interlocution_topics={il["id"]: il["topic"] for il in ils},   # per coppia
                               resolution_window=resolution_window)

    db.query(Interlocution).filter(Interlocution.project_id == project_id).delete(synchronize_session=False)
    by_pair: dict[tuple, Interlocution] = {}         # una riga per coppia (D3)
    for il in ils:
        resp = responses.get(il["id"])
        resp_at = post_at.get(resp[0]) if resp else None
        row = Interlocution(
            project_id=project_id, mention_id=il["mention_id"], entity_key=il["entity_key"], kind=il["kind"],
            opened_at=il["published_at"], response_mention_id=resp[0] if resp else None, response_at=resp_at,
            response_minutes=round((resp_at - il["published_at"]).total_seconds() / 60, 1)
            if resp and resp_at and il["published_at"] else None,
            match_method=resp[1] if resp else "none")
        row.reiteration_same_topic = il["id"] in reiter_topic
        o = outcomes.get(il["id"])
        if o:
            row.outcome, row.outcome_mention_id, row.outcome_at = o["outcome"], o["mention_id"], o["at"]
            row.private_handoff = o["private_handoff"]
            if resp and o["outcome"] == oc.POSITIVE and o["at"] and il["published_at"]:   # solo con risposta
                row.resolution_minutes = round((o["at"] - il["published_at"]).total_seconds() / 60, 1)
            if resp and il["published_at"]:                                               # solo con risposta
                def minutes(at):
                    return round((at - il["published_at"]).total_seconds() / 60, 1) if at else None
                if o.get("intervention_at"):
                    row.intervention_mention_id, row.intervention_at = o["intervention_id"], o["intervention_at"]
                    row.intervention_minutes = minutes(o["intervention_at"])
                row.entity_resolution_minutes = minutes(o.get("entity_resolution_at"))
                row.user_confirmation_minutes = minutes(o.get("user_confirmation_at"))
        db.add(row)
        by_pair[il["id"]] = row
    db.flush()
    for cur, prev in reiter.items():                  # stessa coppia utente + ente: punta alla riga precedente
        by_pair[cur].reiteration_of = by_pair[prev].id
    rp.mark_applied(db, project_id, par, stage="interlocutions")
    db.commit()
    if job is not None:
        job["done"] = job["total"] = len(ils)
    return len(ils)
