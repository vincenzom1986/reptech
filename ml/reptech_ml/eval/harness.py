"""Harness Excel → Excel: playground batch, valutazione sul golden e simulazione RDI.

Contratto RF-IA-MON-OBB-001: prima colonna = testo, colonne successive opzionali; l'output è
LO STESSO file con colonne aggiunte in fondo (le colonne di input non si toccano).
Con una colonna gold calcola le metriche della RDI, i punti delle tabelle B.2 e gli
intervalli bootstrap; `simulate_rdi` somma i tre requisiti e verifica soglia e tempo.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path

from openpyxl import Workbook, load_workbook

from reptech_ml.eval import metrics as M
from reptech_ml.eval import points as P
from reptech_ml.eval.predictors import TASKS, Predictor
from reptech_ml.eval.text import tokenize
from reptech_ml.labels import DECIMALS, SENTIMENT_CLASSES, normalize_label, score_to_class

OUTPUT_COLUMNS = {
    "sentiment": ("sentiment_giudizio", "sentiment_score", "evidenze"),
    "topic_rules": ("topic", "topic_confidenza", "evidenze"),
    "topic_unsup": ("topic", "topic_parole", "evidenze"),
}
DEFAULT_GOLD = {"sentiment": "sentiment_atteso", "topic_rules": "topic_atteso"}
BATCH = 256


class HarnessCheckError(RuntimeError):
    """Un controllo automatico post-elaborazione è fallito: il file NON va consegnato."""


@dataclass
class RunResult:
    task: str
    version: str
    n: int
    seconds: float
    metrics: dict = field(default_factory=dict)      # nome → valore (in % dove applicabile)
    points: dict = field(default_factory=dict)       # nome misura → punti 0–10
    requirement_points: float | None = None
    ci: dict = field(default_factory=dict)           # nome → (lo, hi)
    notes: list[str] = field(default_factory=list)

    @property
    def texts_per_second(self) -> float:
        return self.n / self.seconds if self.seconds else float("inf")


def _read(in_path) -> tuple[list[str], list[str], list[dict]]:
    ws = load_workbook(in_path, read_only=True).worksheets[0]
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        raise HarnessCheckError("file vuoto")
    header = [str(h) if h is not None else f"col{i + 1}" for i, h in enumerate(rows[0])]
    texts, extra = [], []
    for r in rows[1:]:
        if r is None or all(v is None for v in r):
            continue
        texts.append("" if r[0] is None else str(r[0]))
        extra.append({header[i]: v for i, v in enumerate(r) if i > 0})
    return header, texts, extra


def _source(e: dict) -> str:
    v = str(e.get("fonte") or e.get("source") or "post").strip().lower()
    return "news" if v == "news" else "post"


def _cells(task: str, p: dict, predictor: Predictor) -> tuple:
    if task == "sentiment":
        return p["sentiment"], p["score"], p.get("evidence", "")
    if task == "topic_rules":
        return p["topic"], round(float(p.get("confidence", 0.0)), 3), p.get("evidence", "")
    words = getattr(predictor, "topics_words", {}).get(p["topic"], [])
    return p["topic"], ", ".join(words[:10]), p.get("evidence", "")


def check_outputs(task: str, preds: list[dict], extra: list[dict], n_in: int) -> None:
    """Controlli automatici della prova RDI (spec §4.2)."""
    if len(preds) != n_in:
        raise HarnessCheckError(f"righe in {n_in} ≠ righe out {len(preds)}")
    for i, (p, e) in enumerate(zip(preds, extra), 2):
        if task == "sentiment":
            if p.get("sentiment") not in SENTIMENT_CLASSES:
                raise HarnessCheckError(f"riga {i}: classe non ammessa {p.get('sentiment')!r}")
            s = p.get("score")
            if not isinstance(s, (int, float)):
                raise HarnessCheckError(f"riga {i}: score mancante")
            if round(s, DECIMALS[_source(e)]) != s:
                raise HarnessCheckError(f"riga {i}: score {s} con troppi decimali per {_source(e)}")
            if score_to_class(s) != p["sentiment"]:
                raise HarnessCheckError(f"riga {i}: score {s} incoerente con {p['sentiment']!r}")
        elif p.get("topic") in (None, ""):
            raise HarnessCheckError(f"riga {i}: topic vuoto (usare '__none__' per non classificato)")


def _write(in_path, out_path, header, cols, values) -> None:
    wb = load_workbook(in_path)
    ws = wb.worksheets[0]
    start = len(header) + 1
    for j, name in enumerate(cols):
        ws.cell(row=1, column=start + j, value=name)
    row = 2
    for vals in values:
        while all(c.value is None for c in ws[row][:len(header)]):   # righe vuote saltate in lettura
            row += 1
        for j, v in enumerate(vals):
            ws.cell(row=row, column=start + j, value=v)
        row += 1
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_path)


def _score_sentiment(res: RunResult, gold: list, preds: list[dict], texts, bootstrap: int) -> list:
    pairs = [(normalize_label(str(g)), p["sentiment"], t) for g, p, t in zip(gold, preds, texts) if g]
    if not pairs:
        res.notes.append("nessuna riga con gold di sentiment")
        return []
    yt, yp = [x[0] for x in pairs], [x[1] for x in pairs]
    prec, rec = M.negative_precision_recall(yt, yp)
    f1, f1w = M.macro_f1(yt, yp), M.macro_f1(yt, yp, weighted=True)
    res.metrics.update(neg_precision=prec, neg_recall=rec, macro_f1=f1, weighted_f1=f1w)
    res.points.update(neg_precision=P.points_precision(prec), neg_recall=P.points_recall(rec),
                      macro_f1=P.points_f1(f1))
    res.requirement_points = P.requirement_points(*res.points.values())
    if bootstrap:
        res.ci["neg_precision"] = M.bootstrap_ci(lambda a, b: M.negative_precision_recall(a, b)[0], yt, yp, n=bootstrap)
        res.ci["neg_recall"] = M.bootstrap_ci(lambda a, b: M.negative_precision_recall(a, b)[1], yt, yp, n=bootstrap)
        res.ci["macro_f1"] = M.bootstrap_ci(M.macro_f1, yt, yp, n=bootstrap)
    return [(t, g, p) for g, p, t in pairs if g != p]


def _score_topic_rules(res: RunResult, gold: list, preds: list[dict], texts, bootstrap: int) -> list:
    pairs = [(g, p["topic"], t) for g, p, t in zip(gold, preds, texts) if g is not None]
    if not pairs:
        res.notes.append("nessuna riga con gold di topic")
        return []
    gt, pt = [x[0] for x in pairs], [x[1] for x in pairs]
    lit = M.topic_rates(gt, pt)
    alt = M.topic_rates(gt, pt, exclude_true_none_from_unclassified=True)
    res.metrics.update(misclassification=lit["misclassification"], unclassified=lit["unclassified"],
                       unclassified_excl_true_none=alt["unclassified"], accuracy=lit["accuracy"])
    res.points.update(misclassification=P.points_misclassification(lit["misclassification"]),
                      unclassified=P.points_unclassified(lit["unclassified"]))
    res.requirement_points = P.requirement_points(*res.points.values())
    res.metrics["requirement_points_if_altro_class"] = P.requirement_points(
        P.points_misclassification(alt["misclassification"]), P.points_unclassified(alt["unclassified"]))
    if bootstrap:
        res.ci["misclassification"] = M.bootstrap_ci(
            lambda a, b: M.topic_rates(a, b)["misclassification"], gt, pt, n=bootstrap)
        res.ci["unclassified"] = M.bootstrap_ci(lambda a, b: M.topic_rates(a, b)["unclassified"], gt, pt, n=bootstrap)
    return [(t, g, p) for g, p, t in pairs if M._topic(g) != M._topic(p)]


def _score_topic_unsup(res: RunResult, predictor: Predictor, texts) -> None:
    tw = getattr(predictor, "topics_words", {}) or {}
    topics = [list(w) for k, w in tw.items() if str(k) not in ("-1", "__none__") and len(w) >= 2]
    if len(topics) < 2:
        res.notes.append("topic_unsup: servono almeno 2 topic con ≥2 parole")
        return
    docs = [tokenize(t) for t in texts]
    div = M.topic_diversity(topics, top_k=10)
    npmi = M.coherence_npmi(topics, docs)
    cv = M.coherence_cv(topics, docs)
    res.metrics.update(topic_diversity=div, coherence_npmi=npmi, coherence_umass=M.coherence_umass(topics, docs),
                       coherence_npmi_pct=M.to_percent_coherence(npmi, "npmi"), n_topics=len(topics))
    coh_pct = M.to_percent_coherence(npmi, "npmi")
    if cv is not None:
        res.metrics["coherence_cv"] = cv
        res.metrics["coherence_cv_pct"] = coh_pct = M.to_percent_coherence(cv, "cv")
    res.notes.append("coherence: mappatura % PROVVISORIA (C_v se disponibile, altrimenti NPMI) "
                     "finché la Banca non comunica la formula")
    res.points.update(coherence=P.points_coherence(max(0.0, min(100.0, coh_pct))),
                      diversity=P.points_diversity(div))
    res.requirement_points = P.requirement_points(*res.points.values())


def _write_report(report_path, res: RunResult, errors: list) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Metriche"
    ws.append(["task", res.task])
    ws.append(["versione modello", res.version])
    ws.append(["testi", res.n])
    ws.append(["secondi", round(res.seconds, 2)])
    ws.append(["testi/secondo", round(res.texts_per_second, 1)])
    ws.append(["punti requisito", res.requirement_points])
    ws.append([])
    ws.append(["metrica", "valore", "punti", "IC95 basso", "IC95 alto"])
    for k, v in res.metrics.items():
        lo, hi = res.ci.get(k, (None, None))
        ws.append([k, v, res.points.get(k), lo, hi])
    for note in res.notes:
        ws.append(["nota", note])
    err = wb.create_sheet("Errori")
    err.append(["testo", "atteso", "predetto"])
    for row in errors[:200]:
        err.append(list(row))
    Path(report_path).parent.mkdir(parents=True, exist_ok=True)
    wb.save(report_path)


def run(in_path, out_path, predictor: Predictor, *, gold_col: str | None = None,
        report_path=None, bootstrap: int = 0) -> RunResult:
    task = predictor.task
    if task not in TASKS:
        raise ValueError(f"task sconosciuto {task!r}")
    header, texts, extra = _read(in_path)
    t0 = time.perf_counter()
    preds: list[dict] = []
    # Il topic modelling non supervisionato va addestrato su TUTTO il dataset in una passata:
    # a lotti ogni batch avrebbe topic propri (id incoerenti, topics_words sovrascritte).
    step = BATCH if getattr(predictor, "batchable", task != "topic_unsup") else max(1, len(texts))
    for i in range(0, len(texts), step):
        preds += predictor.predict(texts[i:i + step], extra[i:i + step])
    seconds = time.perf_counter() - t0
    check_outputs(task, preds, extra, len(texts))
    _write(in_path, out_path, header, OUTPUT_COLUMNS[task], [_cells(task, p, predictor) for p in preds])

    res = RunResult(task, predictor.version, len(texts), seconds)
    errors: list = []
    if task == "topic_unsup":
        _score_topic_unsup(res, predictor, texts)
    elif gold_col:
        if gold_col not in header:
            raise HarnessCheckError(f"colonna gold {gold_col!r} assente")
        gold = [e.get(gold_col) for e in extra]
        scorer = _score_sentiment if task == "sentiment" else _score_topic_rules
        errors = scorer(res, gold, preds, texts, bootstrap)
    if report_path:
        _write_report(report_path, res, errors)
    return res


@dataclass
class RdiReport:
    results: dict[str, RunResult]
    total: float
    seconds: float
    budget_minutes: float

    @property
    def passes_threshold(self) -> bool:
        return self.total >= P.RDI_THRESHOLD

    @property
    def meets_internal_target(self) -> bool:
        return self.total >= P.RDI_MARGIN_TARGET

    @property
    def within_budget(self) -> bool:
        return self.seconds <= self.budget_minutes * 60

    def summary(self) -> dict:
        return {
            "punti": {k: r.requirement_points for k, r in self.results.items()},
            "totale": round(self.total, 2),
            "soglia_6": self.passes_threshold,
            "target_interno_9": self.meets_internal_target,
            "secondi": round(self.seconds, 1),
            "entro_budget": self.within_budget,
        }


def simulate_rdi(golden_path, predictors: dict[str, Predictor], out_dir, *,
                 budget_minutes: float = 30, bootstrap: int = 200) -> RdiReport:
    """Esegue i tre task sul golden test come nella prova: ogni requisito mancante vale 0."""
    out = Path(out_dir)
    results: dict[str, RunResult] = {}
    t0 = time.perf_counter()
    for task in TASKS:
        pred = predictors.get(task)
        if pred is None:
            continue
        results[task] = run(golden_path, out / f"output_{task}.xlsx", pred,
                            gold_col=DEFAULT_GOLD.get(task), report_path=out / f"report_{task}.xlsx",
                            bootstrap=bootstrap)
    seconds = time.perf_counter() - t0
    total = P.rdi_total(*(results[t].requirement_points or 0.0 if t in results else 0.0 for t in TASKS))
    return RdiReport(results, total, seconds, budget_minutes)
