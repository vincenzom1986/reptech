"""Revisione umana dei casi incerti (Classificazione testi, passi 3 e 4).

Le decisioni stanno in `rdi_correction` e non toccano mai gli output del modello (`rdi_run.predictions`):
CSV, controlli §7, metodologia e zip della versione «con correzioni» si rigenerano al volo applicandole;
la versione «solo modello» rigenera gli stessi file senza decisioni. I giri eseguiti prima di questa
funzione (senza `review`) restano scaricabili così com'erano.
"""
from __future__ import annotations

import io
import json
import logging
import tempfile
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import RdiCorrection, RdiRun
from app.reptech.core.rdi.dataset import SENTIMENT_LABELS, normalize_sentiment
from app.reptech.core.rdi.taxonomy import MAX_LABELS, Taxonomy, load_taxonomy

log = logging.getLogger(__name__)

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
    """Copie degli output con le decisioni applicate; i post che non esistono si ignorano.
    Un id ripetuto nel test riceve la correzione su tutte le sue righe (la decisione è per id)."""
    rows: dict[str, list[int]] = {}
    for i, pid in enumerate(pred["ids"]):
        rows.setdefault(pid, []).append(i)
    sent = list(pred["sentiment"])
    top = [list(t) for t in pred["topic"]]
    tm = [int(a) for a in pred["tm_assign"]]
    target = {"sentiment": sent, "topic": top, "topic_modeling": tm}
    for (task, pid), v in decisions.items():
        if task not in target:
            continue
        for i in rows.get(pid, []):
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


ANY = object()                     # «qualunque»: chi chiama non dice quale decisione vedeva, nessun controllo


def _stamp(r: RdiCorrection | None) -> str | None:
    """Istante della decisione, uguale con o senza fuso (SQLite lo perde): identifica la versione vista a schermo."""
    if r is None or r.created_at is None:
        return None
    d = r.created_at
    return (d.astimezone(timezone.utc) if d.tzinfo else d.replace(tzinfo=timezone.utc)).isoformat()


def _check_seen(row: RdiCorrection | None, seen, user: str | None, names: dict[str, str]) -> None:
    """Rifiuta la scrittura se nel frattempo un'altra persona ha deciso (o tolto la decisione) su questo caso.
    Le proprie decisioni si possono sempre cambiare, anche da un'altra scheda del browser."""
    if seen is ANY or _stamp(row) == seen:
        return
    if row is None:
        raise ReviewConflict("Un'altra persona ha appena ripristinato il modello su questo caso: riguardalo e riprova")
    if user is not None and row.decided_by == user:
        return
    raise ReviewConflict(f"Già deciso da {row.decided_by or 'un altro utente'} "
                         f"({fmt_value(row.task, row.value, names)}): la sua decisione è rimasta. "
                         "Se vuoi cambiarla, riguardala e decidi di nuovo")


def save_decision(db: Session, run: RdiRun, task: str, post_id: str, value, note: str | None,
                  decided_by: str | None, seen=ANY) -> RdiCorrection:
    """Salva (o sostituisce) la decisione su un post del test. «Confermato» lo stabilisce il server:
    valore normalizzato uguale all'output del modello. Scrive senza confermare la transazione: il commit
    spetta al chiamante (l'API lo fa insieme all'evento di audit, così una decisione non resta senza traccia).
    `seen` = istante della decisione che la persona vedeva (None = nessuna): se è cambiata, ReviewConflict."""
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
    for _ in range(2):                                 # al secondo tentativo la riga dell'altra persona si vede
        row = (db.query(RdiCorrection).filter_by(run_id=run.id, task=task, post_id=post_id)
               .populate_existing().with_for_update().first())
        _check_seen(row, seen, decided_by, _tm_names(pred))
        try:
            with db.begin_nested():                    # savepoint: un conflitto annulla solo questa scrittura
                if row is None:
                    row = RdiCorrection(run_id=run.id, task=task, post_id=post_id)
                    db.add(row)
                row.value, row.confirmed_model, row.note = v, confirmed, clean_note
                row.decided_by, row.created_at = decided_by, _now()
                db.flush()
        except IntegrityError:
            continue
        return row
    raise ReviewConflict("Decisione salvata nello stesso momento da un'altra persona: riprova")


