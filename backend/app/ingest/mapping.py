from __future__ import annotations

import re
from collections import defaultdict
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
# Alias piu' corti di cosi' matchano SOLO in modo esatto: il fuzzy su token corti
# produce falsi positivi reali ("poste" ~ "post" = 88.9 -> text azzerato, caso ADM).
_FUZZY_MIN_ALIAS_LEN = 5
# Campi che rendono un file "utilizzabile": se coperti, l'AI di mapping non serve.
KEY_FIELDS = ("published_at", "text", "channel", "author_handle", "sentiment")
# Cap colonne inviate al suggester (prompt piccoli = risposte rapide).
_AI_MAX_COLUMNS = 40


@dataclass
class ColumnProposal:
    column: str
    canonical_field: str | None
    confidence: float
    source: str  # template | heuristic | ai | demoted | unmapped
    demoted_for: str | None = None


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
            if len(alias.strip()) < _FUZZY_MIN_ALIAS_LEN:
                continue  # alias corti: solo match esatto
            score = fuzz.ratio(nh, _match_normalize(alias))
            if score > best_score:
                best_field, best_score = field, score
    if best_score >= _FUZZY_THRESHOLD:
        return best_field, round(best_score / 100.0, 3)
    return None, 0.0


def _column_coverage(column: str, sample_rows: list[dict]) -> tuple[int, float]:
    """(#valori non vuoti nei sample, lunghezza media dei non vuoti)."""
    values = [
        str(r.get(column)).strip()
        for r in sample_rows
        if r.get(column) is not None and str(r.get(column)).strip()
    ]
    if not values:
        return 0, 0.0
    return len(values), sum(len(v) for v in values) / len(values)


def _demote_duplicate_candidates(proposals: list[ColumnProposal], sample_rows: list[dict]) -> None:
    """Se piu' colonne puntano allo stesso campo, ne resta UNA sola.

    Il template (scelta umana) non viene mai declassato; tra le proposte
    automatiche vince la copertura nei sample, poi la lunghezza media dei
    valori, poi l'ordine file. Le perdenti diventano canonical_field=None con
    source="demoted" e demoted_for=<campo>: il wizard le mostra come
    alternative senza mapparle (fix del caso reale 'poste' vs 'Full Text')."""
    by_field: dict[str, list[tuple[int, ColumnProposal]]] = defaultdict(list)
    for i, p in enumerate(proposals):
        if p.canonical_field:
            by_field[p.canonical_field].append((i, p))
    for field, cands in by_field.items():
        if len(cands) < 2:
            continue
        if any(p.source == "template" for _, p in cands):
            losers = [p for _, p in cands if p.source != "template"]
        else:
            ranked = sorted(
                cands,
                key=lambda ip: (
                    -_column_coverage(ip[1].column, sample_rows)[0],
                    -_column_coverage(ip[1].column, sample_rows)[1],
                    ip[0],
                ),
            )
            losers = [p for _, p in ranked[1:]]
        for p in losers:
            p.demoted_for = p.canonical_field
            p.canonical_field = None
            p.confidence = 0.0
            p.source = "demoted"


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

    covered = {p.canonical_field for p in proposals if p.canonical_field}
    key_missing = any(k not in covered for k in KEY_FIELDS)
    if unresolved and suggester is not None and template is None and key_missing:
        try:
            ai_map = suggester.suggest(
                headers, sample_rows, unresolved[:_AI_MAX_COLUMNS], db=db, org_id=org_id,
            )
        except Exception:
            ai_map = {}
        index = {p.column: p for p in proposals}
        for column, field in ai_map.items():
            if field in FIELD_TYPES and column in index:
                proposal = index[column]
                proposal.canonical_field = field
                proposal.confidence = 0.6
                proposal.source = "ai"

    _demote_duplicate_candidates(proposals, sample_rows)
    return proposals
