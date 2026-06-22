from __future__ import annotations

from dataclasses import dataclass

from rapidfuzz import fuzz

from app.ingest.ai.mapping_suggest import MappingSuggester
from app.ingest.fingerprint import normalize_header
from app.ingest.normalize import FIELD_TYPES

FIELD_ALIASES: dict[str, set[str]] = {
    "author_handle": {"author", "autore", "user", "username", "handle", "screen name", "profilo", "account"},
    "author_name": {"author name", "name", "nome", "full name", "display name", "nome autore"},
    "text": {"text", "testo", "message", "messaggio", "post", "content", "contenuto", "snippet", "body"},
    "url": {"url", "link", "permalink", "post url", "indirizzo", "web"},
    "external_id": {"id", "post id", "external id", "tweet id", "mention id", "uid"},
    "channel": {"channel", "canale", "platform", "piattaforma", "source", "network", "social network"},
    "source_tool": {"tool", "source tool", "strumento"},
    "published_at": {"date", "data", "datetime", "published", "published at", "timestamp", "created", "created at", "data pubblicazione"},
    "language": {"language", "lingua", "lang", "idioma"},
    "media_type": {"media type", "type", "tipo", "content type", "tipo contenuto"},
    "author_followers": {"followers", "follower", "seguaci", "audience", "fan", "fans"},
    "likes": {"likes", "like", "mi piace", "favorites", "reactions", "reazioni"},
    "comments": {"comments", "commenti", "replies", "risposte"},
    "shares": {"shares", "share", "condivisioni", "retweets", "reposts"},
    "views": {"views", "visualizzazioni", "impressions", "impressioni"},
    "reach": {"reach", "copertura"},
    "engagement": {"engagement", "interazioni", "engagement rate", "tasso engagement"},
    "sentiment": {"sentiment", "tono", "polarity", "polarita"},
    "country": {"country", "paese", "nazione", "geo", "location", "località"},
}

# rapidfuzz ratio (0-100); >=88 ~ near-exact header match, avoids false positives on short tokens
_FUZZY_THRESHOLD = 88


@dataclass
class ColumnProposal:
    column: str
    canonical_field: str | None
    confidence: float
    source: str  # template | heuristic | ai | unmapped


def _heuristic_match(header: str) -> tuple[str | None, float]:
    nh = normalize_header(header)
    if not nh:
        return None, 0.0
    for field, aliases in FIELD_ALIASES.items():
        if nh == field or nh in aliases:
            return field, 1.0
    best_field: str | None = None
    best_score = 0.0
    for field, aliases in FIELD_ALIASES.items():
        for alias in aliases | {field}:
            score = fuzz.ratio(nh, normalize_header(alias))
            if score > best_score:
                best_field, best_score = field, score
    if best_score >= _FUZZY_THRESHOLD:
        return best_field, round(best_score / 100.0, 3)
    return None, 0.0


def propose_mapping(
    headers: list[str],
    sample_rows: list[dict],
    *,
    template: dict[str, str] | None = None,
    suggester: MappingSuggester | None = None,
) -> list[ColumnProposal]:
    template_map = template or {}
    proposals: list[ColumnProposal] = []
    unresolved: list[str] = []
    for header in headers:
        mapped = template_map.get(header)
        if mapped in FIELD_TYPES:
            proposals.append(ColumnProposal(header, mapped, 1.0, "template"))
            continue
        field, confidence = _heuristic_match(header)
        if field is not None:
            proposals.append(ColumnProposal(header, field, confidence, "heuristic"))
        else:
            proposals.append(ColumnProposal(header, None, 0.0, "unmapped"))
            unresolved.append(header)

    if unresolved and suggester is not None:
        try:
            ai_map = suggester.suggest(headers, sample_rows, unresolved)
        except Exception:
            ai_map = {}
        index = {p.column: p for p in proposals}
        for column, field in ai_map.items():
            if field in FIELD_TYPES and column in index:
                proposal = index[column]
                proposal.canonical_field = field
                proposal.confidence = 0.6
                proposal.source = "ai"
    return proposals