def delete_decision(db: Session, run: RdiRun, task: str, post_id: str, user: str | None = None, seen=ANY) -> bool:
    """Toglie la decisione (ripristino). Come `save_decision`, il commit spetta al chiamante."""
    _check_open(run, task)
    if seen is not ANY:
        row = (db.query(RdiCorrection).filter_by(run_id=run.id, task=task, post_id=post_id)
               .populate_existing().with_for_update().first())
        if row is not None:
            _check_seen(row, seen, user, _tm_names(run.predictions))
    n = db.query(RdiCorrection).filter_by(run_id=run.id, task=task, post_id=post_id).delete()
    db.flush()
    return bool(n)


def _rows(db: Session, run: RdiRun) -> list[RdiCorrection]:
    return (db.query(RdiCorrection).filter(RdiCorrection.run_id == run.id)
            .order_by(RdiCorrection.created_at, RdiCorrection.id).all())


def counts(db: Session, run: RdiRun, rows: list[RdiCorrection] | None = None) -> dict:
    tasks = (run.review or {}).get("tasks", {})
    out = {t: {"cases": len(tasks.get(t, {}).get("cases", [])), "reviewed": 0, "corrected": 0} for t in TASKS}
    for r in _rows(db, run) if rows is None else rows:
        if r.task in out:
            out[r.task]["reviewed"] += 1
            out[r.task]["corrected"] += 0 if r.confirmed_model else 1
    return out


# --- priorità e divisione dei casi ---------------------------------------------------------------

def is_priority(task: str, case: dict) -> bool:
    """Casi da rivedere per primi. Nella topic analysis, quando i due motori hanno risposto e concordano, il caso
    resta consultabile ma non è prioritario: sul set di prova i disaccordi contengono quasi tutti gli errori
    intercettabili, mentre i «senza topic» concordi non ne contengono. Senza risposta dell'LLM manca la seconda
    opinione e il caso resta prioritario."""
    if task != "topic" or case.get("disagreement"):
        return True
    return (case.get("evidence") or {}).get("llm_topics") is None


def _queue(run: RdiRun, task: str) -> list[str]:
    """Id dei casi prioritari di un task, dal più incerto, senza ripetizioni."""
    cases = (run.review or {}).get("tasks", {}).get(task, {}).get("cases", [])
    return list(dict.fromkeys(c["post_id"] for c in cases if is_priority(task, c)))


def priority_counts(run: RdiRun, rows: list[RdiCorrection]) -> dict:
    done = {(r.task, r.post_id) for r in rows}
    out = {}
    for t in TASKS:
        q = _queue(run, t)
        out[t] = {"cases": len(q), "reviewed": sum((t, p) in done for p in q)}
    return out


def check_assignee(run: RdiRun, task: str, post_id: str, user: str | None) -> None:
    """Un caso, un solo revisore: se è assegnato a un'altra persona non si può decidere né ripristinare.
    I casi senza assegnatario (motori concordi, o nessuna divisione) restano aperti a tutti."""
    split = (run.review or {}).get("assignments") or {}
    who = split.get("tasks", {}).get(task, {}).get(post_id)
    if who is not None and who != user:
        raise ReviewConflict(f"Caso assegnato a {who}: può deciderlo solo quella persona. "
                             "Per passarlo ad altri, cambia la divisione dei casi")


def assign_cases(db: Session, run: RdiRun, people: list[str], only: tuple[str, ...] = TASKS) -> dict[str, int]:
    """Divide fra `people` (email) i casi prioritari ancora da decidere, a giro dal più incerto: quantità uguali
    (al più un caso di differenza in tutto) e stessa difficoltà. Rifarla a revisione iniziata ridistribuisce solo
    ciò che resta; i casi già decisi restano a chi li ha decisi, se è ancora fra i revisori. Lista vuota = toglie la divisione. `only` = task da dividere; i casi degli altri restano aperti a tutti. Il commit spetta al chiamante."""
    _check_open(run, TASKS[0])
    people = list(dict.fromkeys(people))
    done = {(r.task, r.post_id): r.decided_by for r in _rows(db, run)}
    tasks: dict[str, dict[str, str]] = {}
    load = dict.fromkeys(people, 0)
    k = 0
    for t in (x for x in TASKS if people and x in only):
        tasks[t] = {p: who for (task, p), who in done.items() if task == t and who in people}
        for pid in _queue(run, t):
            if (t, pid) in done:
                continue
            who = people[k % len(people)]
            k += 1
            tasks[t][pid] = who
            load[who] += 1
    # dizionario nuovo: SQLAlchemy non vede le modifiche interne a una colonna JSON
    run.review = {**run.review, "assignments": {"people": people, "tasks": tasks} if people else None}
    db.flush()
    return load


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
            "created_at": _stamp(r)}


