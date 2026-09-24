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
