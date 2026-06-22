from __future__ import annotations

from app.ingest.fingerprint import normalize_header

_CONTENT_SIGNALS = (
    "text", "testo", "message", "messaggio", "post", "content", "contenuto",
    "snippet", "body", "author", "autore", "user", "handle", "url", "link",
    "permalink", "external id", "post id",
)
_DATE_SIGNALS = ("date", "data", "datetime", "timestamp", "day", "giorno", "published")
_METRIC_SIGNALS = (
    "volume", "mentions", "count", "total", "reach", "impression", "impressioni",
    "share of voice", "sov", "sentiment pos", "sentiment neg",
)


def _has(norm_headers: list[str], signals: tuple[str, ...]) -> bool:
    return any(any(sig in h for sig in signals) for h in norm_headers)


def classify(headers: list[str], sample_rows: list[dict]) -> tuple[str, str]:
    norm = [normalize_header(h) for h in headers]
    if _has(norm, _CONTENT_SIGNALS):
        return "mention", "colonne di contenuto/autore/url presenti"
    if _has(norm, _DATE_SIGNALS) and _has(norm, _METRIC_SIGNALS):
        return "aggregate", "solo metriche + data, nessun contenuto per riga"
    return "mention", "default: nessun segnale aggregato chiaro"
