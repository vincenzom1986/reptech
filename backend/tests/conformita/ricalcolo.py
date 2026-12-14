"""Secondo calcolo degli indicatori social, news e della vista annuale, indipendente dal motore (news e vista annuale: sezioni in fondo).

Non importa nulla dal motore (solo `app.models`): legge le righe grezze e conta con cicli semplici.
Le chiavi del risultato sono i nomi delle colonne del file degli indicatori.

Che cosa è RICALCOLATO qui, con codice proprio:
- chi è utente privato e lo stesso utente (fonte + account in forma confrontabile);
- le reiterazioni (tutte e sullo stesso argomento) con la loro catena (`catena_reiterazioni`) e,
  da queste, «esito positivo dopo reiterazione»;
- l'abbinamento delle risposte (`risposte_attese`: risposta, metodo, minuti; la prima risposta è il
  primo candidato valido nel tempo), confrontato riga per riga con la tabella del motore da
  `controlla_risposte`;
- le regole strutturali degli esiti (`controlla_esiti`): niente «in privato» / «non determinato» né
  tempi senza risposta, esito negativo dopo una reiterazione sullo stesso argomento nella finestra.

Che cosa è ancora LETTO dalla tabella `interlocution` del motore: l'esito, il contenuto e il momento
che lo danno, il passaggio in privato e i tempi di risoluzione, intervento, risoluzione dichiarata e
conferma, perché dipendono dai segnali testuali (pattern di `core/outcome.py`) che qui non si
riscrivono; e, negli indicatori di `social`, la risposta abbinata e i suoi minuti (uguali a quelli
ricalcolati: lo garantisce `controlla_risposte` sui dati dimostrativi).
Le finestre di tempo (reiterazione, risposta per vicinanza, esito) e i tipi di account «non privati»
sono quelli con cui i dati sono stati calcolati: i valori APPLICATI (chiave `_applied` della tabella
`reptech_params`), non quelli salvati dopo; i predefiniti sono scritti in questo file.
Chi è «utente privato» si decide qui, senza leggere il campo `is_private_user` scritto dal motore:
si leggono l'elenco degli account non privati del progetto (tabella `non_private_account`), i tipi
di account «non privati» (tabella `reptech_params`, predefiniti scritti in questo file) e il tipo
di account dichiarato dalla fonte sul contenuto.

Definizioni dichiarate (scritte dalla descrizione delle colonne, non copiate dal motore):
- utente privato: autore di un post che non è un ente, che non è nell'elenco degli account non
  privati del progetto (stessa fonte e stesso nome di account, senza maiuscole, spazi ai bordi né
  `@` iniziale) e il cui tipo di account dichiarato dalla fonte, se c'è, non è tra i valori «non
  privati» del progetto (confronto senza maiuscole né spazi ai bordi);
- post dell'ente verso utenti specifici: post dell'ente che è una risposta a un altro post (ha
  `parent_external_id`), oppure cita un utente (`mentions_user`), oppure è la risposta abbinata a
  un'interlocuzione di un utente privato;
- risposte dell'ente a post di utenti privati: post dell'ente che è la risposta abbinata a
  un'interlocuzione di un utente privato, oppure il cui post padre (cercato per `external_id` tra
  tutti i contenuti del progetto) è di un utente privato. Si contano i post dell'ente: un post che
  risponde a più interlocuzioni conta una volta;
- quota e tempo di prima risposta «su tutte le interlocuzioni»: interlocuzioni del mese (esplicite
  e implicite) con una risposta abbinata, sul totale delle interlocuzioni del mese; media dei minuti
  di prima risposta di quelle con risposta. Le colonne «sulle esplicite» restano ristrette alle sole
  interlocuzioni esplicite;
- passate in privato: interlocuzioni con risposta e `private_handoff` vero;
- esito positivo / negativo: interlocuzioni del mese che in tabella hanno quell'esito, con o senza
  risposta dell'ente; «di cui con risposta» le sole che hanno una risposta abbinata. La quota di
  esito positivo e il tempo medio di risoluzione restano sulle sole interlocuzioni con risposta
  (positive con risposta su interlocuzioni con risposta);
- esito positivo dopo reiterazione: interlocuzioni del mese che in tabella hanno esito positivo e che
  hanno almeno una reiterazione ricalcolata qui (un'interlocuzione dello stesso utente verso lo stesso
  ente che le ha come precedente nella catena) pubblicata prima del momento dell'esito scritto in
  tabella, oppure che sono esse stesse una reiterazione sullo stesso argomento ricalcolata qui (una
  precedente dello stesso utente verso lo stesso ente entro la finestra, con l'argomento presente e
  uguale); ciascuna conta una volta;
- tempi medi di intervento, di risoluzione dichiarata dall'ente e di conferma dell'utente: media dei
  minuti scritti in tabella, sulle interlocuzioni del mese con risposta che hanno il valore (i tre
  campi si leggono dalla tabella, come risposte ed esiti);
- repost e like: un valore mancante (la fonte non lo fornisce) non è uno zero. Il totale somma i
  valori presenti; la media è il totale diviso il numero di post del gruppo che hanno il valore
  (due decimali), vuota se nessuno lo ha; lo zero dichiarato è un valore presente. «Post con repost
  / like disponibili»: post degli utenti verso l'ente che hanno il valore.

Contenuti che nominano più enti (I4, I16): l'unità di valutazione è la coppia contenuto + ente
(`valutazioni`), ricostruita qui dalle tabelle `mention_entity` e `mention_enrichment`:
- la coppia dell'ente principale c'è sempre; le altre coppie di un contenuto di un utente solo se
  valutate (D5); un post di un ente è una riga sola sull'ente autore, senza valutazione (D6);
- la valutazione della coppia principale è quella scritta sulla coppia; se la coppia non è valutata
  (dati precedenti alla valutazione per coppia) vale quella del contenuto;
- volumi, popolarità, utenti distinti e post espliciti/impliciti si contano per contenuto, con il
  tipo di menzione dell'ente principale; giudizi, score, argomenti, interlocuzioni, risposte, esiti,
  reiterazioni e tempi per valutazione (D8). Per un ente si contano le sue coppie (D7);
- interlocuzioni, risposte, reiterazioni ed esiti hanno la chiave (id del post, ente) (D3); le
  reiterazioni sono per stesso utente e stesso ente, con l'argomento della coppia (D9).
"""
from __future__ import annotations

import json
import math
import re
import statistics
from collections import defaultdict
from datetime import date, timedelta, timezone
from fractions import Fraction

from app.models import (DictionaryUpload, EntityStats, Interlocution, Mention, MentionEnrichment, MentionEntity,
                        NonPrivateAccount, ReptechParams, SupervisedEntity)

# Finestre predefinite, scritte qui a mano (non importate dal motore): giorni
FINESTRE_PREDEFINITE = {"response_window_days": 7, "reiteration_window_days": 7, "resolution_window_days": 14}
# Tipi di account che significano «non privato», scritti qui a mano (non importati dal motore)
TIPI_NON_PRIVATI_PREDEFINITI = ["business", "company", "organization", "brand", "media", "government", "azienda",
                                "organizzazione", "istituzione", "testata"]
CLASSI = ["fortemente negativo", "negativo", "neutro", "positivo", "fortemente positivo"]


def _utc(dt):
    if dt is None:
        return None
    return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt


def _nome(h):
    return (h or "").strip().lstrip("@").lower()


def _media(valori):
    v = [x for x in valori if x is not None]
    return round(sum(v) / len(v), 2) if v else None


