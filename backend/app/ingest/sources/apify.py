"""Connettore Apify: lancia un attore social, aspetta il run e ne legge il dataset.

Gli elementi passano per lo STESSO percorso dell'import JSON degli export Apify (appiattimento →
mapping euristico → normalizzazione), così un dataset scaricato a mano e uno raccolto da qui
finiscono identici. Ogni preset aggiunge solo ciò che gli alias generici non possono sapere:
l'input dell'attore, poche correzioni di mapping verificate sull'output reale (2026-12-11) e il
canale. Le correzioni restano qui, non negli alias globali, per non cambiare l'import dei file.

Costi: gli attori sono a consumo e il token è condiviso con altri strumenti (piano FREE da 5 $/mese).
Ogni run è limitato in elementi (`maxItems`, al massimo 100) e in spesa (`maxTotalChargeUsd`).
Il token arriva da `APIFY_API_TOKEN`: senza, la fonte non si può nemmeno configurare.
"""
from __future__ import annotations

import json
import re
import time

from app.ingest.sources.base import ConfigError, FetchError, register

API = "https://api.apify.com/v2"
DEFAULT_ITEMS, MAX_ITEMS = 20, 100
MAX_CHARGE_USD = 0.5
DEADLINE_SECONDS = 300           # oltre: il run si interrompe (l'ingress Azure chiude a 240 s, il job no)
POLL_SECONDS = 60
TERMINAL = {"SUCCEEDED", "FAILED", "ABORTED", "TIMED-OUT"}

PRESETS: dict[str, dict] = {
    "tiktok": {"label": "TikTok (ricerca)", "actor": "clockworks~tiktok-scraper", "channel": "TikTok",
               "input": lambda q, n: {"searchQueries": [q], "resultsPerPage": n}, "mapping": {}},
    "instagram": {"label": "Instagram (hashtag o parole chiave)", "actor": "apify~instagram-hashtag-scraper",
                  "channel": "Instagram", "input": lambda q, n: _instagram_input(q, n),
                  "mapping": {"caption": "text", "ownerUsername": "author_handle", "ownerFullName": "author_name",
                              "likesCount": "likes", "videoPlayCount": "views"}},
    "facebook": {"label": "Facebook (post di pagine pubbliche)", "actor": "apify~facebook-posts-scraper",
                 "channel": "Facebook",
                 "input": lambda q, n: {"startUrls": [{"url": u} for u in q.split()], "resultsLimit": n},
                 # `timestamp` è un epoch numerico che la normalizzazione non legge come data: vale `time`.
                 "mapping": {"time": "published_at", "timestamp": None, "viewsCount": "views"}},
    "x": {"label": "X / Twitter (ricerca)", "actor": "apidojo~tweet-scraper", "channel": "Twitter",
          "input": lambda q, n: {"searchTerms": [q], "maxItems": n, "sort": "Latest", "tweetLanguage": "it"},
          # `source` è il client usato per twittare, non la piattaforma.
          "mapping": {"source": None, "author.userName": "author_handle", "likeCount": "likes",
                      "viewCount": "views"}},
    "linkedin": {"label": "LinkedIn (ricerca post)", "actor": "harvestapi~linkedin-post-search", "channel": "LinkedIn",
                 "input": lambda q, n: {"searchQueries": [q], "maxPosts": n}, "mapping": {}},
    "reddit": {"label": "Reddit (ricerca post)", "actor": "trudax~reddit-scraper-lite", "channel": "Reddit",
               "input": lambda q, n: {"searches": [q], "maxItems": n, "skipComments": True, "sort": "new"},
               "mapping": {"upVotes": "likes", "numberOfComments": "comments"}},
}
CUSTOM = "custom"
_ACTOR_RE = re.compile(r"^[\w.-]+[~/][\w.-]+$")


def _instagram_input(q: str, n: int) -> dict:
    if " " in q:                                     # più parole: ricerca per parole chiave
        return {"hashtags": [q], "resultsLimit": n, "keywordSearch": True}
    return {"hashtags": [q.lstrip("#")], "resultsLimit": n}


def _token() -> str:
    from app.config import settings
    if not settings.apify_api_token:
        raise ConfigError("Apify non configurato: manca APIFY_API_TOKEN nell'ambiente del server")
    return settings.apify_api_token


