"""Revisione umana dei casi incerti (Classificazione testi, passi 3 e 4).

Le decisioni stanno in `rdi_correction` e non toccano mai gli output del modello (`rdi_run.predictions`):
CSV, controlli §7, metodologia e zip della versione «con correzioni» si rigenerano al volo applicandole;
la versione «solo modello» rigenera gli stessi file senza decisioni. I giri eseguiti prima di questa
funzione (senza `review`) restano scaricabili così com'erano.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import RdiCorrection, RdiRun
from app.reptech.core.rdi.dataset import SENTIMENT_LABELS, normalize_sentiment
from app.reptech.core.rdi.taxonomy import MAX_LABELS, Taxonomy, load_taxonomy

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


# --- decisioni ----------------------------------------------------------------------------------

def _now() -> datetime:
    return datetime.now(timezone.utc)


def _tm_names(pred: dict) -> dict[str, str]:
    return {str(int(t[0])): t[1] for t in pred.get("tm_topics", [])}


def _check_open(run: RdiRun, task: str) -> None:
    if not has_review(run):
        raise ReviewConflict(OLD_RUN)
    if run.status != "done":
        raise ReviewConflict("La revisione è possibile solo su un giro completato")
    if task not in TASKS:
        raise ReviewError(f"Task sconosciuto: {task}")


def save_decision(db: Session, run: RdiRun, task: str, post_id: str, value, note: str | None,
                  decided_by: str | None) -> RdiCorrection:
    """Salva (o sostituisce) la decisione su un post del test. «Confermato» lo stabilisce il server:
    valore normalizzato uguale all'output del modello."""
    _check_open(run, task)
    pred = run.predictions
    try:
        idx = pred["ids"].index(post_id)
    except ValueError:
        raise ReviewError(f"Post «{post_id}» non presente nel file di test") from None
    tax = load_taxonomy(run.taxonomy_data) if task == "topic" else None
    v = normalize_value(task, value, tax=tax, tm_ids={int(t[0]) for t in pred.get("tm_topics", [])})
    model = model_value(pred, task, idx)
    confirmed = (set(v) == set(model)) if task == "topic" else v == model
    clean_note = (note or "").strip()[:1000] or None
    for _ in range(2):                                 # due persone sullo stesso caso: vince l'ultima
        row = db.query(RdiCorrection).filter_by(run_id=run.id, task=task, post_id=post_id).first()
        if row is None:
            row = RdiCorrection(run_id=run.id, task=task, post_id=post_id)
            db.add(row)
        row.value, row.confirmed_model, row.note = v, confirmed, clean_note
        row.decided_by, row.created_at = decided_by, _now()
        try:
            db.commit()
            return row
        except IntegrityError:
            db.rollback()
    raise ReviewConflict("Decisione salvata nello stesso momento da un'altra persona: riprova")


def delete_decision(db: Session, run: RdiRun, task: str, post_id: str) -> bool:
    _check_open(run, task)
    n = db.query(RdiCorrection).filter_by(run_id=run.id, task=task, post_id=post_id).delete()
    db.commit()
    return bool(n)


def _rows(db: Session, run: RdiRun) -> list[RdiCorrection]:
    return (db.query(RdiCorrection).filter(RdiCorrection.run_id == run.id)
            .order_by(RdiCorrection.created_at, RdiCorrection.id).all())


def counts(db: Session, run: RdiRun) -> dict:
    tasks = (run.review or {}).get("tasks", {})
    out = {t: {"cases": len(tasks.get(t, {}).get("cases", [])), "reviewed": 0, "corrected": 0} for t in TASKS}
    for r in _rows(db, run):
        if r.task in out:
            out[r.task]["reviewed"] += 1
            out[r.task]["corrected"] += 0 if r.confirmed_model else 1
    return out


def options(run: RdiRun, task: str) -> list[dict]:
    if task == "sentiment":
        return [{"value": s, "label": s} for s in SENTIMENT_ORDER]
    if task == "topic":
        tax = load_taxonomy(run.taxonomy_data)
        return [{"value": n.name, "label": n.name, "parent": n.parent, "propagate": bool(n.propagate)}
                for n in tax.nodes]
    pred = run.predictions or {}
    names = _tm_names(pred)
    return ([{"value": int(t[0]), "label": fmt_value("topic_modeling", int(t[0]), names)}
             for t in pred.get("tm_topics", [])] + [{"value": -1, "label": "-1 · outlier"}])


def _decision_out(r: RdiCorrection | None) -> dict | None:
    if r is None:
        return None
    return {"value": r.value, "confirmed_model": r.confirmed_model, "note": r.note, "decided_by": r.decided_by,
            "created_at": r.created_at.isoformat() if r.created_at else None}


def review_payload(db: Session, run: RdiRun, task: str) -> dict:
    """Casi incerti di un task con la decisione già presa (se c'è), opzioni e contatori."""
    if task not in TASKS:
        raise ReviewError(f"Task sconosciuto: {task}")
    base = {"task": task, "label": TASK_LABEL[task]}
    if not has_review(run):
        return {**base, "available": False, "message": OLD_RUN, "criterion": "", "found": 0, "cases": [],
                "options": [], "counts": counts(db, run), "rationale": None}
    t = run.review["tasks"].get(task, {"criterion": "", "found": 0, "cases": []})
    by_post = {r.post_id: r for r in _rows(db, run) if r.task == task}
    return {**base, "available": True, "message": t.get("error"), "criterion": t["criterion"], "found": t["found"],
            "cases": [{**c, "decision": _decision_out(by_post.get(c["post_id"]))} for c in t["cases"]],
            "options": options(run, task), "counts": counts(db, run),
            "rationale": run.review.get("rationale")}


def corrections_log(db: Session, run: RdiRun) -> list[dict]:
    """Solo le correzioni vere (le conferme contano come «rivisti» ma non sono correzioni)."""
    if not has_review(run):
        return []
    pred = run.predictions
    pos = {pid: i for i, pid in enumerate(pred["ids"])}
    names = _tm_names(pred)
    texts = {(t, c["post_id"]): c["text"] for t, v in run.review["tasks"].items() for c in v.get("cases", [])}
    out = []
    for r in _rows(db, run):
        if r.confirmed_model or r.post_id not in pos or r.task not in TASKS:
            continue
        model = model_value(pred, r.task, pos[r.post_id])
        out.append({"task": r.task, "task_label": TASK_LABEL[r.task], "post_id": r.post_id,
                    "text": texts.get((r.task, r.post_id), ""), "model": model, "value": r.value,
                    "model_label": fmt_value(r.task, model, names), "value_label": fmt_value(r.task, r.value, names),
                    "note": r.note, "decided_by": r.decided_by,
                    "created_at": r.created_at.isoformat() if r.created_at else None})
    return out
