"""Tipo di fonte (post social / articolo) e filtri anti-rumore del capitolato — condivisi tra
applicazione e corpus di addestramento (RF-SOCIAL-OBB-002, RF-NEWS-OBB-002)."""
from __future__ import annotations

import re

NEWS_CHANNELS = frozenset({"news", "online news", "notizie", "stampa", "press", "print", "editorial"})

SPONSOR_RE = re.compile(
    r"(?<!\w)(?:#(?:adv|ad|sponsored|sponsorizzato|sponsor|partnership|advertising)(?!\w)"
    r"|in collaborazione con|contenuto sponsorizzato|post sponsorizzato|paid partnership)",
    re.IGNORECASE)
ROUNDUP_RE = re.compile(
    r"^\s*borsa\s*:|ftse\s*mib|piazza affari|rassegna stampa|rassegna\s*:|le notizie del giorno"
    r"|quotazioni|chiusura dei mercati", re.IGNORECASE)
MAX_ENTITIES_NEWS = 4


def source_type_of(channel: str | None) -> str:
    return "news" if (channel or "").strip().lower() in NEWS_CHANNELS else "post"


MIN_CHARS = 3            # corpo e titolo più corti di 3 caratteri → articolo escluso
_ROUNDUP_HEAD = 300      # rubriche/rassegne/quotazioni: si guarda titolo + inizio del corpo

EXCLUSION_LABELS = {
    "sponsor": "post sponsorizzato",
    "empty_body": "corpo assente o più corto di 3 caratteri",
    "short_title": "titolo più corto di 3 caratteri",
    "roundup": "rubrica, rassegna o quotazioni",
    "multi_entity": f"cita più di {MAX_ENTITIES_NEWS} enti (rubrica settoriale)",
    "duplicate": "articolo duplicato",
}


def exclusion_reason(source_type: str, title: str | None, text: str | None, n_entities: int) -> str | None:
    """Motivo di esclusione dal dataset di interesse (RF-SOCIAL-OBB-002, RF-NEWS-OBB-002), o None.

    Il titolo assente (export senza colonna titolo) NON esclude: si esclude solo un titolo presente
    ma più corto di 3 caratteri. I duplicati richiedono il confronto tra righe (vedi `exclusions`)."""
    body = (text or "").strip()
    if source_type != "news":
        return "sponsor" if SPONSOR_RE.search(body) else None
    if len(body) < MIN_CHARS:
        return "empty_body"
    head = (title or "").strip()
    if head and len(head) < MIN_CHARS:
        return "short_title"
    if ROUNDUP_RE.search(head) or ROUNDUP_RE.search(body[:_ROUNDUP_HEAD]):
        return "roundup"
    if n_entities > MAX_ENTITIES_NEWS:
        return "multi_entity"
    return None


def content_of(title: str | None, text: str | None, source_type: str) -> str:
    """Testo da analizzare: per gli articoli titolo + corpo (nel giornalismo il titolo porta spesso
    l'ente e il giudizio: "Clienti truffati, …"), senza ripetere il titolo se il corpo già lo apre.
    Per i post solo il testo."""
    body = text or ""
    t = " ".join((title or "").split())
    if source_type != "news" or not t or body.lstrip().lower().startswith(t.lower()):
        return body
    return f"{t}. {body}" if body.strip() else t
