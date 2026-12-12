"""Esito delle interlocuzioni (RF-WEB-DASH-SOC-OBB-009, secondo punto) — regole pure.

Se la risposta dell'ente dichiara la risoluzione (`entity_signal` positivo) l'esito è positivo e lo
dà la risposta stessa, salvo smentita dell'utente nella finestra dell'esito (post collegato negativo o
riapertura sullo stesso argomento: esito negativo). Altrimenti, dopo la risposta dell'ente si
osservano i contenuti successivi dello stesso scambio: il primo segnale decisivo stabilisce l'esito.
- positivo: l'utente dichiara risolto/ringrazia (o scrive un post positivo verso l'ente), oppure
  l'ente conferma la risoluzione;
- negativo: l'utente dichiara che il problema persiste (o scrive un post negativo verso l'ente),
  oppure riapre l'interlocuzione sullo stesso argomento. Un'interlocuzione successiva su altro
  argomento non è un segnale per la precedente, salvo che sia una risposta diretta nello scambio o
  stia nello stesso thread: in quel caso si valuta come ogni altro post dell'utente;
- in privato: la risposta dell'ente sposta la conversazione in un canale privato (DM, messaggio
  privato, e-mail, numero verde) e non segue altro in pubblico → esito non osservabile;
- non determinato: risposta senza seguito pubblico.
Per le interlocuzioni senza risposta dell'ente valgono gli stessi segnali, osservati dopo
l'interlocuzione: l'esito è positivo o negativo, altrimenti resta vuoto (né «in privato» né
«non determinato», che presuppongono una risposta).
Le negazioni ("non è stato risolto", "ancora nulla") hanno la precedenza sulle parole di risoluzione.
"""
from __future__ import annotations

import re

POSITIVE, NEGATIVE, PRIVATE, UNKNOWN = "positivo", "negativo", "in_privato", "non_determinato"
OUTCOMES = (POSITIVE, NEGATIVE, PRIVATE, UNKNOWN)

_UNRESOLVED_RE = re.compile(
    r"\b(?:non\s+(?:[\w']+\s+){0,3}?(?:risolt|sistemat|rimborsat|funzion|ricevut|rispost)"
    r"|ancora\s+(?:nulla|niente|bloccat|in\s+attesa|nessun|non\b|lo\s+stesso)"
    r"|nessuna\s+(?:risposta|soluzione|novit)|sempre\s+lo\s+stesso\s+problema|problema\s+persiste"
    r"|continua(?:no)?\s+a\s+non|vergogna|inutile)", re.IGNORECASE)
_RESOLVED_RE = re.compile(
    r"\b(?:risolt[oaie]|sistemat[oaie]|rimborsat[oaie]|sbloccat[oaie]|tutto\s+ok|tutto\s+a\s+posto"
    r"|ora\s+funziona|adesso\s+funziona|funziona\s+(?:di\s+nuovo|tutto)|grazie(?:\s+mille)?"
    r"|gentilissim[oai]|problema\s+(?:chiuso|superato)|lieti\s+(?:che|di)|felici\s+(?:che|di))", re.IGNORECASE)
_PRIVATE_RE = re.compile(
    r"\b(?:dm|direct|messaggi[oa]?\s+privat[oi]|in\s+privato|chat\s+privata|scriv\w*\s+(?:in|via)\s+(?:dm|privato|direct|e-?mail)"
    r"|inbox|mp\b|e-?mail\s+a|indirizzo\s+e-?mail|numero\s+verde|contatt\w+\s+(?:il|al)\s+servizio\s+clienti)",
    re.IGNORECASE)

_NEG_CLASSES = {"fortemente negativo", "negativo"}
_POS_CLASSES = {"fortemente positivo", "positivo"}


def is_private_handoff(text: str | None) -> bool:
    return bool(_PRIVATE_RE.search(text or ""))


def user_signal(text: str | None, sentiment_class: str | None) -> str | None:
    """Segnale di esito da un contenuto successivo dell'utente (None = non decisivo)."""
    t = text or ""
    if _UNRESOLVED_RE.search(t):
        return NEGATIVE
    if _RESOLVED_RE.search(t):
        return POSITIVE
    if sentiment_class in _NEG_CLASSES:
        return NEGATIVE
    if sentiment_class in _POS_CLASSES:
        return POSITIVE
    return None


def entity_signal(text: str | None) -> str | None:
    """Solo la conferma di risoluzione dell'ente conta (le scuse non sono un esito)."""
    t = text or ""
    if _UNRESOLVED_RE.search(t):
        return None
    m = _RESOLVED_RE.search(t)
    if m and not m.group(0).lower().startswith(("grazie", "gentil")):   # "grazie per la segnalazione"
        return POSITIVE
    return None
