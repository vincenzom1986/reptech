"""Interfaccia `Source` e controlli comuni (URL pubblici, dimensione, XML sicuro)."""
from __future__ import annotations

import ipaddress
import socket
from typing import Protocol
from urllib.parse import urlparse

MAX_BYTES = 5 * 1024 * 1024
TIMEOUT = 20.0
USER_AGENT = "ResearchInsight-RepTech/1.0 (+raccolta da fonti pubbliche)"


class FetchError(RuntimeError):
    """Errore della fonte, con messaggio leggibile dall'utente."""


class ConfigError(ValueError):
    """Configurazione della fonte non valida."""


class Source(Protocol):
    kind: str
    label: str

    def validate(self, config: dict) -> dict:
        """Configurazione normalizzata; `ConfigError` se non valida."""
        ...

    def fetch(self, config: dict, *, http) -> list[dict]:
        """Record canonici (text, title, url, published_at, author_handle, channel, language,
        external_id, source_tool). `http` = client httpx (iniettabile nei test)."""
        ...


def check_public_url(url: str) -> str:
    """Solo http(s) verso host pubblici (niente rete interna: la richiesta parte dal server)."""
    from app.config import settings
    u = urlparse((url or "").strip())
    if u.scheme not in ("http", "https") or not u.hostname:
        raise ConfigError("Serve un indirizzo http:// o https:// valido")
    if settings.sources_allow_private_hosts:
        return u.geturl()
    try:
        infos = socket.getaddrinfo(u.hostname, None)
    except OSError as exc:
        raise ConfigError(f"Host non raggiungibile: {u.hostname}") from exc
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise ConfigError("Indirizzi di rete interna non ammessi")
    return u.geturl()


def get_bytes(http, url: str, params: dict | None = None) -> bytes:
    try:
        r = http.get(url, params=params, timeout=TIMEOUT, follow_redirects=True,
                     headers={"User-Agent": USER_AGENT})
    except Exception as exc:  # noqa: BLE001 — rete/timeout: errore leggibile
        raise FetchError(f"Fonte non raggiungibile: {exc.__class__.__name__}") from exc
    if r.status_code >= 400:
        raise FetchError(f"La fonte ha risposto {r.status_code}")
    if len(r.content) > MAX_BYTES:
        raise FetchError("Risposta troppo grande")
    return r.content


SOURCES: dict[str, Source] = {}


def register(source: Source) -> Source:
    SOURCES[source.kind] = source
    return source


def get_source(kind: str) -> Source:
    from app.ingest.sources import apify, gdelt, rss  # noqa: F401 — registrazione dei connettori
    if kind not in SOURCES:
        raise ConfigError(f"Tipo di fonte sconosciuto: {kind!r}")
    return SOURCES[kind]