def empty_reason(run: RdiRun, task: str) -> str | None:
    """Perché la lista è vuota, in parole semplici (None: basta il criterio)."""
    if task != "topic_modeling":
        return None
    tm = (run.predictions or {}).get("tm_assign") or []
    if not tm or any(int(a) == -1 for a in tm):
        return None
    return ("Il metodo scelto in questo giro mette ogni post in un gruppo, quindi non ci sono post rimasti fuori, e "
            "nessuno è stato segnalato come poco rappresentativo. Non è un errore: puoi passare agli altri task.")


def review_payload(db: Session, run: RdiRun, task: str) -> dict:
    """Casi incerti di un task con la decisione già presa (se c'è), opzioni e contatori."""
    if task not in TASKS:
        raise ReviewError(f"Task sconosciuto: {task}")
    base = {"task": task, "label": TASK_LABEL[task]}
    if not has_review(run):
        return {**base, "available": False, "message": OLD_RUN, "criterion": "", "found": 0, "cases": [],
                "options": [], "counts": counts(db, run), "rationale": None}
    t = run.review["tasks"].get(task, {"criterion": "", "found": 0, "cases": []})
    rows = _rows(db, run)
    by_post = {r.post_id: r for r in rows if r.task == task}
    split = run.review.get("assignments") or {}
    owner = split.get("tasks", {}).get(task, {})
    return {**base, "available": True, "message": t.get("error") or (None if t["cases"] else empty_reason(run, task)), "criterion": t["criterion"], "found": t["found"],
            "by_reason": t.get("by_reason"),
            "cases": [{**c, "priority": is_priority(task, c), "assignee": owner.get(c["post_id"]),
                       "decision": _decision_out(by_post.get(c["post_id"]))} for c in t["cases"]],
            "options": options(run, task), "counts": counts(db, run, rows),
            "priority": priority_counts(run, rows), "assigned_to": split.get("people", []),
            "rationale": run.review.get("rationale")}


def corrections_log(db: Session, run: RdiRun) -> list[dict]:
    """Solo le correzioni vere (le conferme contano come «rivisti» ma non sono correzioni)."""
    if not has_review(run):
        return []
    pred = run.predictions
    pos: dict[str, int] = {}
    for i, pid in enumerate(pred["ids"]):
        pos.setdefault(pid, i)                         # id ripetuti: l'output di riferimento è la prima riga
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


# --- consegna -----------------------------------------------------------------------------------

@dataclass
class Delivery:
    files: dict[str, bytes]
    validation: list[dict] = field(default_factory=list)
    golden: dict | None = None


def original_files(run: RdiRun) -> dict[str, bytes]:
    if not run.result_zip:
        raise ReviewConflict("Risultati non ancora disponibili")
    with zipfile.ZipFile(io.BytesIO(run.result_zip)) as z:
        return {n: z.read(n) for n in z.namelist()}


