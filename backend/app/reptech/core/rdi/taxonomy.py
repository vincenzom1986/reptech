"""TASSONOMIA JSON della prova RDI: lettura tollerante, gerarchia e propagazione (§4).

Il formato esatto si conosce solo il giorno della prova. Si accettano:
- una lista di oggetti;
- un oggetto con la lista sotto una chiave qualsiasi (`topics`, `tassonomia`, …);
- un oggetto `nome → attributi`;
- strutture annidate (`children`, `figli`, `specificazioni`, …), dove il genitore è il nodo che
  contiene.
I nomi dei campi si riconoscono da una lista di alias; `field_map` permette di forzarli
dall'interfaccia (ruolo → chiave del JSON) senza toccare il codice.

Regole del §4: una Specificazione con `propagazione = true` porta con sé il suo `parent_is_a`
(e così via risalendo, se anche il genitore propaga); il contrario non vale; il limite di 5 si
applica all'insieme finale, genitori compresi; nessun duplicato.
"""
from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Iterable

MAX_LABELS = 5

FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "name": ("nome", "name", "denominazione", "label", "etichetta", "nome_topic", "topic", "titolo", "title"),
    "id": ("id", "codice", "code", "topic_id", "key", "chiave"),
    "parent": ("parent_is_a", "parent", "is_a", "padre", "genitore", "macro_topic", "macrotopic",
               "parent_id", "parent_name"),
    "propagate": ("propagazione", "propagation", "propagate", "propaga"),
    "kind": ("tipo", "type", "livello", "level", "categoria", "category", "tipologia"),
    "description": ("descrizione", "description", "definizione", "definition", "note", "nota"),
    "keywords": ("keywords", "parole_chiave", "keyword", "sinonimi", "synonyms", "termini"),
    "examples": ("esempi", "examples", "esempio"),
    "children": ("children", "figli", "specificazioni", "sottotopic", "subtopics", "sotto_topic",
                 "items", "nodes", "nodi", "topics"),
}
_CONTAINER_KEYS = ("topics", "temi", "tassonomia", "taxonomy", "nodes", "nodi", "items", "voci", "topic")
_TRUE = {"true", "1", "si", "sì", "yes", "y", "vero", "x"}
_FALSE = {"false", "0", "no", "n", "falso", "", "none", "null"}


class TaxonomyError(ValueError):
    pass


def norm_key(s: Any) -> str:
    """Chiave di confronto tollerante: maiuscole, spazi, apostrofi tipografici, accenti composti."""
    t = unicodedata.normalize("NFKC", str(s if s is not None else ""))
    t = t.replace("’", "'").replace("‘", "'").replace("–", "-").replace("—", "-")
    return re.sub(r"\s+", " ", t).strip().casefold()


@dataclass(frozen=True)
class TaxNode:
    name: str                      # denominazione ESATTA, da riportare così nei CSV
    id: str | None = None
    parent: str | None = None      # nome del genitore (risolto), None per i Macro-topic
    propagate: bool = False
    kind: str | None = None
    description: str = ""
    keywords: tuple[str, ...] = ()
    examples: tuple[str, ...] = ()