def _quota(a, b):
    return round(100.0 * a / b, 1) if b else None


def _repost(coppie):
    return sum(m.shares or 0 for m, _ in coppie)


def _like(coppie):
    return sum(m.likes or 0 for m, _ in coppie)


def _repost_noti(coppie):
    return [m.shares for m, _ in coppie if m.shares is not None]


def _like_noti(coppie):
    return [m.likes for m, _ in coppie if m.likes is not None]


def _media_noti(noti):
    return round(sum(noti) / len(noti), 2) if noti else None


def _testo(x):
    return (x or "").strip()


def contenuti(db, pid):
    """Contenuti del dataset di interesse: (mention, arricchimento)."""
    out = []
    q = (db.query(Mention, MentionEnrichment)
         .join(MentionEnrichment, MentionEnrichment.mention_id == Mention.id)
         .filter(Mention.project_id == pid))
    for m, e in q:
        if m.spam is True or e.excluded_reason is not None or e.target_entity is None:
            continue
        if e.author_role != "ente" and m.is_duplicate is True:
            continue
        out.append((m, e))
    return out


class Valutazione:
    """Valutazione di una coppia contenuto + ente: ente, tipo di menzione e valutazione propri
    (`target_entity`, `mention_kind`, `sentiment_class`, `sentiment_score`, `is_interlocution`,
    `topic_primary`); ogni altro campo (fonte, ruolo dell'autore, ...) è del contenuto."""
    CAMPI = ("sentiment_class", "sentiment_score", "is_interlocution", "topic_primary")

    def __init__(self, contenuto, ente, tipo, fonte, principale):
        self._contenuto = contenuto
        self.target_entity, self.mention_kind, self.principale = ente, tipo, principale
        for c in self.CAMPI:
            setattr(self, c, getattr(fonte, c))

    def __getattr__(self, nome):
        return getattr(self.__dict__["_contenuto"], nome)


def valutazioni(db, pid, tutti=None):
    """Valutazioni del dataset di interesse, una per coppia contenuto + ente: [(mention, Valutazione)].

    - post di un ente: una riga sola, sull'ente autore, senza valutazione per coppia (D6);
    - contenuto di un utente (post o articolo): la coppia dell'ente principale sempre, con la
      valutazione della coppia se è valutata, altrimenti con quella del contenuto (dati di prima);
      ogni altra coppia solo se valutata (`classified_at` non vuoto, D5), in ordine di ente."""
    tutti = contenuti(db, pid) if tutti is None else tutti
    coppie = defaultdict(dict)
    for c in db.query(MentionEntity).filter(MentionEntity.project_id == pid):
        coppie[c.mention_id][c.entity_key] = c
    out = []
    for m, e in tutti:
        if e.author_role != "utente":
            out.append((m, Valutazione(e, e.target_entity, e.mention_kind, e, True)))
            continue
        sue = coppie.get(m.id, {})
        p = sue.get(e.target_entity)
        valutata = p is not None and p.classified_at is not None
        out.append((m, Valutazione(e, e.target_entity, p.kind if p is not None else e.mention_kind,
                                   p if valutata else e, True)))
        for k in sorted(sue):
            if k != e.target_entity and sue[k].classified_at is not None:
                out.append((m, Valutazione(e, k, sue[k].kind, sue[k], False)))
    return out


def per_contenuto(righe):
    """Una riga per contenuto (D8): quella dell'ente principale se c'è, altrimenti la prima; ordine
    della prima comparsa."""
    scelte = {}
    for m, v in righe:
        if m.id not in scelte or (getattr(v, "principale", True) and not getattr(scelte[m.id][1], "principale", True)):
            scelte[m.id] = (m, v)
    return list(scelte.values())


def _chiave(m, v):
    """Chiave di una valutazione e della sua interlocuzione: (id del post, ente) (D3)."""
    return m.id, v.target_entity


def tabella_interlocuzioni(db, pid):
    """Righe della tabella `interlocution` del motore per (id del post, ente)."""
    return {(i.mention_id, i.entity_key): i for i in db.query(Interlocution).filter(Interlocution.project_id == pid)}


def mesi(coppie):
    return sorted({m.published_at.strftime("%Y-%m") for m, _ in coppie if m.published_at})


def _applicati(db, pid):
    """Valori con cui i dati sono stati calcolati l'ultima volta: la chiave `_applied` della riga
    della tabella `reptech_params` (non i valori salvati dopo, che valgono dal ricalcolo successivo)."""
    riga = db.query(ReptechParams).filter(ReptechParams.project_id == pid).first()
    salvati = riga.params if riga is not None and isinstance(riga.params, dict) else {}
    applicati = salvati.get("_applied")
    return applicati if isinstance(applicati, dict) else {}


def finestre(db, pid):
    """Finestre con cui i dati sono stati calcolati, in giorni: i valori APPLICATI (interi tra 1 e
    90), i predefiniti per ciò che manca o non è ammesso."""
    out = dict(FINESTRE_PREDEFINITE)
    salvati = _applicati(db, pid)
    for chiave in out:
        v = salvati.get(chiave)
        if isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= 90:
            out[chiave] = v
    return out


def tipi_non_privati(db, pid):
    """Valori del tipo di account dichiarato dalla fonte che significano «non privato»: la lista
    APPLICATA dall'ultimo ricalcolo (anche vuota), altrimenti i predefiniti."""
    v = _applicati(db, pid).get("non_private_author_types")
    if not isinstance(v, list) or not all(isinstance(x, str) and x.strip() for x in v):
        v = TIPI_NON_PRIVATI_PREDEFINITI
    return {x.strip().lower() for x in v}


def account_non_privati(db, pid):
    """Elenco del progetto: insieme di (fonte, account) nelle forme confrontabili, ricavate dalle
    voci come sono state scritte."""
    return {((a.channel or "").strip().lower(), _nome(a.handle))
            for a in db.query(NonPrivateAccount).filter(NonPrivateAccount.project_id == pid)}


def e_privato(m, e, elenco, tipi):
    """Vero se l'autore del contenuto è un utente privato (vedi le definizioni in testa al file)."""
    if e.source_type != "post" or e.author_role != "utente":
        return False
    if ((m.channel or "").strip().lower(), _nome(m.author_handle)) in elenco:
        return False
    dichiarato = (m.author_type or "").strip().lower()
    return not (dichiarato and dichiarato in tipi)


def _utente(m):
    """Lo stesso utente: fonte senza maiuscole né spazi ai bordi + account in forma confrontabile."""
    return (m.channel or "").strip().lower(), _nome(m.author_handle)


def _interlocuzioni(coppie):
    """(chiave, utente, ente, quando, argomento) delle interlocuzioni: valutazioni di post di utenti
    marcate come tali, con chiave (id del post, ente) e argomento della valutazione (D3, D9). Accetta
    le valutazioni (`valutazioni`) o i contenuti (`contenuti`: una valutazione per contenuto)."""
    return [(_chiave(m, e), _utente(m), e.target_entity, _utc(m.published_at), e.topic_primary)
            for m, e in coppie
            if e.source_type == "post" and e.author_role == "utente" and e.is_interlocution]


