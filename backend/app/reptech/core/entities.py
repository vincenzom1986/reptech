"""Riconoscimento degli enti vigilati nei testi e mascheramento.

- esplicita: l'utente si rivolge all'account dell'ente (`@handle` del Dizionario Enti);
- implicita: l'ente è solo nominato (denominazione, keyword o handle senza @)
  (RF-SOCIAL-OBB-003).

Un'unica regex con alternative ordinate per lunghezza decrescente: a parità di posizione vince
il termine più lungo ("Banca XYZ Vita" non viene letto come "Banca XYZ"), e da una posizione
più a sinistra vince l'esplicita ("@bancaxyz" prima di "bancaxyz"). Confini di parola con
lookaround, come `app.metrics.themes._compile_matchers`.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from app.reptech.core.dictionaries import Entity

_LEGAL_SUFFIX = r"(?:s\.?\s?c\.?\s?p\.?\s?a\.?|s\.?\s?p\.?\s?a\.?|società\s+cooperativa)"
_SUFFIX_RE = re.compile(r"[\s,]+" + _LEGAL_SUFFIX + r"\s*$", re.IGNORECASE)
_WS = re.compile(r"\s+")

TARGET, OTHER, ANY = "[ENTE_TARGET]", "[ENTE_ALTRO]", "[ENTE]"


def _norm(s: str) -> str:
    s = _WS.sub(" ", s.strip().lower())
    return _SUFFIX_RE.sub("", s).strip()


@dataclass(frozen=True)
class Span:
    start: int
    end: int
    kind: str          # "explicit" | "implicit"


@dataclass(frozen=True)
class EntityHit:
    entity_id: str
    kind: str          # "explicit" se almeno una menzione esplicita
    spans: tuple[Span, ...]


class EntityMatcher:
    def __init__(self, entities: list[Entity]):
        self._explicit: dict[str, str] = {}   # handle → entity_id
        self._implicit: dict[str, str] = {}   # termine normalizzato → entity_id
        self.ambiguous_terms: set[str] = set()
        for e in entities:
            for handles in e.accounts.values():
                for h in handles:
                    self._add(self._explicit, h, e.id)
                    self._add(self._implicit, h, e.id)
            for term in (e.name, *e.keywords):
                t = _norm(term)
                if t:
                    self._add(self._implicit, t, e.id)
        alts = [(len(h) + 1, "@" + re.escape(h), "e") for h in self._explicit]
        alts += [(len(t), r"\s+".join(re.escape(w) for w in t.split(" ")) + r"(?:[\s,]+" + _LEGAL_SUFFIX + r")?", "i")
                 for t in self._implicit]
        alts.sort(key=lambda a: -a[0])
        self._pattern = re.compile(
            r"(?<![\w@])(?:" + "|".join(a[1] for a in alts) + r")(?!\w)(?!\.\w)",
            re.IGNORECASE | re.UNICODE) if alts else None

    def _add(self, table: dict, key: str, eid: str) -> None:
        prev = table.get(key)
        if prev is not None and prev != eid:
            self.ambiguous_terms.add(key)   # stesso termine per due enti: vince il primo nel dizionario
            return
        table[key] = eid

    def _spans(self, text: str) -> list[tuple[str, Span]]:
        if not self._pattern or not text:
            return []
        out = []
        for m in self._pattern.finditer(text):
            s = m.group(0)
            if s.startswith("@"):
                eid = self._explicit.get(s[1:].lower())
                kind = "explicit"
            else:
                eid = self._implicit.get(_norm(s))
                kind = "implicit"
            if eid is not None:
                out.append((eid, Span(m.start(), m.end(), kind)))
        return out

    def match(self, text: str) -> list[EntityHit]:
        by_entity: dict[str, list[Span]] = {}
        for eid, span in self._spans(text):
            by_entity.setdefault(eid, []).append(span)
        return [EntityHit(eid, "explicit" if any(s.kind == "explicit" for s in spans) else "implicit",
                          tuple(spans))
                for eid, spans in by_entity.items()]   # dict preserva l'ordine di prima comparsa

    def _replace(self, text: str, repl) -> str:
        out, last = [], 0
        for eid, span in self._spans(text):
            out.append(text[last:span.start])
            out.append(repl(eid, span))
            last = span.end
        out.append(text[last:])
        return "".join(out)

    def mask(self, text: str, target_id: str | None) -> str:
        """Sostituisce ogni menzione di ente: target → [ENTE_TARGET], altri → [ENTE_ALTRO];
        senza target tutti → [ENTE]. Le esplicite conservano la "@" (segnale di rivolgersi all'ente)."""
        def repl(eid: str, span: Span) -> str:
            tag = ANY if target_id is None else (TARGET if eid == target_id else OTHER)
            return ("@" if span.kind == "explicit" else "") + tag
        return self._replace(text, repl)

    def substitute(self, text: str, target_id: str, replacement_name: str) -> str:
        """Sostituisce solo l'ente target con un altro nome (bias test, RF-IA-MON-OBB-003)."""
        handle = re.sub(r"\W+", "", replacement_name).lower()

        def repl(eid: str, span: Span) -> str:
            if eid != target_id:
                return text[span.start:span.end]
            return "@" + handle if span.kind == "explicit" else replacement_name
        return self._replace(text, repl)


def target_of(hits: list[EntityHit]) -> EntityHit | None:
    """Ente target di un testo: la prima menzione esplicita, altrimenti la prima implicita."""
    for h in hits:
        if h.kind == "explicit":
            return h
    return hits[0] if hits else None
