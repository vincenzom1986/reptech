from __future__ import annotations

import re
from dataclasses import dataclass

from rapidfuzz import fuzz

from app.ingest.ai.mapping_suggest import MappingSuggester
from app.ingest.fingerprint import normalize_header
from app.ingest.normalize import FIELD_TYPES

# Alias dei campi canonici. Gli header vengono confrontati dopo _match_normalize
# (lowercase + split camelCase + punteggiatura->spazio), quindi gli alias qui sono
# nella stessa forma "spaziata e minuscola". Coprono IT/EN e i nomi dei principali
# tool di social listening (Brandwatch, Talkwalker, Meltwater, Sprinklr, ...).
FIELD_ALIASES: dict[str, set[str]] = {
    "author_handle": {
        "author", "autore", "user", "username", "user name", "handle", "screen name",
        "sender screen name", "sender", "profilo", "account", "account name", "from user", "from",
    },
    "author_name": {"author name", "name", "nome", "full name", "display name", "nome autore", "sender listed name"},
    "text": {"text", "testo", "message", "messaggio", "post", "content", "contenuto", "snippet", "body", "full text"},
    "url": {"url", "link", "permalink", "post url", "indirizzo", "web", "original url"},
    "external_id": {
        "id", "post id", "external id", "tweet id", "mention id", "uid", "guid",
        "universal message id", "message id", "global id",
    },
    "channel": {"channel", "canale", "platform", "piattaforma", "source", "network", "social network", "media provider", "page type"},
    "source_tool": {"tool", "source tool", "strumento"},
    "published_at": {
        "date", "data", "datetime", "published", "published at", "publish date", "post date", "post time",
        "timestamp", "created", "created at", "created time", "created date", "create time",
        "data pubblicazione", "published date",
    },
    "language": {"language", "lingua", "lang", "idioma", "language code"},
    "media_type": {"media type", "type", "tipo", "content type", "tipo contenuto", "media type list", "media types", "type list"},
    "author_followers": {
        "followers", "follower", "seguaci", "audience", "fan", "fans",
        "followers count", "sender followers count", "follower count",
    },
    "likes": {"likes", "like", "mi piace", "favorites", "reactions", "reazioni"},
    "comments": {"comments", "commenti", "replies", "risposte", "reply count"},
    "shares": {"shares", "share", "condivisioni", "retweets", "reposts", "retweet count"},
    "views": {"views", "visualizzazioni", "impressions", "impressioni", "impression count"},
    "reach": {"reach", "copertura", "estimated reach"},
    "engagement": {"engagement", "interazioni", "engagement rate", "tasso engagement"},
    "sentiment": {"sentiment", "tono", "polarity", "polarita"},
    "country": {"country", "paese", "nazione", "geo", "location", "località", "country code"},
    "spam": {"spam", "is spam", "junk", "spam flag"},
    "influencer_score": {"influencer score", "sender influencer score", "influence score", "klout", "influence"},
    "domain": {"domain", "dominio", "site", "sito", "source domain", "website"},
    "gender": {"gender", "genere", "sesso", "sender gender", "author gender"},
}

# rapidfuzz ratio (0-100); >=88 ~ near-exact header match, avoids false positives on short tokens
_FUZZY_THRESHOLD = 88


@dataclass
class ColumnProposal:
    column: str
    canonical_field: str | None
    confidence: float
    source: str  # template | heuristic | ai | unmapped


# Inserisce uno spazio ai confini camelCase (es. "SenderScreenName" -> "Sender Screen Name")
# così header compatti dei tool (Brandwatch, ecc.) combaciano con gli alici spaziati.
# Usata SOLO per il matching del mapping; il fingerprint resta su normalize_header (template stabili).
_CAMEL_BOUNDARY = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")


def _match_normalize(text: str) -> str:
    spaced = _CAMEL_BOUNDARY.sub(" ", str(text))
    return normalize_header(spaced)


def _heuristic_match(header: str) -> tuple[str | None, float]:
    nh = _match_normalize(header)
    if not nh:
        return None, 0.0
    for field, aliases in FIELD_ALIASES.items():
        if nh == field or nh in aliases:
            return field, 1.0
    best_field: str | None = None
    best_score = 0.0
    for field, aliases in FIELD_ALIASES.items():
        for alias in aliases | {field}:
            score = fuzz.ratio(nh, _match_normalize(alias))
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
    db=None,
    org_id: int | None = None,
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
            ai_map = suggester.suggest(headers, sample_rows, unresolved, db=db, org_id=org_id)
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