def catena_reiterazioni(coppie, giorni=7):
    """(precedente, precedente sullo stesso argomento): {chiave: chiave dell'interlocuzione
    precedente}, con chiave (id del post, ente).
    La precedente è la più recente dello stesso utente verso lo stesso ente, pubblicata prima (non
    nello stesso istante) ed entro `giorni`; sullo stesso argomento, la più recente con l'argomento
    presente e uguale. A parità di istante vale l'id più alto (ultima inserita)."""
    cand = _interlocuzioni(coppie)
    prec, prec_stesso = {}, {}
    for ida, ua, ea, ta, aa in cand:
        if not ua[1] or ta is None:
            continue
        migliore, migliore_stesso = None, None
        for idb, ub, eb, tb, ab in cand:
            if idb == ida or ub != ua or eb != ea or tb is None:
                continue
            if timedelta(0) < ta - tb <= timedelta(days=giorni):
                if migliore is None or (tb, idb) > migliore:
                    migliore = (tb, idb)
                if aa and ab and aa == ab and (migliore_stesso is None or (tb, idb) > migliore_stesso):
                    migliore_stesso = (tb, idb)      # senza argomento non è mai «stesso argomento»
        if migliore:
            prec[ida] = migliore[1]
        if migliore_stesso:
            prec_stesso[ida] = migliore_stesso[1]
    return prec, prec_stesso


def reiterazioni(coppie, giorni=7):
    """(tutte, stesso argomento): chiavi (id del post, ente) delle interlocuzioni che riaprono verso
    lo stesso ente entro `giorni`."""
    prec, prec_stesso = catena_reiterazioni(coppie, giorni)
    return set(prec), set(prec_stesso)


def positivi_dopo_reiterazione(coppie, tab, giorni=7):
    """Chiavi (id del post, ente) delle interlocuzioni, una per coppia contenuto + ente (D3), con
    esito positivo (dalla tabella `tab`, per chiave (id del post, ente)) e che:
    - hanno almeno una reiterazione RICALCOLATA qui (un'interlocuzione che punta a loro come
      precedente) pubblicata prima del momento dell'esito, oppure
    - sono esse stesse una reiterazione sullo stesso argomento RICALCOLATA qui (hanno una precedente
      con l'argomento presente e uguale). Una reiterazione su altro argomento non basta da sola.
    È un insieme: ogni interlocuzione conta una volta anche se soddisfa entrambe le condizioni."""
    prec, prec_stesso = catena_reiterazioni(coppie, giorni)
    quando = {i: t for i, _, _, t, _ in _interlocuzioni(coppie)}

    def positiva(chiave):
        riga = tab.get(chiave)
        return riga is not None and riga.outcome == "positivo" and riga.outcome_at is not None

    out = {figlia for figlia in prec_stesso if positiva(figlia)}
    for figlia, madre in prec.items():
        if positiva(madre) and quando[figlia] < _utc(tab[madre].outcome_at):
            out.add(madre)
    return out


def social(db, pid, mese, ente=None):
    """Indicatori social del mese, per un ente (le sue coppie, D7) o di sistema. Volumi, popolarità e
    utenti per contenuto; giudizi, score, interlocuzioni ed esiti per valutazione (D8)."""
    tutte = valutazioni(db, pid)
    giorni_reiterazione = finestre(db, pid)["reiteration_window_days"]
    reit, reit_arg = reiterazioni(tutte, giorni_reiterazione)
    tab = tabella_interlocuzioni(db, pid)
    elenco, tipi = account_non_privati(db, pid), tipi_non_privati(db, pid)
    nel_mese = [(m, v) for m, v in tutte
                if m.published_at is not None and m.published_at.strftime("%Y-%m") == mese
                and (ente is None or v.target_entity == ente)]
    # valutazioni dei post degli utenti, e gli stessi post contati una volta (D8)
    valutati = [(m, v) for m, v in nel_mese if v.source_type == "post" and v.author_role == "utente"]
    utenti = per_contenuto(valutati)
    privati = [(m, v) for m, v in utenti if e_privato(m, v, elenco, tipi)]
    privati_valutati = [(m, v) for m, v in valutati if e_privato(m, v, elenco, tipi)]
    espl = [(m, v) for m, v in utenti if v.mention_kind == "explicit"]
    impl = [(m, v) for m, v in utenti if v.mention_kind == "implicit"]
    ils = [(m, v) for m, v in valutati if v.is_interlocution]
    ils_espl = [(m, v) for m, v in ils if v.mention_kind == "explicit"]

    def riga(m, v):
        return tab.get(_chiave(m, v))

    con_risp = [riga(m, v) for m, v in ils if riga(m, v) is not None and riga(m, v).response_mention_id]
    espl_risp = [riga(m, v) for m, v in ils_espl if riga(m, v) is not None and riga(m, v).response_mention_id]
    positivi = [i for i in con_risp if i.outcome == "positivo"]
    in_tabella = [riga(m, v) for m, v in ils if riga(m, v) is not None]
    dopo_reit = positivi_dopo_reiterazione(tutte, tab, giorni_reiterazione)
    dell_ente = [(m, v) for m, v in nel_mese if v.source_type == "post" and v.author_role == "ente"]
    espl_priv = [(m, v) for m, v in espl if e_privato(m, v, elenco, tipi)]
    impl_priv = [(m, v) for m, v in impl if e_privato(m, v, elenco, tipi)]
    ils_contenuti = per_contenuto(ils)

    # post dell'ente: a chi sono rivolti. Si guarda tutto il progetto, non solo il mese né solo il
    # dataset di interesse: la domanda può essere del mese prima.
    progetto = list(db.query(Mention, MentionEnrichment)
                    .join(MentionEnrichment, MentionEnrichment.mention_id == Mention.id)
                    .filter(Mention.project_id == pid))
    privato_per_id, privato_per_esterno = {}, {}
    for m, e in progetto:
        privato_per_id[m.id] = e_privato(m, e, elenco, tipi)
        if _testo(m.external_id):
            privato_per_esterno[_testo(m.external_id)] = e_privato(m, e, elenco, tipi)
    risposte_a_privati = set()
    for i in tab.values():
        if i.response_mention_id and privato_per_id.get(i.mention_id):
            risposte_a_privati.add(i.response_mention_id)
    verso_utenti, a_privati = 0, 0
    for m, v in dell_ente:
        padre = _testo(m.parent_external_id)
        if padre or v.mentions_user or m.id in risposte_a_privati:
            verso_utenti += 1
        if m.id in risposte_a_privati or (padre and privato_per_esterno.get(padre)):
            a_privati += 1

    # utenti: quanti post ciascuno (contenuti), verso quanti enti (tutte le valutazioni: basta un post
    # che nomina due enti, D12). Lo stesso utente è lo stesso nome di account sulla stessa fonte
    # (piattaforma), nelle forme confrontabili (`_nome`: senza `@` iniziale, maiuscole e spazi ai bordi):
    # lo stesso nome su due fonti sono due utenti; un nome vuoto non conta.
    post_per_utente, enti_per_utente = {}, {}
    for m, _ in utenti:
        if _nome(m.author_handle):
            u = _utente(m)
            post_per_utente[u] = post_per_utente.get(u, 0) + 1
    for m, v in valutati:
        if _nome(m.author_handle):
            enti_per_utente.setdefault(_utente(m), set()).add(v.target_entity)
    return {
        **{"n_" + c.replace(" ", "_"): sum(1 for _, v in valutati if v.sentiment_class == c) for c in CLASSI},
        "esito_negativo": sum(1 for i in in_tabella if i.outcome == "negativo"),
        "esito_negativo_con_risposta": sum(1 for i in con_risp if i.outcome == "negativo"),
        "passate_in_privato": sum(1 for i in con_risp if i.private_handoff),
        "repost_espliciti": _repost(espl), "like_espliciti": _like(espl),
        "repost_impliciti": _repost(impl), "like_impliciti": _like(impl),
        "repost_espliciti_privati": _repost(espl_priv), "like_espliciti_privati": _like(espl_priv),
        "repost_impliciti_privati": _repost(impl_priv), "like_impliciti_privati": _like(impl_priv),
        "repost_medi_privati": _media_noti(_repost_noti(privati)),
        "like_medi_privati": _media_noti(_like_noti(privati)),
        "post_ente_verso_utenti": verso_utenti,
        "post_ente_verso_utenti_pct": _quota(verso_utenti, len(dell_ente)),
        "post_ente_risposte_privati": a_privati,
        "utenti_con_piu_post": sum(1 for n in post_per_utente.values() if n > 1),
        "post_medi_per_utente": round(len(utenti) / len(post_per_utente), 2) if post_per_utente else None,
        "utenti_verso_piu_enti": (sum(1 for s in enti_per_utente.values() if len(s) > 1)
                                  if ente is None else None),
        "post_utenti": len(utenti), "post_utenti_privati": len(privati),
        "post_espliciti": len(espl), "post_impliciti": len(impl),
        "post_espliciti_privati": len(espl_priv),
        "post_impliciti_privati": len(impl_priv),
        "quota_impliciti_pct": _quota(len(impl), len(utenti)),
        "score_medio_post": _media(v.sentiment_score for _, v in valutati),
        "score_medio_privati": _media(v.sentiment_score for _, v in privati_valutati),
        "interlocuzioni": len(ils), "interlocuzioni_esplicite": len(ils_espl),
        "interlocuzioni_implicite": len(ils) - len(ils_espl),
        "reiterazioni": sum(1 for m, v in ils if _chiave(m, v) in reit),
        "reiterazioni_stesso_argomento": sum(1 for m, v in ils if _chiave(m, v) in reit_arg),
        "reiterazioni_pct": _quota(sum(1 for m, v in ils if _chiave(m, v) in reit), len(ils)),
        "esplicite_con_risposta": len(espl_risp),
        "esplicite_con_risposta_pct": _quota(len(espl_risp), len(ils_espl)),
        "interlocuzioni_con_risposta_pct": _quota(len(con_risp), len(ils)),
        "tempo_medio_prima_risposta_min": _media(i.response_minutes for i in espl_risp),
        "tempo_medio_prima_risposta_tutte_min": _media(i.response_minutes for i in con_risp),
        "interlocuzioni_con_risposta": len(con_risp),
        "esito_positivo": sum(1 for i in in_tabella if i.outcome == "positivo"),
        "esito_positivo_con_risposta": len(positivi),
        "esito_positivo_dopo_reiterazione": sum(1 for m, v in ils if _chiave(m, v) in dopo_reit),
        "esito_positivo_pct": _quota(len(positivi), len(con_risp)),
        "tempo_medio_risoluzione_min": _media(i.resolution_minutes for i in positivi),
        "tempo_medio_intervento_min": _media(i.intervention_minutes for i in con_risp),
        "tempo_medio_risoluzione_ente_min": _media(i.entity_resolution_minutes for i in con_risp),
        "tempo_medio_conferma_utente_min": _media(i.user_confirmation_minutes for i in con_risp),
        "score_medio_interlocuzioni": _media(v.sentiment_score for _, v in ils),
        "repost_totali": sum(m.shares or 0 for m, _ in utenti),
        "like_totali": sum(m.likes or 0 for m, _ in utenti),
        "repost_medi": _media_noti(_repost_noti(utenti)),
        "like_medi": _media_noti(_like_noti(utenti)),
        "post_con_repost_disponibili": len(_repost_noti(utenti)),
        "post_con_like_disponibili": len(_like_noti(utenti)),
        "repost_interlocuzioni": sum(m.shares or 0 for m, _ in ils_contenuti),
        "like_interlocuzioni": sum(m.likes or 0 for m, _ in ils_contenuti),
        "post_ente": len(dell_ente),
        "post_ente_senza_repost": sum(1 for _, v in dell_ente if not v.is_repost),
        "post_ente_citazione_utente": sum(1 for _, v in dell_ente if v.mentions_user),
        "utenti_distinti": len(post_per_utente),
    }


