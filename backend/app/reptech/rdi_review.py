"""Revisione umana dei casi incerti (Classificazione testi, passi 3 e 4).

Le decisioni stanno in `rdi_correction` e non toccano mai gli output del modello (`rdi_run.predictions`):
CSV, controlli §7, metodologia e zip della versione «con correzioni» si rigenerano al volo applicandole;
la versione «solo modello» rigenera gli stessi file senza decisioni. I giri eseguiti prima di questa
funzione (senza `review`) restano scaricabili così com'erano.
"""
from __future__ import annotations

from app.models import RdiRun
from app.reptech.core.rdi.dataset import SENTIMENT_LABELS, normalize_sentiment
from app.reptech.core.rdi.taxonomy import MAX_LABELS, Taxonomy

TASKS = ("sentiment", "topic", "topic_modeling")
TASK_LABEL = {"sentiment": "Task 1 — sentiment", "topic": "Task 2 — topic analysis",
              "topic_modeling": "Task 3 — topic modeling"}
VERSIONS = ("corrected", "model")
SENTIMENT_ORDER = ("negativo", "neutro", "positivo")      # tasti 1 / 2 / 3
OLD_RUN = ("Questo giro è stato eseguito prima della revisione dei casi incerti: rilancialo per poter rivedere "
           "i casi e scegliere la versione da consegnare.")


class ReviewError(ValueError):
    """Valore o richiesta non validi (422)."""
    status = 422


class ReviewConflict(ReviewError):
    """Lo stato del giro non lo consente (409)."""
    status = 409


def has_review(run: RdiRun) -> bool:
    return bool(run.review) and bool(run.predictions)


def model_value(pred: dict, task: str, idx: int):
    if task == "sentiment":
        return pred["sentiment"][idx]
    if task == "topic":
        return list(pred["topic"][idx])
    return int(pred["tm_assign"][idx])


def normalize_value(task: str, value, *, tax: Taxonomy | None, tm_ids: set[int]):
    """Valore della decisione in forma canonica, o ReviewError con il motivo leggibile."""
    if task == "sentiment":
        v = normalize_sentiment(value) if isinstance(value, str) else None
        if v not in SENTIMENT_LABELS:
            raise ReviewError("Sentiment non valido: usa positivo, negativo o neutro")
        return v
    if task == "topic":
        if not isinstance(value, list) or not all(isinstance(x, str) for x in value):
            raise ReviewError("Topic: attesa una lista di nomi della tassonomia")
        names: list[str] = []
        for x in value:
            n = tax.resolve(x)
            if n is None:
                raise ReviewError(f"Topic «{x}» non presente nella tassonomia")
            if n not in names:
                names.append(n)
        if len(names) > MAX_LABELS:
            raise ReviewError(f"Al più {MAX_LABELS} topic per post")
        closed = tax.close(names)
        if len(closed) > MAX_LABELS:
            extra = ", ".join(n for n in closed if n not in names)
            raise ReviewError(f"Con i topic padre obbligatori ({extra}) si superano i {MAX_LABELS} topic per post")
        return closed
    if task == "topic_modeling":
        if isinstance(value, bool) or not isinstance(value, int):
            raise ReviewError("Topic modeling: atteso l'id di un topic oppure -1 (outlier)")
        if value != -1 and value not in tm_ids:
            raise ReviewError(f"Topic {value} non presente fra quelli trovati nel giro")
        return int(value)
    raise ReviewError(f"Task sconosciuto: {task}")


def apply_corrections(pred: dict, decisions: dict[tuple[str, str], object]) -> tuple[list, list, list]:
    """Copie degli output con le decisioni applicate; i post che non esistono si ignorano."""
    pos = {pid: i for i, pid in enumerate(pred["ids"])}
    sent = list(pred["sentiment"])
    top = [list(t) for t in pred["topic"]]
    tm = [int(a) for a in pred["tm_assign"]]
    target = {"sentiment": sent, "topic": top, "topic_modeling": tm}
    for (task, pid), v in decisions.items():
        i = pos.get(pid)
        if i is not None and task in target:
            target[task][i] = list(v) if task == "topic" else v
    return sent, top, tm


def fmt_value(task: str, v, names: dict[str, str]) -> str:
    """Valore leggibile (registro, metodologia). `names` = id del topic (stringa) → nome."""
    if task == "topic":
        return " | ".join(v) if v else "nessun topic"
    if task == "topic_modeling":
        return "-1 · outlier" if int(v) == -1 else f"{int(v)} · {names.get(str(int(v)), '')}".rstrip(" ·")
    return str(v)
