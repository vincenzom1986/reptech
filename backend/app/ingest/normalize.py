from __future__ import annotations

import re
from datetime import datetime
from urllib.parse import urlparse

import polars as pl
from dateutil import parser as dateparser

from app.ingest.classify_post_type import classify_post_type
from app.ingest.threads import clean_thread_id, safe_http_url

# Canonical field -> coercion type tag.
FIELD_TYPES: dict[str, str] = {
    "text": "str",
    "url": "str",
    "channel": "str",
    "source_tool": "str",
    "external_id": "str",
    "author_handle": "str",
    "author_name": "str",
    "language": "str",
    "media_type": "str",
    "country": "str",
    "spam": "bool",
    "influencer_score": "float",
    "domain": "str",
    "gender": "str",
    "author_followers": "int",
    "likes": "int",
    "comments": "int",
    "shares": "int",
    "views": "int",
    "reach": "int",
    "engagement": "float",
    "sentiment": "sentiment",
    "published_at": "datetime",
    # RepTech: ricostruzione domanda→risposta e titoli degli articoli (additivi: export +3 colonne)
    "parent_external_id": "str",
    "thread_id": "str",
    "title": "str",
    # Social: link e proprietario del post a cui appartiene il thread (Brandwatch threadURL/threadAuthor)
    "thread_url": "str",
    "thread_author": "str",
}

FIELD_DESCRIPTIONS: dict[str, str] = {
    "text": "Testo del post/commento",
    "url": "URL della mention",
    "channel": "Canale/piattaforma (instagram, tiktok, web, …)",
    "source_tool": "Tool di origine dell'export",
    "external_id": "ID esterno della mention nel tool/piattaforma",
    "author_handle": "Handle/username dell'autore",
    "author_name": "Nome visualizzato dell'autore",
    "author_followers": "Numero di follower dell'autore",
    "published_at": "Data/ora di pubblicazione",
    "language": "Lingua del contenuto",
    "media_type": "Tipo di contenuto (post, comment, video, …)",
    "likes": "Numero di like",
    "comments": "Numero di commenti",
    "shares": "Numero di condivisioni/retweet",
    "views": "Numero di visualizzazioni/impression",
    "reach": "Reach/copertura",
    "engagement": "Engagement totale o rate",
    "sentiment": "Sentiment in scala −1..+1",
    "country": "Paese/geo",
    "spam": "Flag spam/junk (true/false)",
    "influencer_score": "Punteggio di influenza dell'autore",
    "domain": "Dominio/sito della fonte",
    "gender": "Genere dell'autore (dove noto)",
    "parent_external_id": "ID esterno del post a cui questo risponde (thread)",
    "thread_id": "ID della conversazione/thread",
    "title": "Titolo (articoli di stampa)",
    "thread_url": "Link del post a cui appartiene la conversazione",
    "thread_author": "Account proprietario del post della conversazione",
}

_SENTIMENT_LABELS: dict[str, float] = {
    "positive": 1.0, "pos": 1.0, "positivo": 1.0,
    "neutral": 0.0, "neu": 0.0, "neutro": 0.0,
    "negative": -1.0, "neg": -1.0, "negativo": -1.0,
}

# Dominio -> canale, per dedurre il channel dall'url quando la sorgente (es.
# export Apify) non ha una colonna canale dedicata.
_CHANNEL_DOMAINS: dict[str, str] = {
    "tiktok.com": "TikTok", "linkedin.com": "LinkedIn", "instagram.com": "Instagram",
    "facebook.com": "Facebook", "twitter.com": "Twitter", "x.com": "Twitter",
    "youtube.com": "YouTube", "youtu.be": "YouTube", "reddit.com": "Reddit",
}


def channel_from_url(url: str | None) -> str | None:
    """Canale dedotto dal dominio dell'url (fallback quando la sorgente non ha la colonna)."""
    if not url:
        return None
    netloc = (urlparse(str(url).strip()).netloc or "").lower().split(":")[0]
    for domain, channel in _CHANNEL_DOMAINS.items():
        if netloc == domain or netloc.endswith("." + domain):
            return channel
    return None