def _cita(testo, nome):
    """Vero se il testo cita l'account come parola intera `@nome` (non `@nomeX`, non `@nome.altro`,
    non `x@nome` di un indirizzo e-mail), senza maiuscole."""
    if not nome:
        return False
    return re.search(r"(?<![\w@.])@" + re.escape(nome) + r"(?!\.?\w)", testo or "", re.IGNORECASE) is not None


def risposte_attese(db, pid):
    """Prima risposta attesa per ogni interlocuzione, ricalcolata da zero con le regole del servizio:
    {(id del post, ente): (id della risposta o None, metodo, minuti o None)}, una per coppia
    contenuto + ente (D3): un post che interpella due enti ha due interlocuzioni, e ciascuna cerca la
    risposta tra i post del proprio ente.

    Candidati: post dell'account dell'ente interpellato (fuori spam e contenuti esclusi), pubblicati
    dopo l'interlocuzione. «metadata»: risposta diretta dichiarata dalla fonte (padre = id esterno
    dell'interlocuzione) a qualunque distanza, oppure stesso thread con citazione `@nome` dell'autore
    sulla stessa fonte. «heuristic»: stessa fonte, citazione `@nome`, entro la finestra di risposta
    APPLICATA. Vale il candidato pubblicato per primo, qualunque sia il metodo; a parità di istante
    «metadata» prima di «heuristic», poi l'id più basso; lo stesso post dell'ente può rispondere a più
    interlocuzioni."""
    finestra = timedelta(days=finestre(db, pid)["response_window_days"])
    domande = [(m, v) for m, v in valutazioni(db, pid)
               if v.source_type == "post" and v.author_role == "utente" and v.is_interlocution]
    dell_ente = [(m, e) for m, e in db.query(Mention, MentionEnrichment)
                 .join(MentionEnrichment, MentionEnrichment.mention_id == Mention.id)
                 .filter(Mention.project_id == pid)
                 if e.author_role == "ente" and m.spam is not True and e.excluded_reason is None]
    out = {}
    for d, de in domande:
        t0, fonte, nome = _utc(d.published_at), *_utente(d)
        ext, thread = _testo(d.external_id), _testo(d.thread_id)
        migliore = None
        for r, re_ in dell_ente:
            tr = _utc(r.published_at)
            if re_.author_entity != de.target_entity or t0 is None or tr is None or tr <= t0:
                continue
            citato = (r.channel or "").strip().lower() == fonte and _cita(r.text, nome)
            diretta = bool(ext) and _testo(r.parent_external_id) == ext
            if diretta or (bool(thread) and _testo(r.thread_id) == thread and citato):
                metodo = "metadata"
            elif citato and tr - t0 <= finestra:
                metodo = "heuristic"
            else:
                continue
            # prima nel tempo; a parità di istante il legame dichiarato, poi l'id più basso
            chiave = (tr, 0 if metodo == "metadata" else 1, r.id)
            if migliore is None or chiave < migliore[0]:
                migliore = (chiave, metodo, tr - t0)
        out[_chiave(d, de)] = ((migliore[0][2], migliore[1], round(migliore[2].total_seconds() / 60, 1))
                     if migliore else (None, "none", None))
    return out


