"""Coppie contenuto + ente: l'unità di valutazione quando un contenuto nomina più enti.

- D1: i campi di valutazione (`EVAL_FIELDS`) stanno sulla riga `mention_entity`, una per coppia.
- D2: `mention_enrichment` ne conserva una copia per l'ente principale (`target_entity`), così
  confronto tra modelli, campione di riferimento, export grezzo e registro restano invariati;
  `copy_eval` è la copia fra le due righe.
- D8: volumi, popolarità e utenti si contano per contenuto, una volta sola (`distinct_contents`);
  giudizi, argomenti, tono e interlocuzioni per coppia (`row_key`).
"""
from collections.abc import Iterable
from typing import Any

# campi di valutazione, con lo stesso nome e tipo su mention_enrichment e mention_entity
EVAL_FIELDS: tuple[str, ...] = (
    "sentiment_class",
    "sentiment_score",
    "sentiment_score_method",
    "sentiment_rationale",
    "sentiment_refined_from",
    "is_interlocution",
    "topic_primary",
    "topics",
    "topic_evidence",
    "tone",
    "tone_confidence",
    "tone_evidence",
    "tone_source",
    "model_versions",
    "classified_at",
)


def copy_eval(src: Any, dst: Any) -> None:
    """Copia su `dst` tutti i campi di valutazione di `src`, anche quelli vuoti, e nessun altro."""
    for f in EVAL_FIELDS:
        setattr(dst, f, getattr(src, f))


def row_key(r: Any) -> tuple[Any, Any]:
    """Chiave di una riga di lettura per coppia: (id del contenuto, ente)."""
    return (r.id, r.target_entity)


def distinct_contents(rows: Iterable[Any]) -> list[Any]:
    """Una riga per contenuto (D8): quella dell'ente principale (`is_primary`) se c'è, altrimenti la
    prima incontrata. L'ordine segue la prima comparsa di ogni id."""
    scelte: dict[Any, Any] = {}
    for r in rows:
        attuale = scelte.get(r.id)
        if attuale is None or (r.is_primary and not attuale.is_primary):
            scelte[r.id] = r
    return list(scelte.values())
