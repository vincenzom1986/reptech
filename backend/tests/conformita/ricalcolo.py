"""Secondo calcolo degli indicatori social, indipendente dal motore.

Non importa nulla da analytics, indicators, annual, interlocutions: legge le righe grezze e conta
con cicli semplici. Le chiavi del risultato sono i nomi delle colonne del file degli indicatori.
Risposte ed esiti si leggono dalla tabella `interlocution` (la loro validità è verificata a parte
da `controlla_risposte`); le reiterazioni si ricostruiscono dai post.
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
- esito positivo dopo reiterazione: interlocuzioni del mese che in tabella hanno esito positivo e per
  le quali esiste un'altra interlocuzione dello stesso utente (fonte + account) verso lo stesso ente,
  successiva, entro la finestra di reiterazione e pubblicata prima del momento dell'esito scritto in
  tabella. Basta guardare la finestra a partire dall'interlocuzione: se l'utente ha riscritto prima
  dell'esito lungo una catena di reiterazioni, il primo anello della catena cade in quella finestra;
- tempi medi di intervento, di risoluzione dichiarata dall'ente e di conferma dell'utente: media dei
  minuti scritti in tabella, sulle interlocuzioni del mese con risposta che hanno il valore (i tre
  campi si leggono dalla tabella, come risposte ed esiti);
- repost e like: un valore mancante (la fonte non lo fornisce) non è uno zero. Il totale somma i
  valori presenti; la media è il totale diviso il numero di post del gruppo che hanno il valore
  (due decimali), vuota se nessuno lo ha; lo zero dichiarato è un valore presente. «Post con repost
  / like disponibili»: post degli utenti verso l'ente che hanno il valore.
"""
from __future__ import annotations

from datetime import timedelta, timezone

from app.models import Interlocution, Mention, MentionEnrichment, NonPrivateAccount, ReptechParams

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


def reiterazioni(coppie, giorni=7):
    """(tutte, stesso argomento): id dei post che riaprono verso lo stesso ente entro `giorni`;
    stesso argomento solo se l'argomento c'è in entrambi ed è uguale.
    Lo stesso utente è lo stesso nome di account sulla stessa fonte (piattaforma)."""
    cand = [(m.id, ((m.channel or "").strip().lower(), _nome(m.author_handle)), e.target_entity,
             _utc(m.published_at), e.topic_primary)
            for m, e in coppie
            if e.source_type == "post" and e.author_role == "utente" and e.is_interlocution]
    tutte, stesso = set(), set()
    for ida, ua, ea, ta, aa in cand:
        if not ua[1] or ta is None:
            continue
        for idb, ub, eb, tb, ab in cand:
            if idb == ida or ub != ua or eb != ea or tb is None:
                continue
            if timedelta(0) < ta - tb <= timedelta(days=giorni):
                tutte.add(ida)
                if aa and ab and aa == ab:       # senza argomento non è mai «stesso argomento»
                    stesso.add(ida)
    return tutte, stesso


def positivi_dopo_reiterazione(coppie, tab, giorni=7):
    """Id dei post la cui interlocuzione ha esito positivo e che lo stesso utente ha fatto seguire da
    un'altra interlocuzione verso lo stesso ente, entro `giorni` e prima del momento dell'esito."""
    cand = [(m.id, ((m.channel or "").strip().lower(), _nome(m.author_handle)), e.target_entity,
             _utc(m.published_at))
            for m, e in coppie
            if e.source_type == "post" and e.author_role == "utente" and e.is_interlocution]
    out = set()
    for ida, ua, ea, ta in cand:
        riga = tab.get(ida)
        if riga is None or riga.outcome != "positivo" or riga.outcome_at is None or not ua[1] or ta is None:
            continue
        esito_il = _utc(riga.outcome_at)
        for idb, ub, eb, tb in cand:
            if idb == ida or ub != ua or eb != ea or tb is None:
                continue
            if timedelta(0) < tb - ta <= timedelta(days=giorni) and tb < esito_il:
                out.add(ida)
    return out


