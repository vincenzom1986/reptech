"""Connettore RSS 2.0 / Atom: feed pubblici delle testate (titolo, sommario, link, data)."""
from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

from app.ingest.sources.base import ConfigError, FetchError, check_public_url, get_bytes, register

_TAG_RE = re.compile(r"<[^>]+>")
_ATOM = "{http://www.w3.org/2005/Atom}"
_DC = "{http://purl.org/dc/elements/1.1/}"
_CONTENT = "{http://purl.org/rss/1.0/modules/content/}"


def clean_html(s: str | None) -> str:
    return " ".join(html.unescape(_TAG_RE.sub(" ", s or "")).split())


def parse_date(s: str | None) -> datetime | None:
    s = (s or "").strip()
    if not s:
        return None
    try:
        d = parsedate_to_datetime(s)                    # RSS: RFC 822
    except (TypeError, ValueError):
        try:
            d = datetime.fromisoformat(s.replace("Z", "+00:00"))   # Atom: RFC 3339
        except ValueError:
            return None
    return d.astimezone(timezone.utc) if d.tzinfo else d.replace(tzinfo=timezone.utc)


def parse_feed(content: bytes) -> tuple[str | None, list[dict]]:
    """(titolo del feed, voci) — rifiuta DTD/entità (nessuna espansione di entità esterne o a cascata)."""
    head = content[:4096].lower()
    if b"<!doctype" in head or b"<!entity" in content.lower():
        raise FetchError("Feed non ammesso: contiene dichiarazioni DTD/entità")
    try:
        root = ET.fromstring(content)
    except ET.ParseError as exc:
        raise FetchError("Il contenuto non è un feed RSS/Atom valido") from exc
    items = []
    if root.tag == f"{_ATOM}feed":
        feed_title = (root.findtext(f"{_ATOM}title") or "").strip() or None
        for e in root.findall(f"{_ATOM}entry"):
            link = next((l.get("href") for l in e.findall(f"{_ATOM}link") if l.get("rel") in (None, "alternate")), None)
            items.append({"title": (e.findtext(f"{_ATOM}title") or "").strip(),
                          "body": e.findtext(f"{_ATOM}content") or e.findtext(f"{_ATOM}summary"),
                          "link": link, "id": e.findtext(f"{_ATOM}id"),
                          "date": e.findtext(f"{_ATOM}published") or e.findtext(f"{_ATOM}updated"),
                          "author": e.findtext(f"{_ATOM}author/{_ATOM}name")})
        return feed_title, items
    channel = root.find("channel")
    if channel is None:
        raise FetchError("Il contenuto non è un feed RSS/Atom valido")
    feed_title = (channel.findtext("title") or "").strip() or None
    for it in channel.findall("item"):
        items.append({"title": (it.findtext("title") or "").strip(),
                      "body": it.findtext(f"{_CONTENT}encoded") or it.findtext("description"),
                      "link": (it.findtext("link") or "").strip() or None, "id": it.findtext("guid"),
                      "date": it.findtext("pubDate") or it.findtext(f"{_DC}date"),
                      "author": it.findtext(f"{_DC}creator") or it.findtext("author")})
    return feed_title, items


class RssSource:
    kind = "rss"
    label = "Feed RSS/Atom"

    def validate(self, config: dict) -> dict:
        url = (config or {}).get("url")
        if not url:
            raise ConfigError("Indica l'indirizzo del feed")
        return {"url": check_public_url(url), "channel": (config.get("channel") or "News").strip() or "News",
                "language": (config.get("language") or "").strip() or None,
                "publisher": (config.get("publisher") or "").strip() or None}

    def fetch(self, config: dict, *, http) -> list[dict]:
        cfg = self.validate(config)
        feed_title, items = parse_feed(get_bytes(http, cfg["url"]))
        publisher = cfg["publisher"] or feed_title
        out = []
        for it in items:
            title = clean_html(it["title"]) or None
            body = clean_html(it["body"])
            text = body or title
            if not text:
                continue
            out.append({"text": text, "title": title, "url": it["link"],
                        "external_id": (it["id"] or it["link"] or "").strip() or None,
                        "published_at": parse_date(it["date"]),
                        "author_handle": publisher or clean_html(it["author"]) or None,
                        "channel": cfg["channel"], "language": cfg["language"], "source_tool": "rss"})
        return out


register(RssSource())