@dataclass
class Taxonomy:
    nodes: list[TaxNode]
    warnings: list[str] = field(default_factory=list)
    max_labels: int = MAX_LABELS

    def __post_init__(self) -> None:
        self._by_name = {n.name: n for n in self.nodes}
        self._by_key: dict[str, str] = {}
        for n in self.nodes:
            self._by_key.setdefault(norm_key(n.name), n.name)
        for n in self.nodes:                       # gli id valgono come alias, mai sopra un nome
            if n.id:
                self._by_key.setdefault(norm_key(n.id), n.name)

    # --- interrogazione ------------------------------------------------------------------
    @property
    def names(self) -> list[str]:
        return [n.name for n in self.nodes]

    def node(self, name: str) -> TaxNode:
        return self._by_name[name]

    def resolve(self, label: Any) -> str | None:
        """Nome canonico di un'etichetta (esatta, poi tollerante, poi per id); None se ignota."""
        if label is None:
            return None
        s = str(label)
        if s in self._by_name:
            return s
        return self._by_key.get(norm_key(s))

    def required_ancestors(self, name: str) -> list[str]:
        """Genitori da aggiungere per propagazione, risalendo finché la catena propaga."""
        out: list[str] = []
        cur = self._by_name.get(name)
        while cur is not None and cur.propagate and cur.parent and cur.parent not in out:
            out.append(cur.parent)
            cur = self._by_name.get(cur.parent)
        return out

    def children_of(self, name: str) -> list[str]:
        return [n.name for n in self.nodes if n.parent == name]

    def depth(self, name: str) -> int:
        d, cur, seen = 0, self._by_name.get(name), set()
        while cur is not None and cur.parent and cur.name not in seen:
            seen.add(cur.name)
            d += 1
            cur = self._by_name.get(cur.parent)
        return d

    # --- regole del §4 -------------------------------------------------------------------
    def close(self, labels: Iterable[str]) -> list[str]:
        """Aggiunge i genitori obbligatori, senza duplicati, in ordine di tassonomia."""
        chosen = set()
        for lab in labels:
            name = self.resolve(lab)
            if name:
                chosen.add(name)
                chosen.update(self.required_ancestors(name))
        return [n for n in self.names if n in chosen]

    def finalize(self, candidates: dict[str, float] | Iterable[str]) -> list[str]:
        """Insieme finale di topic: risolve, propaga, toglie duplicati, rispetta il limite.

        `candidates` è un dict etichetta → punteggio (più alto = più sicuro) o una sequenza già
        ordinata per priorità. Si aggiunge un candidato alla volta insieme ai genitori che porta
        con sé; se il gruppo sfora il limite si scarta l'intero candidato (mai un figlio senza il
        genitore obbligatorio).
        """
        if isinstance(candidates, dict):
            ordered = [k for k, _ in sorted(candidates.items(), key=lambda kv: (-kv[1], str(kv[0])))]
        else:
            ordered = list(candidates)
        chosen: list[str] = []
        for lab in ordered:
            name = self.resolve(lab)
            if not name or name in chosen:
                continue
            group = [name] + [a for a in self.required_ancestors(name) if a not in chosen]
            if len(chosen) + len(group) <= self.max_labels:
                chosen.extend(group)
        order = {n: i for i, n in enumerate(self.names)}
        return sorted(chosen, key=order.__getitem__)

    def violations(self, labels: list[str]) -> list[str]:
        """Problemi di un insieme già finale (per il validatore): ignote, duplicati, limite, propagazione."""
        out = []
        for lab in labels:
            if lab not in self._by_name:
                out.append(f"etichetta non presente nella tassonomia: {lab!r}")
        if len(set(labels)) != len(labels):
            out.append("etichette duplicate")
        if len(labels) > self.max_labels:
            out.append(f"{len(labels)} etichette (massimo {self.max_labels})")
        present = set(labels)
        for lab in labels:
            for anc in self.required_ancestors(lab) if lab in self._by_name else []:
                if anc not in present:
                    out.append(f"{lab!r} richiede anche {anc!r} (propagazione)")
        return out

    def summary(self) -> dict:
        macros = [n for n in self.nodes if not n.parent]
        return {
            "topic": len(self.nodes),
            "macro_topic": len(macros),
            "specificazioni": len(self.nodes) - len(macros),
            "con_propagazione": sum(1 for n in self.nodes if n.propagate),
            "con_keyword": sum(1 for n in self.nodes if n.keywords),
            "profondita_max": max((self.depth(n.name) for n in self.nodes), default=0),
            "avvisi": list(self.warnings),
        }


# --- lettura ---------------------------------------------------------------------------------