def controlla_risposte(db, pid):
    """Differenze tra l'abbinamento ricalcolato (`risposte_attese`) e la tabella del motore:
    [((id del post, ente), descrizione)], vuota se coincidono."""
    attese = risposte_attese(db, pid)
    tab = {k: (i.response_mention_id, i.match_method, i.response_minutes)
           for k, i in tabella_interlocuzioni(db, pid).items()}
    problemi = []
    for mid in sorted(set(attese) | set(tab), key=lambda k: (k[0], k[1] or "")):
        if mid not in tab:
            problemi.append((mid, "interlocuzione mancante nella tabella del motore"))
        elif mid not in attese:
            problemi.append((mid, "interlocuzione in tabella che il ricalcolo non riconosce"))
        elif tab[mid] != attese[mid]:
            problemi.append((mid, f"motore {tab[mid]} ricalcolo {attese[mid]}"))
    return problemi


def controlla_esiti(db, pid):
    """Regole strutturali degli esiti, verificate con risposte e reiterazioni ricalcolate qui, per
    interlocuzione (id del post, ente) (D3); le reiterazioni sono dello stesso utente verso lo stesso
    ente, con l'argomento della coppia (D9):
    - senza risposta: né «in privato» né «non determinato», nessun passaggio in privato, nessun tempo
      di risoluzione, intervento, risoluzione dichiarata o conferma dell'utente;
    - una reiterazione sullo stesso argomento (ricalcolata) che punta all'interlocuzione e cade dopo
      la risposta (o, senza risposta, dopo l'interlocuzione) entro la finestra dell'esito APPLICATA
      rende l'esito negativo, salvo un segnale precedente: esito dato da un contenuto pubblicato prima
      della reiterazione che non sia la risposta stessa (la risposta che dichiara la risoluzione cede
      alla smentita)."""
    fin = finestre(db, pid)
    giorni_esito = timedelta(days=fin["resolution_window_days"])
    tutti = valutazioni(db, pid)
    _, prec_stesso = catena_reiterazioni(tutti, fin["reiteration_window_days"])
    quando = {i: t for i, _, _, t, _ in _interlocuzioni(tutti)}
    attese = risposte_attese(db, pid)
    per_id = {m.id: m for m, _ in db.query(Mention, MentionEnrichment)
              .join(MentionEnrichment, MentionEnrichment.mention_id == Mention.id).filter(Mention.project_id == pid)}
    tab = tabella_interlocuzioni(db, pid)
    problemi = []
    for mid, i in tab.items():
        risposta = attese.get(mid, (None,))[0]
        if risposta is None:
            if i.outcome not in (None, "positivo", "negativo"):
                problemi.append((mid, f"esito «{i.outcome}» senza risposta"))
            if i.private_handoff:
                problemi.append((mid, "passaggio in privato senza risposta"))
            for campo in ("resolution_minutes", "intervention_minutes", "entity_resolution_minutes",
                          "user_confirmation_minutes"):
                if getattr(i, campo) is not None:
                    problemi.append((mid, f"{campo} senza risposta"))
    for figlia, madre in prec_stesso.items():
        i = tab.get(madre)
        if i is None:
            continue
        risposta = attese.get(madre, (None,))[0]
        inizio = _utc(per_id[risposta].published_at) if risposta else quando[madre]
        tr = quando[figlia]
        if not (inizio < tr <= inizio + giorni_esito) or i.outcome == "negativo":
            continue
        prima = (i.outcome_at is not None and _utc(i.outcome_at) < tr and i.outcome_mention_id != risposta)
        if not prima:
            problemi.append((madre, f"esito «{i.outcome}» nonostante la reiterazione sullo stesso argomento {figlia}"))
    return problemi


# ====================================================================================================
# News (RF-NEWS-OBB-002…006)
#
# Che cosa è RICALCOLATO qui, con codice proprio:
# - quale contenuto è un articolo (canale tra quelli delle news, elenco scritto qui);
# - il motivo di esclusione di ogni articolo (`motivo_esclusione`, `motivi_attesi`): corpo assente o
#   corto, titolo assente o corto, corpo che ripete il titolo, rubriche di mercato e rassegne, più di
#   4 enti senza un ambito del Dizionario Tematico (parole chiave lette dal file del dizionario
#   caricato, abbinamento scritto qui), duplicati;
# - gli indicatori del mese per ente e di sistema (`news`). Un articolo che nomina più enti ha una
#   valutazione per ente (I16, `valutazioni`): articoli e articoli di tutela si contano per articolo,
#   una volta sola; giudizi, score e ambiti per valutazione, con le quote degli ambiti sul numero di
#   valutazioni (D8). Per un ente si contano le sue valutazioni (D7).
# Che cosa è LETTO dal motore: gli enti trovati in ogni articolo (tabella `mention_entity`, servono
# per la soglia dei 4 enti), l'ente di riferimento, giudizio, score e ambito principale di ogni
# articolo e di ogni coppia articolo + ente (scritti dall'arricchimento e dalla classificazione).
# ====================================================================================================

CANALI_NEWS = {"news", "online news", "notizie", "stampa", "press", "print", "editorial"}
MIN_CARATTERI = 3
TESTA_RASSEGNA = 300            # caratteri iniziali del corpo in cui si cerca il segno di rassegna
MAX_ENTI = 4
# Espressioni di mercato: solo nel titolo. «borsa:» solo all'inizio del titolo.
MERCATO = ["ftse mib", "piazza affari", "quotazioni", "chiusura dei mercati"]
# Segni di rassegna: nel titolo o all'inizio del corpo
RASSEGNA = ["rassegna stampa", "le notizie del giorno"]
# Intervalli di score per giudizio, scritti qui: (minimo, massimo, minimo incluso, massimo incluso)
INTERVALLI = [("fortemente negativo", -1.0, -0.6, True, True), ("negativo", -0.6, -0.2, False, True),
              ("neutro", -0.2, 0.2, False, False), ("positivo", 0.2, 0.6, True, False),
              ("fortemente positivo", 0.6, 1.0, True, True)]


def e_articolo(m):
    return (m.channel or "").strip().lower() in CANALI_NEWS


def normalizza(t):
    """Minuscole, link tolti, solo le parole separate da uno spazio."""
    t = re.sub(r"https?://\S+", " ", (t or "").lower())
    return " ".join(re.findall(r"\w+", t))


def _senza_spazi_ripetuti(t):
    return " ".join((t or "").split())


def _rubrica_di_mercato(titolo):
    t = titolo.lower()
    if re.match(r"\s*borsa\s*:", t) or re.search(r"ftse\s*mib", t):
        return True
    return any(x in t for x in MERCATO)


def _rassegna(testo):
    t = (testo or "").lower()
    return re.search(r"rassegna\s*:", t) is not None or any(x in t for x in RASSEGNA)


def motivo_esclusione(titolo, corpo, n_enti, ha_ambito):
    """Motivo di esclusione di un articolo, o None; i duplicati si decidono a parte (`motivi_attesi`)."""
    corpo = (corpo or "").strip()
    titolo = (titolo or "").strip()
    if len(corpo) < MIN_CARATTERI:
        return "empty_body"
    if titolo == "":
        return "no_title"
    if len(titolo) < MIN_CARATTERI:
        return "short_title"
    if normalizza(corpo) == normalizza(titolo):
        return "title_only"
    if _rubrica_di_mercato(titolo) or _rassegna(titolo) or _rassegna(corpo[:TESTA_RASSEGNA]):
        return "roundup"
    if n_enti > MAX_ENTI and not ha_ambito:
        return "multi_entity"
    return None


def _parole(voce, *chiavi):
    for k in chiavi:
        v = voce.get(k)
        if v is not None:
            v = [v] if isinstance(v, str) else v
            return [x for x in (_senza_spazi_ripetuti(str(s)).lower() for s in v) if x]
    return []


