"""Pure helpers for the "lens" (VeraLab-style) endpoints: compact rows without text."""
from __future__ import annotations

from app.metrics.insights import is_placeholder_handle

UNKNOWN_CHANNEL = "(sconosciuto)"

# Channels counted as "media and news" (matched case-insensitively, trimmed).
MEDIA_CHANNELS = frozenset({
    "news", "blog", "blogs", "forum", "forums", "review", "reviews", "web", "website",
    "sites", "news/blogs", "articles", "press",
})


def sentiment_bucket(value: float | None) -> str | None:
    if value is None:
        return None
    if value > 0.33:
        return "positive"
    if value < -0.33:
        return "negative"
    return "neutral"


def is_media_channel(channel: str | None) -> bool:
    return (channel or "").strip().lower() in MEDIA_CHANNELS


def safe_url(url: str | None) -> str:
    u = (url or "").strip()
    return u if u.lower().startswith(("http://", "https://")) else ""


def clean_author(handle: str | None) -> str:
    return "" if is_placeholder_handle(handle) else (handle or "").strip()


def build_row(r, theme_names: list[str], brand_names: list[str]) -> dict:
    """r: a result row with id, day, channel, sentiment, author_handle, reach, inter,
    domain, post_type, parent, url."""
    channel = (r.channel or "").strip() or UNKNOWN_CHANNEL
    parent = r.parent or ""
    return {
        "id": r.id,
        "d": r.day,
        "p": channel,
        "s": sentiment_bucket(r.sentiment),
        "t": theme_names,
        "pr": brand_names,
        "a": clean_author(r.author_handle),
        "r": int(r.reach or 0),
        "i": int(round(float(r.inter or 0))),
        "dom": (r.domain or "").strip(),
        "reply": (r.post_type == "reply") or bool(parent),
        "tu": parent,
        "media": is_media_channel(r.channel),
        "u": safe_url(r.url),
    }
