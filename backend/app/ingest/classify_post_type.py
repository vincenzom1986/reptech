from __future__ import annotations

import re

from rapidfuzz import fuzz

from app.ingest.threads import is_media_channel

# Nomi-colonna che indicano il "tipo" del contenuto, in ordine di priorità (più
# specifici prima). Tool-agnostic: i nomi variano tra tool ma cadono qui via alias/fuzzy.
# Brandwatch "Thread Entry Type" (post | reply): read apart, see classify_post_type.
_THREAD_ENTRY_ALIASES = ["thread entry type", "threadentrytype"]
_TYPE_COLUMN_ALIASES = [
    "message type", "post type", "content type", "page type",
    "entry type", "status type", "media type", "type",
]
# Nomi-colonna che indicano strutturalmente una reply (presenza di un parent).
_PARENT_COLUMN_ALIASES = [
    "parent universal message id", "parent post id", "parent id",
    "in reply to status id", "in reply to", "reply to id", "thread parent",
]
# Vocabolario di valori (substring, lowercase). Precedenza: repost > reply > news > post.
_VALUE_TOKENS: list[tuple[str, tuple[str, ...]]] = [
    ("repost", ("repost", "retweet", "share", "condivisione")),
    ("reply", ("reply", "comment", "commento", "risposta", "response")),
    ("news", ("news", "article", "articolo", "blog", "forum", "review", "press")),
    ("post", ("post", "update", "tweet", "status", "video", "photo", "story", "original")),
]
_NEWS_CHANNELS = {"web", "print", "wordpress"}
_FUZZY_THRESHOLD = 88  # come mapping.py


def _norm(text: object) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(text).lower()).strip()


def _find_value(row: dict, aliases: list[str]) -> str | None:
    """Valore della prima colonna (in ordine di priorità degli alias) il cui nome
    normalizzato matcha un alias, esatto prima poi fuzzy. Salta valori vuoti."""
    norm_row = {_norm(k): v for k, v in row.items()}
    for a in aliases:  # exact pass, priorità alias
        v = norm_row.get(_norm(a))
        if v is not None and str(v).strip() != "":
            return str(v)
    for a in aliases:  # fuzzy pass, priorità alias
        na = _norm(a)
        for nk, v in norm_row.items():
            if v is None or str(v).strip() == "":
                continue
            if fuzz.ratio(nk, na) >= _FUZZY_THRESHOLD:
                return str(v)
    return None


def _classify_generic(row: dict, channel: str | None) -> str:
    type_value = _find_value(row, _TYPE_COLUMN_ALIASES)
    if type_value is not None:
        v = type_value.lower()
        if re.search(r"\brt\b", v):  # "RT @..." → repost (token corto, con confine)
            return "repost"
        for bucket, tokens in _VALUE_TOKENS:
            if any(tok in v for tok in tokens):
                return bucket
    if _find_value(row, _PARENT_COLUMN_ALIASES) is not None:
        return "reply"
    if channel and channel.strip().lower() in _NEWS_CHANNELS:
        return "news"
    return "unknown"


def classify_post_type(row: dict, channel: str | None = None, *, thread_entry: bool = True) -> str:
    """thread_entry=False ignores the Brandwatch "Thread Entry Type" column (RepTech projects keep
    the classification they had before it was read)."""
    base = _classify_generic(row, channel)
    if not thread_entry:
        return base
    entry = _find_value(row, _THREAD_ENTRY_ALIASES)
    if entry is None:
        return base
    e = entry.strip().lower()
    if e in ("reply", "comment", "replies", "comments"):
        return "reply"
    if e in ("post", "posts") and base in ("post", "unknown"):
        # an article stays "news", never "post" (reposts/replies found elsewhere are kept)
        return "news" if is_media_channel(channel) else "post"
    return base