def _is_blank(value: object) -> bool:
    return value is None or (isinstance(value, str) and value.strip() == "")


def _coerce_str(value: object) -> str | None:
    if _is_blank(value):
        return None
    return str(value).strip()


def _coerce_int(value: object) -> int | None:
    if _is_blank(value):
        return None
    try:
        return int(float(str(value).replace(",", "").strip()))
    except (ValueError, TypeError):
        return None


def _coerce_float(value: object) -> float | None:
    if _is_blank(value):
        return None
    try:
        return float(str(value).replace(",", "").strip())
    except (ValueError, TypeError):
        return None


_BOOL_TRUE = {"true", "vero", "yes", "si", "sì", "1", "y", "t"}
_BOOL_FALSE = {"false", "falso", "no", "0", "n", "f"}


def _coerce_bool(value: object) -> bool | None:
    if _is_blank(value):
        return None
    if isinstance(value, bool):
        return value
    s = str(value).strip().lower()
    if s in _BOOL_TRUE:
        return True
    if s in _BOOL_FALSE:
        return False
    return None


def _coerce_datetime(value: object) -> datetime | None:
    if _is_blank(value):
        return None
    if isinstance(value, datetime):
        return value
    s = str(value).strip()
    try:
        # ISO-style (YYYY-...) is unambiguous: use yearfirst to avoid dayfirst misparse.
        if re.match(r"^\d{4}[-/]", s):
            return dateparser.parse(s, yearfirst=True)
        return dateparser.parse(s, dayfirst=True)
    except (ValueError, OverflowError, TypeError):
        return None


def _coerce_sentiment(value: object) -> float | None:
    if _is_blank(value):
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    label = str(value).strip().lower()
    if label in _SENTIMENT_LABELS:
        return _SENTIMENT_LABELS[label]
    return _coerce_float(value)


def coerce_value(field: str, value: object) -> object | None:
    tag = FIELD_TYPES.get(field, "str")
    if tag == "int":
        return _coerce_int(value)
    if tag == "float":
        return _coerce_float(value)
    if tag == "bool":
        return _coerce_bool(value)
    if tag == "datetime":
        return _coerce_datetime(value)
    if tag == "sentiment":
        return _coerce_sentiment(value)
    return _coerce_str(value)


def normalize_dataframe(df: pl.DataFrame, mapping: dict[str, str], *, thread_fields: bool = True) -> list[dict]:
    """Map source columns to canonical mention fields, preserving the raw row.

    `mapping` is {source_column: canonical_field}. Output is one dict per row
    with mapped canonical fields plus a `raw` key holding the original row.
    thread_fields=False (RepTech projects): the Brandwatch thread entry type is not read and a
    thread id "0" is kept as it is, as before these fields existed.
    """
    rows = df.to_dicts()
    result: list[dict] = []
    for row in rows:
        record: dict = {"raw": row}
        for source_col, canonical_field in mapping.items():
            if canonical_field not in FIELD_TYPES:
                continue
            value = coerce_value(canonical_field, row.get(source_col))
            if value in (None, "") and record.get(canonical_field) not in (None, ""):
                continue  # un vuoto non sovrascrive mai un valore pieno
            record[canonical_field] = value
        if not record.get("channel") and record.get("url"):
            record["channel"] = channel_from_url(record.get("url"))
        record["post_type"] = classify_post_type(row, channel=record.get("channel"), thread_entry=thread_fields)
        # Brandwatch writes thread id "0" on the posts; thread links must be http(s)
        if thread_fields and "thread_id" in record:
            record["thread_id"] = clean_thread_id(record["thread_id"])
        if "thread_url" in record:
            record["thread_url"] = safe_http_url(record["thread_url"])
        result.append(record)
    return result