def social(db, pid, mese, ente=None):
    tutti = contenuti(db, pid)
    giorni_reiterazione = finestre(db, pid)["reiteration_window_days"]
    reit, reit_arg = reiterazioni(tutti, giorni_reiterazione)
    tab = {i.mention_id: i for i in db.query(Interlocution).filter(Interlocution.project_id == pid)}
    elenco, tipi = account_non_privati(db, pid), tipi_non_privati(db, pid)
    nel_mese = [(m, e) for m, e in tutti
                if m.published_at is not None and m.published_at.strftime("%Y-%m") == mese
                and (ente is None or e.target_entity == ente)]
    utenti = [(m, e) for m, e in nel_mese if e.source_type == "post" and e.author_role == "utente"]
    privati = [(m, e) for m, e in utenti if e_privato(m, e, elenco, tipi)]
    espl = [(m, e) for m, e in utenti if e.mention_kind == "explicit"]
    impl = [(m, e) for m, e in utenti if e.mention_kind == "implicit"]
    ils = [(m, e) for m, e in utenti if e.is_interlocution]
    ils_espl = [(m, e) for m, e in ils if e.mention_kind == "explicit"]
    con_risp = [tab[m.id] for m, _ in ils if m.id in tab and tab[m.id].response_mention_id]
    espl_risp = [tab[m.id] for m, _ in ils_espl if m.id in tab and tab[m.id].response_mention_id]
    positivi = [i for i in con_risp if i.outcome == "positivo"]
    in_tabella = [tab[m.id] for m, _ in ils if m.id in tab]
    dopo_reit = positivi_dopo_reiterazione(tutti, tab, giorni_reiterazione)
    dell_ente = [(m, e) for m, e in nel_mese if e.source_type == "post" and e.author_role == "ente"]
    espl_priv = [(m, e) for m, e in espl if e_privato(m, e, elenco, tipi)]
    impl_priv = [(m, e) for m, e in impl if e_privato(m, e, elenco, tipi)]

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
    for m, e in dell_ente:
        padre = _testo(m.parent_external_id)
        if padre or e.mentions_user or m.id in risposte_a_privati:
            verso_utenti += 1
        if m.id in risposte_a_privati or (padre and privato_per_esterno.get(padre)):
            a_privati += 1

    # utenti: quanti post ciascuno, verso quanti enti. Lo stesso utente è lo stesso nome di account
    # sulla stessa fonte (piattaforma), nelle forme confrontabili (`_nome`: senza `@` iniziale,
    # maiuscole e spazi ai bordi): lo stesso nome su due fonti sono due utenti; un nome vuoto non conta.
    post_per_utente, enti_per_utente = {}, {}
    for m, e in utenti:
        if not _nome(m.author_handle):
            continue
        u = ((m.channel or "").strip().lower(), _nome(m.author_handle))
        post_per_utente[u] = post_per_utente.get(u, 0) + 1
        enti_per_utente.setdefault(u, set()).add(e.target_entity)
    return {
        **{"n_" + c.replace(" ", "_"): sum(1 for _, e in utenti if e.sentiment_class == c) for c in CLASSI},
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
        "score_medio_post": _media(e.sentiment_score for _, e in utenti),
        "score_medio_privati": _media(e.sentiment_score for _, e in privati),
        "interlocuzioni": len(ils), "interlocuzioni_esplicite": len(ils_espl),
        "interlocuzioni_implicite": len(ils) - len(ils_espl),
        "reiterazioni": sum(1 for m, _ in ils if m.id in reit),
        "reiterazioni_stesso_argomento": sum(1 for m, _ in ils if m.id in reit_arg),
        "reiterazioni_pct": _quota(sum(1 for m, _ in ils if m.id in reit), len(ils)),
        "esplicite_con_risposta": len(espl_risp),
        "esplicite_con_risposta_pct": _quota(len(espl_risp), len(ils_espl)),
        "interlocuzioni_con_risposta_pct": _quota(len(con_risp), len(ils)),
        "tempo_medio_prima_risposta_min": _media(i.response_minutes for i in espl_risp),
        "tempo_medio_prima_risposta_tutte_min": _media(i.response_minutes for i in con_risp),
        "interlocuzioni_con_risposta": len(con_risp),
        "esito_positivo": sum(1 for i in in_tabella if i.outcome == "positivo"),
        "esito_positivo_con_risposta": len(positivi),
        "esito_positivo_dopo_reiterazione": sum(1 for m, _ in ils if m.id in dopo_reit),
        "esito_positivo_pct": _quota(len(positivi), len(con_risp)),
        "tempo_medio_risoluzione_min": _media(i.resolution_minutes for i in positivi),
        "tempo_medio_intervento_min": _media(i.intervention_minutes for i in con_risp),
        "tempo_medio_risoluzione_ente_min": _media(i.entity_resolution_minutes for i in con_risp),
        "tempo_medio_conferma_utente_min": _media(i.user_confirmation_minutes for i in con_risp),
        "score_medio_interlocuzioni": _media(e.sentiment_score for _, e in ils),
        "repost_totali": sum(m.shares or 0 for m, _ in utenti),
        "like_totali": sum(m.likes or 0 for m, _ in utenti),
        "repost_medi": _media_noti(_repost_noti(utenti)),
        "like_medi": _media_noti(_like_noti(utenti)),
        "post_con_repost_disponibili": len(_repost_noti(utenti)),
        "post_con_like_disponibili": len(_like_noti(utenti)),
        "repost_interlocuzioni": sum(m.shares or 0 for m, _ in ils),
        "like_interlocuzioni": sum(m.likes or 0 for m, _ in ils),
        "post_ente": len(dell_ente),
        "post_ente_senza_repost": sum(1 for _, e in dell_ente if not e.is_repost),
        "post_ente_citazione_utente": sum(1 for _, e in dell_ente if e.mentions_user),
        "utenti_distinti": len(post_per_utente),
    }


