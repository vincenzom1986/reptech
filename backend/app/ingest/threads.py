"""Thread fields (post vs reply, thread id/url/owner) shared by the Brandwatch connector,
the file import and the backfill of rows already in the DB: one function, no drift."""
from __future__ import annotations

import re

# Raw keys are compared after dropping case and punctuation, so the API keys
# ("threadEntryType") and the file headers ("Thread Entry Type") are the same key.
_KEY_ENTRY_TYPE = "threadentrytype"
_KEY_THREAD_ID = "threadid"
_KEY_THREAD_URL = "threadurl"
_KEY_THREAD_AUTHOR = "threadauthor"

_KEY_PAGE_TYPES = ("pagetype", "pagetypename")

# Channels counted as "media and news" (matched case-insensitively, trimmed).
MEDIA_CHANNELS = frozenset({
    "news", "blog", "blogs", "forum", "forums", "review", "reviews", "web", "website",
    "sites", "news/blogs", "articles", "press",
})

_REPLY_VALUES = {"reply", "comment", "replies", "comments"}
_POST_VALUES = {"post", "posts"}


def _key(name: object) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(name).lower())


def _text(value: object) -> str | None:
    if value is None or isinstance(value, bool):
        return None
    s = str(value).strip()
    return s or None


def is_media_channel(channel: object) -> bool:
    return (_text(channel) or "").lower() in MEDIA_CHANNELS


def entry_type_to_post_type(value: object) -> str | None:
    """'reply'/'comment' -> 'reply', 'post' -> 'post', anything else -> None."""
    s = (_text(value) or "").lower()
    if s in _REPLY_VALUES:
        return "reply"
    if s in _POST_VALUES:
        return "post"
    return None


def clean_thread_id(value: object) -> str | None:
    """Brandwatch writes "0" as thread id of the posts: that is "no thread", not a thread."""
    s = _text(value)
    if s is None or s == "0":
        return None
    return s


def safe_http_url(value: object) -> str | None:
    s = _text(value)
    if s is None or not s.lower().startswith(("http://", "https://")):
        return None
    return s


def thread_fields_from_raw(raw: object) -> dict:
    """{post_type, thread_id, thread_url, thread_author} from a raw mention (None where absent).

    thread_id is kept only for replies (for the posts Brandwatch writes "0" or the post id itself).
    An article (media pageType: news, blog, forum, review, web…) is "news", never "post"; a reply
    on a media page stays "reply"."""
    out = {"post_type": None, "thread_id": None, "thread_url": None, "thread_author": None}
    if not isinstance(raw, dict):
        return out
    values: dict[str, object] = {}
    wanted = (_KEY_ENTRY_TYPE, _KEY_THREAD_ID, _KEY_THREAD_URL, _KEY_THREAD_AUTHOR) + _KEY_PAGE_TYPES
    for k, v in raw.items():
        nk = _key(k)
        if nk in wanted and nk not in values:
            values[nk] = v
    post_type = entry_type_to_post_type(values.get(_KEY_ENTRY_TYPE))
    if post_type == "post" and any(is_media_channel(values.get(k)) for k in _KEY_PAGE_TYPES):
        post_type = "news"
    out["post_type"] = post_type
    if post_type == "reply":
        out["thread_id"] = clean_thread_id(values.get(_KEY_THREAD_ID))
    out["thread_url"] = safe_http_url(values.get(_KEY_THREAD_URL))
    out["thread_author"] = _text(values.get(_KEY_THREAD_AUTHOR))
    return out


def norm_account(value: object) -> str:
    """Comparison key of an account: trimmed, lowercase, without the leading "@",
    inner whitespace collapsed ("Veralab", "@VERALAB " -> "veralab")."""
    s = _text(value) or ""
    s = s.lstrip("@").strip().lower()
    return re.sub(r"\s+", " ", s)