def zip_files(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name in sorted(files):
            z.writestr(name, files[name])
    return buf.getvalue()


def decisions(db: Session, run: RdiRun) -> dict[tuple[str, str], object]:
    return {(r.task, r.post_id): r.value for r in _rows(db, run)}


def review_doc(db: Session, run: RdiRun, version: str) -> dict:
    """Dati della sezione «Revisione umana» della metodologia. «Rivisti» e «corretti» contano solo i casi
    incerti (quelli tenuti per la revisione); le decisioni su altri post del test sono un numero a parte."""
    tasks = run.review["tasks"]
    rows = _rows(db, run) if version == "corrected" else []
    out = {}
    for t in TASKS:
        flagged = {c["post_id"] for c in tasks.get(t, {}).get("cases", [])}
        mine = [r for r in rows if r.task == t]
        on_cases = [r for r in mine if r.post_id in flagged]
        out[t] = {"label": TASK_LABEL[t], "criterion": tasks.get(t, {}).get("criterion", ""),
                  "found": tasks.get(t, {}).get("found", 0), "reviewed": len(on_cases),
                  "corrected": sum(1 for r in on_cases if not r.confirmed_model),
                  "others": len(mine) - len(on_cases)}
    return {"version": version, "tasks": out, "rows": corrections_log(db, run) if version == "corrected" else []}


def _check_rows(checks) -> list[dict]:
    return [{"file": c.name, "ok": c.ok, "errori": c.errors, "avvisi": c.warnings, "stat": c.stats} for c in checks]


def _refresh_test_stats(report: dict, top: list[list[str]], tm: list[int]) -> None:
    """Ricalcola sugli output consegnati i numeri del test che la metodologia riporta (topic analysis: post
    senza topic e topic medi; topic modeling: outlier e documenti per topic). Stesse formule del runner; un task
    in ripiego (senza questi campi) resta com'è. Nella versione «solo modello» i valori non cambiano."""
    ta = report.get("tasks", {}).get("topic_analysis", {})
    if "test_senza_topic" in ta:
        ta["test_senza_topic"] = sum(1 for p in top if not p)
        ta["topic_medi_test"] = round(sum(len(p) for p in top) / max(1, len(top)), 2)
    m = report.get("tasks", {}).get("topic_modeling", {})
    if "outlier" in m and "topic" in m:
        m["outlier"] = sum(1 for a in tm if a == -1)
        for x in m["topic"]:
            x["documenti"] = sum(1 for a in tm if a == int(x["topic_id"]))


def build_delivery(db: Session, run: RdiRun, version: str, *, csv_only: bool = False) -> Delivery:
    """File della versione chiesta. I CSV si riscrivono con lo stesso writer del giro (la versione «solo
    modello» esce identica byte per byte), poi si rifanno i controlli §7, il golden e la metodologia.
    `csv_only`: solo i CSV aggiornati (download di un singolo CSV); controlli, golden, metodologia e PDF
    non si ricalcolano e gli altri file restano quelli del giro, quindi non vanno consegnati."""
    from app.reptech import rdi_jobs as J
    from app.reptech.core.rdi import writer as W
    from app.reptech.core.rdi.methodology import render
    from app.reptech.core.rdi.runner import METHOD_FILE, METHOD_PDF, REPORT_FILE
    from app.reptech.core.rdi.validate import check_all

    if version not in VERSIONS:
        raise ReviewError("Versione non valida: corrected oppure model")
    files = original_files(run)
    if not has_review(run):                            # giro precedente alla revisione: com'era
        summary = run.summary or {}
        return Delivery(files, [{"file": v["file"], "ok": v["ok"], "errori": v.get("errori", []), "avvisi": [],
                                 "stat": {}} for v in summary.get("validazione", [])], summary.get("golden"))
    pred = run.predictions
    sent, top, tm = apply_corrections(pred, decisions(db, run) if version == "corrected" else {})
    tax = load_taxonomy(run.taxonomy_data)
    with tempfile.TemporaryDirectory(prefix="rdi_cons_") as tmp:
        out = Path(tmp)
        W.write_all(out,
                    classification=(W.classification_rows(pred["ids"], sent, top)
                                    if W.CLASSIFICATION_FILE in files else None),
                    assignments=list(zip(pred["ids"], tm)) if W.ASSIGNMENTS_FILE in files else None,
                    topics=[tuple(t) for t in pred["tm_topics"]] if W.TOPICS_FILE in files else None)
        validation = [] if csv_only else _check_rows(check_all(out, pred["ids"], tax))
        golden = (J._score_golden(out, (run.golden_name, run.golden_data), run.taxonomy_data)
                  if run.golden_data and not csv_only else None)
        for name in (W.CLASSIFICATION_FILE, W.ASSIGNMENTS_FILE, W.TOPICS_FILE):
            if (out / name).exists():
                files[name] = (out / name).read_bytes()
    if csv_only:
        return Delivery(files)
    report = json.loads(files[REPORT_FILE].decode("utf-8"))
    report["validation"] = validation                  # §7 della versione consegnata
    _refresh_test_stats(report, top, tm)               # numeri sul test della versione consegnata
    md = render(report, llm_info=pred.get("llm_info"), review=review_doc(db, run, version))
    files[METHOD_FILE] = md.encode("utf-8")
    try:
        from app.reptech.core.rdi.pdf import markdown_to_pdf
        files[METHOD_PDF] = markdown_to_pdf(md, title="Prova RDI - documentazione metodologica")
    except Exception:                                  # noqa: BLE001 — senza PDF resta il .md aggiornato
        log.exception("rdi: PDF della metodologia non generato (giro %s, versione %s)", run.id, version)
        files.pop(METHOD_PDF, None)
    return Delivery(files, validation, golden)