def controlla_risposte(db, pid):
    """Elenco di anomalie nell'abbinamento domanda/risposta (vuoto = tutto coerente)."""
    per_id = {m.id: (m, e) for m, e in
              db.query(Mention, MentionEnrichment)
              .join(MentionEnrichment, MentionEnrichment.mention_id == Mention.id)
              .filter(Mention.project_id == pid)}
    righe = db.query(Interlocution).filter(Interlocution.project_id == pid).all()
    giorni_risposta = finestre(db, pid)["response_window_days"]
    problemi = []       # lo stesso post dell'ente può rispondere a più interlocuzioni: non è un'anomalia
    for i in righe:
        if not i.response_mention_id:
            continue
        dom, risp = per_id.get(i.mention_id), per_id.get(i.response_mention_id)
        if dom is None or risp is None:
            problemi.append((i.mention_id, "contenuto mancante"))
            continue
        (dm, _), (rm, re_) = dom, risp
        if re_.author_role != "ente" or re_.author_entity != i.entity_key:
            problemi.append((i.mention_id, "la risposta non è dell'ente interpellato"))
        td, tr = _utc(dm.published_at), _utc(rm.published_at)
        if td is None or tr is None or tr <= td:
            problemi.append((i.mention_id, "la risposta non segue la domanda"))
            continue
        atteso = round((tr - td).total_seconds() / 60, 1)
        if i.response_minutes != atteso:
            problemi.append((i.mention_id, f"minuti {i.response_minutes} invece di {atteso}"))
        if i.match_method == "heuristic":
            if tr - td > timedelta(days=giorni_risposta):
                problemi.append((i.mention_id, f"abbinamento per vicinanza oltre {giorni_risposta} giorni"))
            if (dm.channel or "").strip().lower() != (rm.channel or "").strip().lower():
                problemi.append((i.mention_id, "abbinamento per vicinanza su canali diversi"))
            if _nome(dm.author_handle) not in (rm.text or "").lower():
                problemi.append((i.mention_id, "abbinamento per vicinanza senza citazione dell'utente"))
    return problemi
