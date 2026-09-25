"""Connettore GDELT DOC 2.0 (api.gdeltproject.org): elenco di articoli di stampa per parole chiave.

Fonte aperta e gratuita, ma restituisce solo METADATI (titolo, link, testata, data, lingua): il
testo integrale resta sul sito dell'editore. Il "testo" della mention è quindi il titolo — lo si
dichiara in `source_tool=gdelt` perché sentiment e topic su un titolo sono meno ricchi.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from app.ingest.sources.base import ConfigError, FetchError, get_bytes, register

API = "https://api.gdeltproject.org/api/v2/doc/doc"
LANGS = {"it": "italian", "en": "english", "fr": "french", "de": "german", "es": "spanish"}


def parse_seendate(s: str | None) -> datetime | None:
    try:
        return datetime.strptime((s or "").strip(), "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


class GdeltSource:
    kind = "gdelt"
    label = "GDELT (articoli per parole chiave)"

    def validate(self, config: dict) -> dict:
        q = " ".join(str((config or {}).get("query") or "").split())
        if len(q) < 3:
            raise ConfigError("Indica le parole chiave della ricerca (almeno 3 caratteri)")
        lang = (config.get("language") or "it").strip().lower()
        if lang not in LANGS:
            raise ConfigError(f"Lingua non supportata: {lang}")
        timespan = (config.get("timespan") or "1d").strip()
        if timespan not in ("1h", "6h", "1d", "3d", "7d"):
            raise ConfigError("Finestra temporale ammessa: 1h, 6h, 1d, 3d, 7d")
        return {"query": q, "language": lang, "timespan": timespan,
                "max_records": max(10, min(250, int(config.get("max_records") or 100)))}

    def fetch(self, config: dict, *, http) -> list[dict]:
        cfg = self.validate(config)
        params = {"query": f"{cfg['query']} sourcelang:{LANGS[cfg['language']]}", "mode": "ArtList",
                  "format": "json", "maxrecords": cfg["max_records"], "timespan": cfg["timespan"],
                  "sort": "DateDesc"}
        raw = get_bytes(http, API, params)
        if not raw.strip():
            return []                               # GDELT risponde vuoto quando non trova nulla
        try:
            data = json.loads(raw)
        except ValueError as exc:
            raise FetchError(f"Risposta GDELT non valida: {raw[:120]!r}") from exc
        out = []
        for a in data.get("articles") or []:
            title = " ".join(str(a.get("title") or "").split())
            if not title or not a.get("url"):
                continue
            out.append({"text": title, "title": title, "url": a["url"], "external_id": a["url"],
                        "published_at": parse_seendate(a.get("seendate")),
                        "author_handle": a.get("domain"), "channel": "News",
                        "language": cfg["language"], "source_tool": "gdelt"})
        return out


register(GdeltSource())