def dizionari_tematici(db, pid):
    """Versioni valide del Dizionario Tematico: [(valido dal, id, [(ambito, nome, parole, escluse)])],
    in ordine di validità e poi di caricamento, lette dal file JSON conservato."""
    out = []
    righe = (db.query(DictionaryUpload)
             .filter(DictionaryUpload.project_id == pid, DictionaryUpload.kind == "tematico",
                     DictionaryUpload.status == "valid", DictionaryUpload.deleted_at.is_(None)))
    for u in righe:
        dati = json.loads(u.content)
        voci = dati if isinstance(dati, list) else (dati.get("topics") or dati.get("temi") or [])
        ambiti = []
        for v in voci:
            nome = v.get("name") if v.get("name") is not None else v.get("nome")
            ambiti.append((str(v["id"]).strip(), str(nome if nome is not None else v["id"]).strip(),
                           _parole(v, "keywords", "parole_chiave", "keyword"),
                           _parole(v, "exclude", "esclusioni")))
        out.append((u.effective_from, u.id, ambiti))
    return sorted(out, key=lambda x: (x[0], x[1]))


def dizionario_alla_data(versioni, giorno):
    """La versione in vigore al giorno (l'ultima con validità non successiva); prima di tutte, la
    prima. Senza giorno, la più recente."""
    if not versioni:
        return None
    scelta = versioni[0]
    for v in versioni:
        if giorno is None or v[0] <= giorno:
            scelta = v
    return scelta


def _trova(parola, testo):
    """La parola (o espressione) compare intera nel testo, senza maiuscole, con spazi qualsiasi tra
    le parole."""
    schema = r"\s+".join(re.escape(p) for p in parola.split())
    return re.search(r"(?<!\w)" + schema + r"(?!\w)", testo, re.IGNORECASE) is not None


def _togli(parola, testo):
    schema = r"\s+".join(re.escape(p) for p in parola.split())
    return re.sub(r"(?<!\w)" + schema + r"(?!\w)", " ", testo, flags=re.IGNORECASE)


def ha_ambito(versione, titolo, corpo):
    """Almeno un ambito della versione del dizionario ha una parola chiave nel titolo o nel corpo
    (le espressioni escluse dell'ambito si tolgono prima di cercare)."""
    if versione is None:
        return False
    testo = _senza_spazi_ripetuti(titolo) + ". " + (corpo or "")
    for _, _, parole, escluse in versione[2]:
        t = testo
        for x in sorted(escluse, key=len, reverse=True):
            t = _togli(x, t)
        for p in parole:
            if _trova(p, t):
                return True
    return False


def motivi_attesi(db, pid):
    """{id dell'articolo: motivo atteso o None} per tutti gli articoli del progetto. Tra gli articoli
    non esclusi per altri motivi, quelli con lo stesso titolo e lo stesso corpo normalizzati sono
    duplicati: resta il più vecchio (senza data per ultimo), a parità l'id più basso."""
    versioni = dizionari_tematici(db, pid)
    enti = {}
    for me in db.query(MentionEntity).filter(MentionEntity.project_id == pid):
        enti[me.mention_id] = enti.get(me.mention_id, 0) + 1
    out, gruppi = {}, {}
    for m, _ in (db.query(Mention, MentionEnrichment)
                 .join(MentionEnrichment, MentionEnrichment.mention_id == Mention.id)
                 .filter(Mention.project_id == pid)):
        if not e_articolo(m):
            continue
        n = enti.get(m.id, 0)
        ambito = False
        if n > MAX_ENTI:
            giorno = m.published_at.date() if m.published_at else None
            ambito = ha_ambito(dizionario_alla_data(versioni, giorno), m.title, m.text)
        out[m.id] = motivo_esclusione(m.title, m.text, n, ambito)
        if out[m.id] is None:
            chiave = (normalizza(m.title), normalizza(m.text))
            gruppi.setdefault(chiave, []).append(m)
    for articoli in gruppi.values():
        ordinati = sorted(articoli, key=lambda m: (m.published_at is None, _utc(m.published_at) or 0, m.id))
        for m in ordinati[1:]:
            out[m.id] = "duplicate"
    return out


def controlla_esclusioni(db, pid):
    """Differenze tra i motivi ricalcolati e `excluded_reason` del motore, articolo per articolo:
    [(id, motore, ricalcolo)], vuota se coincidono."""
    attesi = motivi_attesi(db, pid)
    problemi = []
    for m, e in (db.query(Mention, MentionEnrichment)
                 .join(MentionEnrichment, MentionEnrichment.mention_id == Mention.id)
                 .filter(Mention.project_id == pid)):
        if m.id in attesi and attesi[m.id] != e.excluded_reason:
            problemi.append((m.id, e.excluded_reason, attesi[m.id]))
        elif m.id not in attesi and e.source_type == "news":
            problemi.append((m.id, "articolo per il motore", "non è un articolo per il ricalcolo"))
    return sorted(problemi)


def giudizio(score):
    """Giudizio corrispondente allo score (limitato a -1…+1), con gli intervalli scritti qui."""
    if score is None:
        return None
    s = max(-1.0, min(1.0, score))
    for nome, lo, hi, lo_incl, hi_incl in INTERVALLI:
        sopra = s > lo or (lo_incl and s == lo)
        sotto = s < hi or (hi_incl and s == hi)
        if sopra and sotto:
            return nome
    return None


def nomi_ambiti(db, pid):
    """id → nome degli ambiti dalla versione del dizionario valida più recente."""
    versioni = dizionari_tematici(db, pid)
    return {a: nome for a, nome, _, _ in versioni[-1][2]} if versioni else {}


def ambiti_conteggi(articoli):
    """[(ambito o "__none__", valutazioni, quota %)] sulle valutazioni date (una per coppia articolo +
    ente): per numero decrescente, a parità per id dell'ambito; le valutazioni senza ambito in fondo."""
    conta = {}
    for _, e in articoli:
        a = e.topic_primary or "__none__"
        conta[a] = conta.get(a, 0) + 1
    ordine = sorted(conta, key=lambda a: (a == "__none__", -conta[a], a))
    return [(a, conta[a], _quota(conta[a], len(articoli))) for a in ordine]


def articoli_del_mese(db, pid, mese, ente=None):
    """Valutazioni degli articoli del mese (una per coppia articolo + ente), di un ente o di tutti."""
    return [(m, e) for m, e in valutazioni(db, pid)
            if e_articolo(m) and m.published_at is not None and m.published_at.strftime("%Y-%m") == mese
            and (ente is None or e.target_entity == ente)]


def news(db, pid, mese, ente=None, nomi=None):
    """Indicatori news del mese (per un ente o di sistema), con i nomi delle colonne del file.
    Articoli per articolo; giudizi, score e ambiti per valutazione (I16, D8)."""
    arts = articoli_del_mese(db, pid, mese, ente)                  # valutazioni
    tutela = [(m, e) for m, e in arts if e.topic_primary]
    n_articoli, n_tutela = len(per_contenuto(arts)), len(per_contenuto(tutela))
    medio_tutela = _media(e.sentiment_score for _, e in tutela)
    nomi = nomi_ambiti(db, pid) if nomi is None else nomi
    ambiti = ambiti_conteggi(arts)
    primi = [(a, n) for a, n, _ in ambiti if a != "__none__"][:3]
    out = {
        "articoli": n_articoli,
        "articoli_tutela": n_tutela,
        "articoli_tutela_pct": _quota(n_tutela, n_articoli),
        "score_medio": _media(e.sentiment_score for _, e in arts),
        "score_medio_tutela": medio_tutela,
        "giudizio_medio_tutela": giudizio(medio_tutela),
        "topic_principali": "; ".join(f"{nomi.get(a, a)} ({n})" for a, n in primi),
    }
    for c in CLASSI:
        out["n_" + c.replace(" ", "_")] = sum(1 for _, e in arts if e.sentiment_class == c)
    for c in CLASSI:
        out["articoli_tutela_" + c.replace(" ", "_")] = sum(1 for _, e in tutela if e.sentiment_class == c)
    return out