def _as_bool(v: Any, where: str, warnings: list[str]) -> bool:
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return bool(v)
    s = norm_key(v)
    if s in _TRUE:
        return True
    if s in _FALSE:
        return False
    warnings.append(f"{where}: valore di propagazione non riconosciuto {v!r}, considerato false")
    return False


def _terms(v: Any) -> tuple[str, ...]:
    if v is None:
        return ()
    if isinstance(v, str):
        v = [p for p in re.split(r"[|;,\n]", v)]
    out: list[str] = []
    for x in v if isinstance(v, (list, tuple)) else [v]:
        s = " ".join(str(x).split())
        if s and s not in out:
            out.append(s)
    return tuple(out)


def _find_key(obj: dict, role: str, field_map: dict[str, str]) -> str | None:
    if role in field_map:
        return field_map[role] if field_map[role] in obj else None
    keys = {norm_key(k): k for k in obj}
    for alias in FIELD_ALIASES[role]:
        if alias in keys:
            return keys[alias]
    return None


def _pick(obj: dict, role: str, field_map: dict[str, str]) -> Any:
    k = _find_key(obj, role, field_map)
    return obj.get(k) if k is not None else None


def _top_list(raw: Any) -> tuple[list, str | None]:
    """(elementi, chiave da cui vengono) — gestisce lista, contenitore e mappa nome→attributi."""
    if isinstance(raw, list):
        return raw, None
    if not isinstance(raw, dict):
        raise TaxonomyError("tassonomia: attesa una lista o un oggetto JSON")
    keys = {norm_key(k): k for k in raw}
    for c in _CONTAINER_KEYS:
        if c in keys and isinstance(raw[keys[c]], (list, dict)):
            inner = raw[keys[c]]
            return (inner, keys[c]) if isinstance(inner, list) else _top_list(inner)
    lists = [k for k, v in raw.items() if isinstance(v, list) and v and all(isinstance(x, dict) for x in v)]
    if len(lists) == 1:
        return raw[lists[0]], lists[0]
    if raw and all(isinstance(v, dict) for v in raw.values()):     # {"Nome": {...}, ...}
        return [{"__name__": k, **v} for k, v in raw.items()], None
    if raw and all(isinstance(v, list) for v in raw.values()):     # {"Macro": ["Spec", ...]}
        return [{"__name__": k, "__children__": v} for k, v in raw.items()], None
    raise TaxonomyError("tassonomia: struttura non riconosciuta (nessuna lista di topic trovata)")


