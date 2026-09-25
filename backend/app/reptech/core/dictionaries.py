"""Dizionario Tematico e Dizionario Enti (RF-DIZ-OBB-001/002).

Il formato ufficiale JSON della Banca arriverà al kick-off: qui fissiamo un formato canonico
e UN SOLO punto di adattamento (`_pick`, che accetta chiavi italiane o inglesi), così un
cambio di formato tocca solo questo modulo.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

STAT_FIELDS = ("reclami", "esposti", "ricorsi_abf", "rapporti", "finanziamenti", "raccolta")


class DictionaryError(ValueError):
    pass


@dataclass(frozen=True)
class Topic:
    id: str
    name: str
    description: str
    keywords: tuple[str, ...]
    exclude: tuple[str, ...] = ()
    examples: tuple[str, ...] = ()
    priority: int = 0


@dataclass(frozen=True)
class Entity:
    """Voce del Dizionario Enti: campi a–l di RF-DIZ-OBB-001."""
    id: str
    name: str                                  # a) denominazione
    vat: str | None                            # b) partita IVA
    abi: str | None                            # c) codice ABI
    accounts: dict[str, tuple[str, ...]]       # d) account per fonte (handle senza @, lowercase)
    keywords: tuple[str, ...]                  # e) keyword di ricerca aggiuntive
    category: str | None                       # l) classificazione di vigilanza
    stats: dict[str, float | None] = field(default_factory=dict)  # f)–k) dell'anno di riferimento
    # f)–k) per più anni (vista annuale: anno scelto + 2 precedenti), quando il file li fornisce
    stats_by_year: dict[int, dict[str, float | None]] = field(default_factory=dict)


def _pick(obj: dict, *keys: str, default: Any = None) -> Any:
    for k in keys:
        if k in obj and obj[k] is not None:
            return obj[k]
    return default


def _items(raw: Any, *container_keys: str) -> list[dict]:
    if isinstance(raw, list):
        return raw
    if isinstance(raw, dict):
        items = _pick(raw, *container_keys)
        if isinstance(items, list):
            return items
    raise DictionaryError(f"formato non riconosciuto: attesa lista o oggetto con {container_keys}")


def _terms(values: Any) -> tuple[str, ...]:
    if values is None:
        return ()
    if isinstance(values, str):
        values = [values]
    out = []
    for v in values:
        s = " ".join(str(v).split()).lower()
        if s and s not in out:
            out.append(s)
    return tuple(out)


def _texts(values: Any) -> tuple[str, ...]:
    if values is None:
        return ()
    return tuple(str(v).strip() for v in ([values] if isinstance(values, str) else values) if str(v).strip())


def _read(path: str | Path) -> Any:
    return parse_json(Path(path).read_text(encoding="utf-8"), str(path))


def parse_json(text: str | bytes, source: str = "file") -> Any:
    try:
        return json.loads(text)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise DictionaryError(f"{source}: JSON non valido ({exc})") from exc


def _check_unique(ids: list[str], what: str) -> None:
    seen, dup = set(), set()
    for i in ids:
        (dup if i in seen else seen).add(i)
    if dup:
        raise DictionaryError(f"{what}: id duplicati {sorted(dup)}")


def load_topics(path: str | Path) -> list[Topic]:
    return topics_from_data(_read(path))


def topics_from_data(raw: Any) -> list[Topic]:
    topics = []
    for i, t in enumerate(_items(raw, "topics", "temi")):
        tid = str(_pick(t, "id", default="")).strip()
        if not tid:
            raise DictionaryError(f"topic #{i}: id mancante")
        kws = _terms(_pick(t, "keywords", "parole_chiave", "keyword"))
        if not kws:
            raise DictionaryError(f"topic {tid!r}: nessuna keyword valida")
        topics.append(Topic(
            id=tid,
            name=str(_pick(t, "name", "nome", default=tid)).strip(),
            description=str(_pick(t, "description", "descrizione", default="")).strip(),
            keywords=kws,
            exclude=_terms(_pick(t, "exclude", "esclusioni")),
            examples=_texts(_pick(t, "examples", "esempi")),
            priority=int(_pick(t, "priority", "priorita", "priorità", default=0)),
        ))
    _check_unique([t.id for t in topics], "Dizionario Tematico")
    return topics


def _handle(h: Any) -> str:
    return str(h).strip().lstrip("@").lower()


def load_entities(path: str | Path) -> list[Entity]:
    return entities_from_data(_read(path))


def entities_from_data(raw: Any) -> list[Entity]:
    entities = []
    for i, e in enumerate(_items(raw, "entities", "enti")):
        eid = str(_pick(e, "id", default="")).strip()
        if not eid:
            raise DictionaryError(f"ente #{i}: id mancante")
        raw_acc = _pick(e, "accounts", "account", default={}) or {}
        accounts: dict[str, tuple[str, ...]] = {}
        for channel, handles in raw_acc.items():
            hs = tuple(h for h in (_handle(x) for x in ([handles] if isinstance(handles, str) else handles)) if h)
            if hs:
                accounts[str(channel).strip().lower()] = hs
        keywords = _terms(_pick(e, "keywords", "keyword", "parole_chiave"))
        if not keywords and not accounts:
            raise DictionaryError(f"ente {eid!r}: servono keyword o account per individuarlo")
        raw_stats = _pick(e, "stats", "statistiche", default={}) or {}
        if not isinstance(raw_stats, dict):
            raise DictionaryError(f"ente {eid!r}: 'statistiche' deve essere un oggetto")
        by_year: dict[int, dict[str, float | None]] = {}
        if raw_stats and all(str(k).strip().isdigit() for k in raw_stats):
            # statistiche per anno: {"2024": {...}, "2025": {...}}
            for y, vals in raw_stats.items():
                if not isinstance(vals, dict):
                    raise DictionaryError(f"ente {eid!r}: statistiche {y} non valide")
                by_year[int(y)] = _stats(eid, vals, f" ({y})")
            stats = {}
        else:
            stats = _stats(eid, raw_stats)
        name = str(_pick(e, "name", "denominazione", default="")).strip()
        if not name:
            raise DictionaryError(f"ente {eid!r}: denominazione mancante")
        entities.append(Entity(
            id=eid, name=name,
            vat=_pick(e, "vat", "partita_iva"), abi=_pick(e, "abi", "codice_abi"),
            accounts=accounts, keywords=keywords,
            category=_pick(e, "category", "classificazione"), stats=stats, stats_by_year=by_year,
        ))
    _check_unique([x.id for x in entities], "Dizionario Enti")
    return entities


def _stats(eid: str, raw: dict, where: str = "") -> dict[str, float | None]:
    out: dict[str, float | None] = {}
    for k in STAT_FIELDS:
        v = raw.get(k)
        if v is not None and (isinstance(v, bool) or not isinstance(v, (int, float))):
            raise DictionaryError(f"ente {eid!r}: statistica {k!r}{where} non numerica ({v!r})")
        if v is not None and v < 0:
            raise DictionaryError(f"ente {eid!r}: statistica {k!r}{where} negativa ({v!r})")
        out[k] = v
    return out


def topics_to_taxonomy(topics: list[Topic]) -> list[dict]:
    """Formato {id, name, keywords} di `app.metrics.themes` (stesso motore di matching)."""
    return [{"id": t.id, "name": t.name, "keywords": list(t.keywords)} for t in topics]