def news_mesi(db, pid):
    return sorted({m.published_at.strftime("%Y-%m") for m, _ in contenuti(db, pid)
                   if e_articolo(m) and m.published_at})


def uguali(a, b):
    """Uguali; i numeri decimali a meno degli arrotondamenti (0,011)."""
    if isinstance(a, float) or isinstance(b, float):
        return a is not None and b is not None and abs(a - b) < 0.011
    return a == b


def news_contro_dashboard(client, db, pid, mesi_da_vedere=None):
    """Confronto con l'API News della dashboard, per ogni mese, per il sistema e per ogni ente con
    articoli o nel Dizionario Enti: [(mese, ente, indicatore, dashboard, ricalcolo)]."""
    differenze = []
    tutti = valutazioni(db, pid)
    enti_con_articoli = {e.target_entity for m, e in tutti if e_articolo(m)}
    for mese in mesi_da_vedere or news_mesi(db, pid):
        for ente in [None] + sorted(enti_con_articoli):
            params = {"period": mese, **({"entities": ente} if ente else {})}
            d = client.get(f"/projects/{pid}/reptech/news", params=params).json()
            arts = articoli_del_mese(db, pid, mese, ente)
            atteso = news(db, pid, mese, ente)
            tutela_per_classe = {c: atteso["articoli_tutela_" + c.replace(" ", "_")] for c in CLASSI}
            coppie = [
                ("articoli", d["totals"]["articles"], atteso["articoli"]),
                ("articoli_tutela", d["totals"]["tutela"], atteso["articoli_tutela"]),
                ("articoli_tutela_pct", d["totals"]["tutela_pct"], atteso["articoli_tutela_pct"]),
                ("score_medio", d["totals"]["avg_score"], atteso["score_medio"]),
                ("score_medio_tutela", d["totals"]["avg_score_tutela"], atteso["score_medio_tutela"]),
                ("articoli_tutela_per_classe", d["totals"]["sentiment_tutela"], tutela_per_classe),
                ("per_classe", {s["class"]: s["count"] for s in d["sentiment"]},
                 {c: atteso["n_" + c.replace(" ", "_")] for c in CLASSI}),
                ("ambiti", [(a["topic"], a["count"], a["pct"]) for a in d["ambiti"]], ambiti_conteggi(arts)),
            ]
            for k, motore, ric in coppie:
                if not uguali(motore, ric):
                    differenze.append((mese, ente or "SISTEMA", k, motore, ric))
    return differenze


# ====================================================================================================
# Vista annuale (RF-WEB-DASH-GEN-OBB-002, RF-WEB-DASH-VIS-OBB-001…004)
#
# Che cosa è RICALCOLATO qui, con codice proprio:
# - il perimetro dell'anno (decisione I22): versione del Dizionario Enti in vigore al 31/12 (la più
#   vecchia se nessuna lo è), con chiavi, nomi e categorie letti dalla tabella degli enti di quella
#   versione; nome e categoria mostrati dall'ultima versione, se l'ente non c'è più da quella dell'anno;
# - post e interlocuzioni per ente e anno (stessa definizione di «post» della vista annuale: contenuto
#   del dataset di interesse, tipo «post», scritto da un utente, dell'anno, verso un ente del perimetro).
#   Per ente contano le sue valutazioni (D7, `valutazioni`); nei totali dell'anno i post si contano per
#   contenuto, una volta sola, e le interlocuzioni per valutazione (D8);
# - valori ogni 100.000 rapporti, mediane (`statistics.median`), ottili a rango centrato (decisione
#   I21, ranghi medi calcolati qui), correlazione di Spearman (Pearson sui ranghi, scritta qui), totali.
# Che cosa è LETTO dal motore: ente di riferimento, tipo di contenuto, ruolo dell'autore e
# interlocuzione di ogni contenuto (scritti dall'arricchimento); i dati della Banca dalla tabella
# `entity_stats` (scritti al caricamento del Dizionario Enti).
# ====================================================================================================

CAMPI_BANCA = ("rapporti", "reclami", "esposti", "ricorsi_abf", "finanziamenti", "raccolta")
SCALATI = ("posts", "interlocutions", "reclami", "esposti", "ricorsi_abf", "finanziamenti", "raccolta")
CAMPI_MEDIANE = ("reclami", "esposti", "ricorsi_abf", "interlocutions", "finanziamenti", "raccolta")
CONFLITTUALITA = ("reclami", "esposti", "ricorsi_abf")


def _versioni_enti(db, pid):
    """Versioni valide e non cancellate del Dizionario Enti: [(valido dal, id)] in ordine crescente."""
    righe = (db.query(DictionaryUpload)
             .filter(DictionaryUpload.project_id == pid, DictionaryUpload.kind == "enti",
                     DictionaryUpload.status == "valid", DictionaryUpload.deleted_at.is_(None)))
    return sorted((u.effective_from, u.id) for u in righe)


def _enti_della_versione(db, upload_id):
    return {r.entity_key: (r.name, r.category)
            for r in db.query(SupervisedEntity).filter(SupervisedEntity.upload_id == upload_id)}


def perimetro(db, pid, anno):
    """(valido dal, {chiave: (nome, categoria)}) della versione del Dizionario Enti in vigore al 31/12
    dell'anno: la più recente con validità non successiva (a parità l'id maggiore); se nessuna è in
    vigore, la più vecchia. (None, {}) senza versioni."""
    versioni = _versioni_enti(db, pid)
    if not versioni:
        return None, {}
    fine = date(anno, 12, 31)
    scelta = versioni[0]                     # ordinate: a parità di data l'ultima è quella con id maggiore
    for v in versioni:
        if v[0] <= fine:
            scelta = v
    return scelta[0], _enti_della_versione(db, scelta[1])


def _ultima_versione(db, pid):
    versioni = _versioni_enti(db, pid)
    return _enti_della_versione(db, versioni[-1][1]) if versioni else {}


def anni_disponibili(db, pid):
    """Anni con dati della Banca o con contenuti attribuiti a un ente (qualunque, anche esclusi)."""
    anni = {s.year for s in db.query(EntityStats).filter(EntityStats.project_id == pid)}
    for m, e in (db.query(Mention, MentionEnrichment)
                 .join(MentionEnrichment, MentionEnrichment.mention_id == Mention.id)
                 .filter(Mention.project_id == pid)):
        if e.target_entity is not None and m.published_at is not None:
            anni.add(_utc(m.published_at).year)
    return sorted(anni)


def _ogni_100k(valore, rapporti):
    if valore is None or not rapporti:
        return None
    return round(valore / rapporti * 100_000, 2)


def _mediana(valori):
    v = [x for x in valori if x is not None]
    return round(statistics.median(v), 2) if v else None


def ranghi(valori):
    """Ranghi (1 = valore più basso) come frazioni; i pari merito prendono la media dei loro ranghi."""
    out = []
    for x in valori:
        sotto = sum(1 for y in valori if y < x)
        pari = sum(1 for y in valori if y == x)
        out.append(Fraction(2 * sotto + pari + 1, 2))      # media di sotto+1 … sotto+pari
    return out


