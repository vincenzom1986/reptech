"""Tipo di fonte (post social / articolo) e filtri anti-rumore del capitolato — condivisi tra
applicazione e corpus di addestramento (RF-SOCIAL-OBB-002, RF-NEWS-OBB-002)."""
from __future__ import annotations

import re

NEWS_CHANNELS = frozenset({"news", "online news", "notizie", "stampa", "press", "print", "editorial"})

SPONSOR_RE = re.compile(
    r"(?<!\w)(?:#(?:adv|ad|sponsored|sponsorizzato|sponsor|partnership|advertising)(?!\w)"
    r"|in collaborazione con|contenuto sponsorizzato|post sponsorizzato|paid partnership)",
    re.IGNORECASE)
# Rubriche di mercato: solo nel TITOLO (nel corpo "quotata a Piazza Affari" è un dato dell'ente, I17)
MARKET_RE = re.compile(
    r"^\s*borsa\s*:|ftse\s*mib|piazza affari|quotazioni|chiusura dei mercati", re.IGNORECASE)
# Rassegne: nel titolo o all'inizio del corpo
ROUNDUP_RE = re.compile(r"rassegna stampa|rassegna\s*:|le notizie del giorno", re.IGNORECASE)
_URL_RE = re.compile(r"https?://\S+")
_WORD_RE = re.compile(r"\w+", re.UNICODE)
MAX_ENTITIES_NEWS = 4


def source_type_of(channel: str | None) -> str:
    return "news" if (channel or "").strip().lower() in NEWS_CHANNELS else "post"


MIN_CHARS = 3            # corpo e titolo più corti di 3 caratteri → articolo escluso
_ROUNDUP_HEAD = 300      # rassegne: si guarda il titolo e l'inizio del corpo

EXCLUSION_LABELS = {
    "sponsor": "post sponsorizzato",
    "empty_body": "corpo assente o più corto di 3 caratteri",
    "no_title": "titolo assente",
    "short_title": "titolo più corto di 3 caratteri",
    "title_only": "corpo assente (solo titolo)",
    "roundup": "rubrica, rassegna o quotazioni",
    "multi_entity": f"cita più di {MAX_ENTITIES_NEWS} enti senza ambiti di tutela (rubrica settoriale)",
    "duplicate": "articolo duplicato",
}


def norm_text(t: str | None) -> str:
    """Testo normalizzato per i confronti: minuscole, senza link né punteggiatura."""
    return " ".join(_WORD_RE.findall(_URL_RE.sub(" ", (t or "").lower())))


def exclusion_reason(source_type: str, title: str | None, text: str | None, n_entities: int,
                     has_topic: bool = False) -> str | None:
    """Motivo di esclusione dal dataset di interesse (RF-SOCIAL-OBB-002, RF-NEWS-OBB-002), o None.

    Articoli, nell'ordine: corpo assente o corto, titolo assente (I18) o corto, corpo che ripete il
    solo titolo (I19), rubriche di mercato (nel titolo) e rassegne (titolo o inizio del corpo), più
    di 4 enti senza alcun ambito del Dizionario Tematico (`has_topic`, I17). I duplicati richiedono
    il confronto tra righe (vedi `exclusions`)."""
    body = (text or "").strip()
    if source_type != "news":
        return "sponsor" if SPONSOR_RE.search(body) else None
    if len(body) < MIN_CHARS:
        return "empty_body"
    head = (title or "").strip()
    if not head:
        return "no_title"
    if len(head) < MIN_CHARS:
        return "short_title"
    if norm_text(body) == norm_text(head):
        return "title_only"
    if MARKET_RE.search(head) or ROUNDUP_RE.search(head) or ROUNDUP_RE.search(body[:_ROUNDUP_HEAD]):
        return "roundup"
    if n_entities > MAX_ENTITIES_NEWS and not has_topic:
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
