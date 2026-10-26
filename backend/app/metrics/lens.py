"""Pure helpers for the "lens" (VeraLab-style) endpoints: compact rows without text."""
from __future__ import annotations

from app.ingest.threads import MEDIA_CHANNELS, clean_thread_id, is_media_channel, norm_account  # noqa: F401
from app.metrics.insights import is_placeholder_handle

UNKNOWN_CHANNEL = "(sconosciuto)"


def sentiment_bucket(value: float | None) -> str | None:
    if value is None:
        return None
    if value > 0.33:
        return "positive"
    if value < -0.33:
        return "negative"
    return "neutral"


def safe_url(url: str | None) -> str:
    u = (url or "").strip()
    return u if u.lower().startswith(("http://", "https://")) else ""


def clean_author(handle: str | None) -> str:
    return "" if is_placeholder_handle(handle) else (handle or "").strip()


def account_key(handle: str | None) -> str:
    """Normalized account for comparisons ("" for placeholders/unknown)."""
    return "" if is_placeholder_handle(handle) else norm_account(handle)


def thread_key(parent: str | None, thread_id: str | None) -> str:
    """Grouping key of the conversation: the parent id, else the thread id ("" if none)."""
    return (parent or "").strip() or (clean_thread_id(thread_id) or "")


# post types for which a thread id alone means "reply" (a post, repost or article with a
# thread id is the root of a conversation or a share, not an answer)
_THREAD_ID_REPLY_TYPES = frozenset({None, "", "unknown", "reply"})


def is_reply(post_type: str | None, parent: str | None, thread_id: str | None) -> bool:
    """The parent wins (classify_post_type also calls "post" a photo/video/status); a thread id
    counts only when the type is unknown or reply."""
    if (parent or "").strip():
        return True
    if post_type == "reply":
        return True
    return bool(clean_thread_id(thread_id)) and post_type in _THREAD_ID_REPLY_TYPES


def thread_owner(r) -> tuple[str, str]:
    """(normalized key, original) of the thread owner: the thread author for a reply,
    the author itself for a post ("" if unknown)."""
    if is_reply(r.post_type, r.parent, r.thread_id):
        original = (r.thread_author or "").strip()
    else:
        original = (r.author_handle or "").strip()
    key = account_key(original)
    return key, (original if key else "")


def build_row(r, theme_names: list[str], brand_names: list[str]) -> dict:
    """r: a result row with id, day, channel, sentiment, author_handle, reach, inter,
    domain, post_type, parent, thread_id, thread_author, url."""
    channel = (r.channel or "").strip() or UNKNOWN_CHANNEL
    return {
        "id": r.id,
        "d": r.day,
        "p": channel,
        "s": sentiment_bucket(r.sentiment),
        "t": theme_names,
        "pr": brand_names,
        "a": clean_author(r.author_handle),
        "ak": account_key(r.author_handle),
        "r": int(r.reach or 0),
        "i": int(round(float(r.inter or 0))),
        "dom": (r.domain or "").strip(),
        "reply": is_reply(r.post_type, r.parent, r.thread_id),
        "tu": thread_key(r.parent, r.thread_id),
        "ow": thread_owner(r)[0],
        "media": is_media_channel(r.channel),
        "u": safe_url(r.url),
    }