def ottili(valori):
    """{ente: ottile} a rango centrato: max(1, ⌈8·(rango − ½)/n⌉), in frazioni esatte."""
    chiavi = list(valori)
    n = len(chiavi)
    r = ranghi([valori[k] for k in chiavi])
    return {k: max(1, math.ceil(8 * (rk - Fraction(1, 2)) / n)) for k, rk in zip(chiavi, r)}


def spearman(xs, ys):
    """Pearson sui ranghi, 3 decimali; None sotto 3 coppie o con varianza nulla."""
    n = len(xs)
    if n < 3 or n != len(ys):
        return None
    rx, ry = [float(v) for v in ranghi(xs)], [float(v) for v in ranghi(ys)]
    mx, my = sum(rx) / n, sum(ry) / n
    sxy = sum((rx[i] - mx) * (ry[i] - my) for i in range(n))
    sxx = sum((v - mx) ** 2 for v in rx)
    syy = sum((v - my) ** 2 for v in ry)
    if sxx == 0 or syy == 0:
        return None
    return round(sxy / math.sqrt(sxx * syy), 3)


def annuale(db, pid, anno, tutti=None, ultima=None):
    """Blocco di un anno della vista annuale, con le stesse chiavi del motore (senza `not_in_perimeter`,
    che dipende dagli altri anni: vedi `vista_annuale`). Nessun filtro per ente, categoria, fonte o
    lingua."""
    tutti = valutazioni(db, pid) if tutti is None else tutti
    ultima = _ultima_versione(db, pid) if ultima is None else ultima
    valido_dal, enti_anno = perimetro(db, pid, anno)
    banca = {}
    for s in db.query(EntityStats).filter(EntityStats.project_id == pid, EntityStats.year == anno):
        banca[s.entity_key] = {c: getattr(s, c) for c in CAMPI_BANCA}
    post, interlocuzioni, contenuti_anno = {}, {}, set()
    for m, e in tutti:
        if m.published_at is None or _utc(m.published_at).year != anno:
            continue
        if e.target_entity not in enti_anno or e.source_type != "post" or e.author_role != "utente":
            continue
        post[e.target_entity] = post.get(e.target_entity, 0) + 1
        contenuti_anno.add(m.id)
        if e.is_interlocution:
            interlocuzioni[e.target_entity] = interlocuzioni.get(e.target_entity, 0) + 1
    righe = {}
    for k in sorted(enti_anno):
        nome, categoria = ultima[k] if k in ultima else enti_anno[k]
        b = banca.get(k)
        r = {"entity": k, "name": nome, "category": categoria, "posts": post.get(k, 0),
             "interlocutions": interlocuzioni.get(k, 0), "has_stats": b is not None}
        for c in CAMPI_BANCA:
            r[c] = b[c] if b is not None else None
        for c in SCALATI:
            r[c + "_100k"] = _ogni_100k(r[c], r["rapporti"])
        righe[k] = r
    totale_interlocuzioni = sum(interlocuzioni.values())
    con_valore = {k: r["interlocutions_100k"] for k, r in righe.items() if r["interlocutions_100k"] is not None}
    o = ottili(con_valore) if con_valore and totale_interlocuzioni > 0 else {}
    for k, r in righe.items():
        r["octile"] = o.get(k)
    mediane = {}
    for c in CAMPI_MEDIANE:
        grezzi = [r[c] for r in righe.values() if r["has_stats"] or c == "interlocutions"]
        mediane[c] = {"raw": _mediana(grezzi), "per_100k": _mediana(r[c + "_100k"] for r in righe.values())}
    correlazioni = {}
    for c in CONFLITTUALITA:
        xs, ys = [], []
        for r in righe.values():
            if r["interlocutions_100k"] is not None and r[c + "_100k"] is not None:
                xs.append(r["interlocutions_100k"])
                ys.append(r[c + "_100k"])
        correlazioni[c] = {"spearman": spearman(xs, ys), "n": len(xs)}
    return {"entities": righe, "medians": mediane, "correlations": correlazioni,
            "totals": {"posts": len(contenuti_anno), "interlocutions": totale_interlocuzioni,
                       "entities_with_stats": sum(1 for r in righe.values() if r["has_stats"])},
            "perimeter": {"effective_from": valido_dal.isoformat() if valido_dal else None,
                          "entities": len(enti_anno)}}


def vista_annuale(db, pid, anno=None):
    """Anno scelto (predefinito: l'ultimo disponibile) e i due precedenti: {"year", "years",
    "available_years", "by_year": {anno: blocco}}; nel perimetro di ogni anno gli enti presenti negli
    altri due e non in questo (`not_in_perimeter`)."""
    disponibili = anni_disponibili(db, pid)
    if anno is None:
        anno = disponibili[-1] if disponibili else None
    if anno is None:
        return {"year": None, "years": [], "available_years": [], "by_year": {}}
    anni = [anno - 2, anno - 1, anno]
    tutti, ultima = valutazioni(db, pid), _ultima_versione(db, pid)
    blocchi = {a: annuale(db, pid, a, tutti, ultima) for a in anni}
    visti = set()
    for b in blocchi.values():
        visti |= set(b["entities"])
    for b in blocchi.values():
        b["perimeter"]["not_in_perimeter"] = sorted(visti - set(b["entities"]))
    return {"year": anno, "years": anni, "available_years": disponibili,
            "by_year": {str(a): b for a, b in blocchi.items()}}


CAMPI_ENTE = (("name", "category", "posts", "interlocutions", "has_stats", "octile") + CAMPI_BANCA
              + tuple(c + "_100k" for c in SCALATI))


def confronta_annuale(motore, atteso):
    """Differenze tra la vista annuale del motore (`annual.annual` o l'API) e `vista_annuale`:
    [(anno, ente o «-», indicatore, motore, ricalcolo)], vuota se coincidono."""
    out = []

    def cfr(anno, ente, chiave, a, b, tolleranza=None):
        if tolleranza is not None and isinstance(a, float) and isinstance(b, float):
            if abs(a - b) >= tolleranza:
                out.append((anno, ente, chiave, a, b))
        elif not uguali(a, b):
            out.append((anno, ente, chiave, a, b))

    for k in ("year", "years", "available_years"):
        cfr("-", "-", k, motore.get(k), atteso[k])
    cfr("-", "-", "anni dei blocchi", sorted(motore.get("by_year", {})), sorted(atteso["by_year"]))
    for anno, b in atteso["by_year"].items():
        m = motore.get("by_year", {}).get(anno)
        if m is None:
            continue
        enti_m = {e["entity"]: e for e in m["entities"]}
        cfr(anno, "-", "enti", sorted(enti_m), sorted(b["entities"]))
        for k, r in b["entities"].items():
            for c in CAMPI_ENTE:
                if k in enti_m:
                    cfr(anno, k, c, enti_m[k].get(c), r[c])
        for c, v in b["medians"].items():
            for tipo in ("raw", "per_100k"):
                cfr(anno, "-", f"mediana {c} {tipo}", m["medians"][c][tipo], v[tipo])
        for c, v in b["correlations"].items():
            cfr(anno, "-", f"spearman {c}", m["correlations"][c]["spearman"], v["spearman"], 0.0011)
            cfr(anno, "-", f"spearman {c} n", m["correlations"][c]["n"], v["n"])
        for c, v in b["totals"].items():
            cfr(anno, "-", f"totale {c}", m["totals"].get(c), v)
        for c, v in b["perimeter"].items():
            cfr(anno, "-", f"perimetro {c}", m.get("perimeter", {}).get(c), v)
    return out
