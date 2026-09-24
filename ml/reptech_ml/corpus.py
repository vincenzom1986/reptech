"""Corpus di addestramento RepTech a partire dagli export di research-insight.

Input: file CSV nel formato di `GET /projects/{id}/export.csv` (header `id` + FIELD_TYPES).
BW/Sprinklr/Apify passano prima dal wizard di ingest esistente → qui si legge un solo formato.

Esclusioni allineate al capitolato (RF-SOCIAL-OBB-002, RF-NEWS-OBB-002), autori
pseudonimizzati (HMAC con salt segreto), nomi degli enti mascherati sul target.
Il testo originale resta nel record: il corpus NON va mai in git (ml/data/corpus/ è ignorato).
"""
from __future__ import annotations

import csv
import hashlib
import hmac
import json
import random
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable

from app.metrics.dedup import norm_text
from reptech_ml.dictionaries import Entity
from reptech_ml.entities import EntityMatcher, target_of

NEWS_CHANNELS = frozenset({"news", "online news", "notizie", "stampa", "press", "print", "editorial"})

_SPONSOR_RE = re.compile(
    r"(?<!\w)(?:#(?:adv|ad|sponsored|sponsorizzato|sponsor|partnership|advertising)(?!\w)"
    r"|in collaborazione con|contenuto sponsorizzato|post sponsorizzato|paid partnership)",
    re.IGNORECASE)
_ROUNDUP_RE = re.compile(
    r"^\s*borsa\s*:|ftse\s*mib|piazza affari|rassegna stampa|rassegna\s*:|le notizie del giorno"
    r"|quotazioni|chiusura dei mercati", re.IGNORECASE)
_MAX_ENTITIES_NEWS = 4

STAT_KEYS = ("read", "empty_or_short", "spam", "duplicate", "sponsorship", "news_roundup",
             "no_entity", "kept")


@dataclass
class CorpusRecord:
    uid: str
    source_type: str              # "post" | "news"
    channel: str | None
    lang: str | None
    published_at: str | None
    author_pseudo: str | None
    text: str
    text_masked: str
    target_entity: str | None
    mention_kind: str | None      # "explicit" | "implicit"
    tool_sentiment: float | None  # SOLO per stratificare: mai usato come etichetta


def _blank(v) -> str | None:
    s = (v or "").strip()
    return s or None


def _float(v) -> float | None:
    try:
        return float(v) if _blank(v) is not None else None
    except ValueError:
        return None


def _truthy(v) -> bool:
    return (v or "").strip().lower() in ("true", "1", "yes", "sì", "si")


def pseudonymise(handle: str | None, salt: bytes) -> str | None:
    h = (handle or "").strip().lstrip("@").lower()
    if not h:
        return None
    return hmac.new(salt, h.encode("utf-8"), hashlib.sha256).hexdigest()[:16]


def source_type_of(channel: str | None) -> str:
    return "news" if (channel or "").strip().lower() in NEWS_CHANNELS else "post"


def _read_rows(paths: Iterable[str | Path]):
    csv.field_size_limit(min(sys.maxsize, 2 ** 31 - 1))   # articoli news lunghi
    for path in paths:
        p = Path(path)
        with p.open(newline="", encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                yield p.name, row


def build_corpus(paths: Iterable[str | Path], entities: list[Entity], *, salt: bytes,
                 min_chars: int = 3) -> tuple[list[CorpusRecord], dict]:
    if not salt:
        raise ValueError("salt di pseudonimizzazione obbligatorio")
    matcher = EntityMatcher(entities)
    stats = dict.fromkeys(STAT_KEYS, 0)
    seen: set[str] = set()
    out: list[CorpusRecord] = []
    for fname, row in _read_rows(paths):
        stats["read"] += 1
        text = (row.get("text") or "").strip()
        if len(text) < min_chars:
            stats["empty_or_short"] += 1
            continue
        if _truthy(row.get("spam")):
            stats["spam"] += 1
            continue
        if _SPONSOR_RE.search(text):
            stats["sponsorship"] += 1
            continue
        src = source_type_of(row.get("channel"))
        hits = matcher.match(text)
        if src == "news" and (_ROUNDUP_RE.search(text) or len(hits) > _MAX_ENTITIES_NEWS):
            stats["news_roundup"] += 1
            continue
        target = target_of(hits)
        if target is None:
            stats["no_entity"] += 1
            continue
        key = norm_text(text)
        if key in seen:
            stats["duplicate"] += 1
            continue
        seen.add(key)
        out.append(CorpusRecord(
            uid=hashlib.sha1(f"{fname}|{row.get('id', stats['read'])}".encode()).hexdigest()[:16],
            source_type=src,
            channel=_blank(row.get("channel")),
            lang=_blank(row.get("language")),
            published_at=_blank(row.get("published_at")),
            author_pseudo=pseudonymise(row.get("author_handle"), salt),
            text=text,
            text_masked=matcher.mask(text, target.entity_id),
            target_entity=target.entity_id,
            mention_kind=target.kind,
            tool_sentiment=_float(row.get("sentiment")),
        ))
        stats["kept"] += 1
    return out, stats


def _bucket(s: float | None) -> str:
    if s is None:
        return "unk"
    return "neg" if s < -0.33 else "pos" if s > 0.33 else "neu"


def stratified_sample(records: list[CorpusRecord], n: int, *, neg_oversample: float = 2.0,
                      seed: int = 13) -> list[CorpusRecord]:
    """Campione stratificato per (fonte, fascia di sentiment del tool) con i negativi pesati
    `neg_oversample` volte (valgono metà dei punti del sentiment in RDI)."""
    if n >= len(records):
        return sorted(records, key=lambda r: r.uid)
    strata: dict[tuple, list[CorpusRecord]] = {}
    for r in sorted(records, key=lambda r: r.uid):
        strata.setdefault((r.source_type, _bucket(r.tool_sentiment)), []).append(r)
    weight = {k: len(v) * (neg_oversample if k[1] == "neg" else 1.0) for k, v in strata.items()}
    alloc = dict.fromkeys(strata, 0)
    remaining = n
    active = set(strata)
    while remaining > 0 and active:                     # quote proporzionali con tetto per strato
        tot = sum(weight[k] for k in active)
        quotas = {k: remaining * weight[k] / tot for k in active}
        added = 0
        for k in sorted(active, key=lambda k: -(quotas[k] % 1)):
            want = int(quotas[k]) or (1 if added < remaining else 0)
            take = min(want, len(strata[k]) - alloc[k], remaining - added)
            alloc[k] += take
            added += take
        remaining -= added
        active = {k for k in active if alloc[k] < len(strata[k])}
        if added == 0:
            break
    rng = random.Random(seed)
    sample = [r for k in sorted(strata) for r in rng.sample(strata[k], alloc[k])]
    return sorted(sample, key=lambda r: r.uid)


def write_jsonl(records: Iterable[CorpusRecord], path: str | Path) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(asdict(r), ensure_ascii=False) + "\n")


def read_jsonl(path: str | Path) -> list[CorpusRecord]:
    with Path(path).open(encoding="utf-8") as f:
        return [CorpusRecord(**json.loads(line)) for line in f if line.strip()]
