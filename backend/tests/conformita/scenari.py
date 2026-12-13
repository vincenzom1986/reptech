"""Costruttori di casi per le prove di conformità.

Tre livelli:
- regole pure di `interlocutions` (dizionari): `il`, `ep`, `up`;
- indicatori di `analytics.social` a valle di etichette date (oggetti semplici): `riga`, `interloc`;
- indicatori di `analytics.news` e del file news a valle di etichette date: `articolo`.
"""
from datetime import datetime, timedelta
from types import SimpleNamespace

T0 = datetime(2026, 5, 4, 9, 0)
G = timedelta(days=1)
MIN = timedelta(minutes=1)


def il(i, autore="anna", ente="xyz", ext=None, thread=None, canale="Twitter", quando=T0, argomento="conti"):
    """Interlocuzione candidata."""
    return {"id": i, "external_id": ext, "thread_id": thread, "entity_key": ente, "author": autore,
            "channel": canale, "published_at": quando, "topic": argomento}


def ep(i, ente="xyz", padre=None, thread=None, canale="Twitter", quando=T0 + timedelta(hours=2),
       cita=("anna",), testo="@anna verifichiamo", ext=None):
    """Post dell'account dell'ente."""
    return {"id": i, "entity_key": ente, "parent_external_id": padre, "thread_id": thread, "channel": canale,
            "published_at": quando, "mentions": set(cita), "text": testo, "external_id": ext}


def up(i, autore="anna", quando=T0 + timedelta(hours=5), testo="grazie, risolto", giudizio=None, padre=None,
       thread=None, ente="xyz", canale="Twitter", ext=None):
    """Contenuto successivo dell'utente."""
    return {"id": i, "author": autore, "published_at": quando, "text": testo, "sentiment_class": giudizio,
            "parent_external_id": padre, "thread_id": thread, "target_entity": ente, "channel": canale,
            "external_id": ext}


def riga(i, ruolo="utente", tipo="post", ente="xyz", menzione="explicit", privato=False, interlocuzione=False,
         giudizio="neutro", score=0.0, argomento=None, like=0, repost=0, quando=T0, autore="anna",
         canale="Twitter", padre=None, e_repost=None, cita_utente=None):
    """Riga come la restituisce `analytics.fetch_rows`."""
    return SimpleNamespace(
        id=i, published_at=quando, channel=canale, language="it", likes=like, shares=repost,
        parent_external_id=padre, author_handle=autore, source_type=tipo, author_role=ruolo,
        author_entity=ente if ruolo == "ente" else None, is_private_user=privato, target_entity=ente,
        mention_kind=menzione if ruolo == "utente" else None, sentiment_class=giudizio, sentiment_score=score,
        is_interlocution=interlocuzione, topic_primary=argomento, topic_evidence=None, topic_general=None,
        tone=None, sentiment_refined_from=None, is_repost=e_repost, mentions_user=cita_utente)


def articolo(i, ente="xyz", testata="Il Sole", giudizio="neutro", score=0.0, ambito=None, parole=None,
             generale=None, quando=T0, canale="News"):
    """Articolo come lo restituisce `analytics.fetch_rows`: ambito del Dizionario Tematico (`ambito`),
    parole chiave che lo hanno fatto scattare (`parole`), cluster non supervisionato (`generale`)."""
    return SimpleNamespace(
        id=i, published_at=quando, channel=canale, language="it", likes=None, shares=None,
        parent_external_id=None, author_handle=testata, source_type="news", author_role="utente",
        author_entity=None, is_private_user=False, target_entity=ente, mention_kind=None,
        sentiment_class=giudizio, sentiment_score=score, is_interlocution=False, topic_primary=ambito,
        topic_evidence=list(parole) if parole else None, topic_general=generale, tone=None,
        sentiment_refined_from=None, is_repost=None, mentions_user=None)


def interloc(mention_id, risposta=None, minuti=None, reiterazione_di=None, stesso_argomento=False, esito=None,
             minuti_risoluzione=None, privato=False, metodo="none", minuti_intervento=None,
             minuti_risoluzione_ente=None, minuti_conferma_utente=None, dopo_reiterazione=False):
    """Riga della tabella `interlocution`."""
    return SimpleNamespace(
        mention_id=mention_id, response_mention_id=risposta, response_minutes=minuti,
        reiteration_of=reiterazione_di, reiteration_same_topic=stesso_argomento, outcome=esito,
        resolution_minutes=minuti_risoluzione, private_handoff=privato,
        intervention_minutes=minuti_intervento, entity_resolution_minutes=minuti_risoluzione_ente,
        user_confirmation_minutes=minuti_conferma_utente, resolved_after_reiteration=dopo_reiterazione,
        match_method=metodo if risposta is None else ("metadata" if metodo == "none" else metodo))