class ApifySource:
    kind = "apify"
    label = "Apify (social: TikTok, Instagram, Facebook, X, LinkedIn, Reddit)"

    def validate(self, config: dict) -> dict:
        _token()
        config = config or {}
        preset = str(config.get("preset") or "").strip().lower()
        try:
            n = int(config.get("max_items") or DEFAULT_ITEMS)
        except (TypeError, ValueError) as exc:
            raise ConfigError("Numero massimo di elementi non valido") from exc
        n = max(1, min(MAX_ITEMS, n))
        if preset == CUSTOM:
            actor = str(config.get("actor") or "").strip()
            if not _ACTOR_RE.match(actor):
                raise ConfigError("Attore non valido: usa la forma utente/attore")
            inp = config.get("input")
            if not isinstance(inp, dict):
                raise ConfigError("L'input dell'attore deve essere un oggetto JSON")
            return {"preset": CUSTOM, "actor": actor.replace("/", "~"), "input": inp, "max_items": n}
        if preset not in PRESETS:
            raise ConfigError(f"Social non supportato: {preset or '(vuoto)'}. Ammessi: {', '.join(PRESETS)}")
        q = " ".join(str(config.get("query") or "").replace(",", " ").split())
        if len(q) < 3:
            raise ConfigError("Indica cosa cercare (almeno 3 caratteri)")
        if preset == "facebook" and not all(re.match(r"^https://(www\.|m\.)?facebook\.com/\S+", u) for u in q.split()):
            raise ConfigError("Per facebook servono gli indirizzi delle pagine, es. https://www.facebook.com/nomepagina/")
        return {"preset": preset, "actor": PRESETS[preset]["actor"], "query": q, "max_items": n}

    def fetch(self, config: dict, *, http) -> list[dict]:
        cfg = self.validate(config)
        preset = PRESETS.get(cfg["preset"])
        actor_input = cfg["input"] if preset is None else preset["input"](cfg["query"], cfg["max_items"])
        items = run_actor(http, cfg["actor"], actor_input, cfg["max_items"])
        return to_records(items, preset)


def _call(http, method: str, path: str, **kw):
    headers = {"Authorization": f"Bearer {_token()}"}
    try:
        r = http.request(method, API + path, headers=headers, timeout=POLL_SECONDS + 30, **kw)
    except Exception as exc:  # noqa: BLE001 — rete/timeout: errore leggibile
        raise FetchError(f"Apify non raggiungibile: {exc.__class__.__name__}") from exc
    if r.status_code >= 400:
        try:
            msg = r.json().get("error", {}).get("message") or r.text[:200]
        except ValueError:
            msg = r.text[:200]
        raise FetchError(f"Apify ha risposto {r.status_code}: {msg}")
    return r.json()


def run_actor(http, actor: str, actor_input: dict, max_items: int) -> list[dict]:
    """Avvia il run, lo segue fino alla fine e ritorna gli elementi del dataset."""
    started = time.monotonic()
    run = _call(http, "POST", f"/acts/{actor}/runs", json=actor_input,
                params={"waitForFinish": POLL_SECONDS, "maxItems": max_items,
                        "maxTotalChargeUsd": MAX_CHARGE_USD})["data"]
    while run.get("status") not in TERMINAL:
        if time.monotonic() - started > DEADLINE_SECONDS:
            try:
                _call(http, "POST", f"/actor-runs/{run['id']}/abort")
            except FetchError:
                pass                                  # l'interruzione è un di più: l'errore utile è il timeout
            raise FetchError(f"L'attore {actor} non ha finito entro {DEADLINE_SECONDS} s: run interrotto")
        run = _call(http, "GET", f"/actor-runs/{run['id']}", params={"waitForFinish": POLL_SECONDS})["data"]
    if run["status"] != "SUCCEEDED":
        raise FetchError(f"Il run dell'attore {actor} è terminato con stato {run['status']}")
    items = _call(http, "GET", f"/datasets/{run['defaultDatasetId']}/items",
                  params={"clean": "true", "format": "json", "limit": max_items})
    if not isinstance(items, list):
        raise FetchError("Dataset Apify non valido")
    return [i for i in items if isinstance(i, dict)]


def to_records(items: list[dict], preset: dict | None) -> list[dict]:
    """Elementi dell'attore → record canonici, come l'import JSON (+ correzioni del preset)."""
    if not items:
        return []
    from app.ingest.jsonsrc import flatten_json_records
    from app.ingest.mapping import propose_mapping
    from app.ingest.normalize import normalize_dataframe

    df = flatten_json_records(items)
    columns = list(df.columns)
    proposals = propose_mapping(columns, df.head(5).to_dicts())
    mapping = {p.column: p.canonical_field for p in proposals if p.canonical_field}
    for column, field in (preset or {}).get("mapping", {}).items():
        if field is None:
            mapping.pop(column, None)
        elif column in columns:
            mapping = {c: f for c, f in mapping.items() if f != field}     # una sola colonna per campo
            mapping[column] = field
    records = []
    for r in normalize_dataframe(df, mapping):
        if preset is not None:
            r["channel"] = preset["channel"]
        if not r.get("text") and r.get("title"):
            r["text"] = r["title"]                    # es. post Reddit senza corpo
        if not r.get("text"):
            continue
        r["source_tool"] = "apify"
        records.append(r)
    return records


register(ApifySource())