def parse_taxonomy(raw: Any, field_map: dict[str, str] | None = None) -> Taxonomy:
    """Costruisce la Taxonomy da un JSON già decodificato."""
    fm = dict(field_map or {})
    warnings: list[str] = []
    items, _ = _top_list(raw)
    flat: list[dict] = []

    def walk(entries: list, parent_name: str | None, path: str) -> None:
        for i, e in enumerate(entries):
            where = f"{path}[{i}]"
            if isinstance(e, str):                                   # foglia scritta come stringa
                flat.append({"name": e.strip(), "parent_hint": parent_name, "where": where, "raw": {}})
                continue
            if not isinstance(e, dict):
                raise TaxonomyError(f"{where}: elemento non valido ({type(e).__name__})")
            name = e.get("__name__") if "__name__" in e else _pick(e, "name", fm)
            if name is None or not str(name).strip():
                raise TaxonomyError(f"{where}: denominazione del topic mancante "
                                    f"(campi visti: {sorted(k for k in e if not k.startswith('__'))})")
            name = " ".join(str(name).split())
            flat.append({"name": name, "parent_hint": parent_name, "where": where, "raw": e})
            kids = e.get("__children__")
            if kids is None:
                ck = _find_key(e, "children", fm)
                kids = e.get(ck) if ck and isinstance(e.get(ck), list) else None
            if kids:
                walk(kids, name, f"{where}.{name}")

    walk(items, None, "tassonomia")
    if not flat:
        raise TaxonomyError("tassonomia vuota")

    seen: dict[str, str] = {}
    for f in flat:
        k = norm_key(f["name"])
        if k in seen:
            raise TaxonomyError(f"topic duplicato: {f['name']!r} ({f['where']} e {seen[k]})")
        seen[k] = f["where"]
        if "|" in f["name"]:
            warnings.append(f"il topic {f['name']!r} contiene '|', che nel CSV separa i topic")

    by_key = {norm_key(f["name"]): f["name"] for f in flat}
    by_id = {}
    for f in flat:
        rid = _pick(f["raw"], "id", fm) if f["raw"] else None
        f["id"] = None if rid is None or str(rid).strip() == "" else str(rid).strip()
        if f["id"]:
            by_id[norm_key(f["id"])] = f["name"]

    nodes: list[TaxNode] = []
    implicit: list[str] = []
    for f in flat:
        e, where = f["raw"], f["where"]
        raw_parent = _pick(e, "parent", fm) if e else None
        if isinstance(raw_parent, dict):
            raw_parent = _pick(raw_parent, "name", fm) or _pick(raw_parent, "id", fm)
        if isinstance(raw_parent, list):
            if len(raw_parent) > 1:
                warnings.append(f"{f['name']!r}: più genitori {raw_parent}, uso il primo")
            raw_parent = raw_parent[0] if raw_parent else None
        parent = None
        if raw_parent is not None and str(raw_parent).strip() not in ("", "null", "None"):
            k = norm_key(raw_parent)
            parent = by_key.get(k) or by_id.get(k)
            if parent is None:
                parent = " ".join(str(raw_parent).split())
                if norm_key(parent) not in {norm_key(x) for x in implicit}:
                    implicit.append(parent)
        elif f["parent_hint"]:
            parent = f["parent_hint"]
        if parent == f["name"]:
            warnings.append(f"{f['name']!r}: genitore uguale a sé stesso, ignorato")
            parent = None
        prop_raw = _pick(e, "propagate", fm) if e else None
        if prop_raw is None:
            propagate = False
            if parent:
                warnings.append(f"{f['name']!r}: campo propagazione assente, considerato false")
        else:
            propagate = _as_bool(prop_raw, f["name"], warnings)
        if propagate and not parent:
            propagate = False                                   # un Macro-topic non propaga a nulla
        kind = _pick(e, "kind", fm) if e else None
        nodes.append(TaxNode(
            name=f["name"], id=f["id"], parent=parent, propagate=propagate,
            kind=str(kind).strip() if kind is not None else None,
            description=str(_pick(e, "description", fm) or "").strip() if e else "",
            keywords=_terms(_pick(e, "keywords", fm)) if e else (),
            examples=_terms(_pick(e, "examples", fm)) if e else (),
        ))
    for p in implicit:
        warnings.append(f"genitore {p!r} citato ma non elencato: aggiunto come Macro-topic")
        nodes.append(TaxNode(name=p))

    tax = Taxonomy(nodes, warnings)
    for n in tax.nodes:                                        # cicli nella gerarchia
        seen_names, cur = set(), n
        while cur is not None and cur.parent:
            if cur.name in seen_names:
                raise TaxonomyError(f"ciclo nella gerarchia che passa per {n.name!r}")
            seen_names.add(cur.name)
            cur = tax._by_name.get(cur.parent)
    return tax


def load_taxonomy(data: str | bytes, field_map: dict[str, str] | None = None) -> Taxonomy:
    """Da testo o byte JSON (UTF-8, anche con BOM)."""
    if isinstance(data, bytes):
        data = data.decode("utf-8-sig")
    try:
        raw = json.loads(data.lstrip("﻿"))
    except json.JSONDecodeError as exc:
        raise TaxonomyError(f"tassonomia: JSON non valido ({exc})") from exc
    return parse_taxonomy(raw, field_map)
