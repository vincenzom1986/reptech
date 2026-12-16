"""Esecuzione completa della prova RDI: kit in ingresso → 3 CSV + validazione + report + metodologia.

Ogni task è isolato: se fallisce si usa il suo ripiego dichiarato e gli altri file escono comunque
(un requisito mancante vale 0, ma non deve azzerare gli altri). Il validatore del §7 gira sempre
alla fine sui file scritti.

Usato dalla CLI (`python -m app.reptech.rdi_cli run …`, alias `reptech_ml.rdi`) e dal job dell'applicazione.
"""
from __future__ import annotations

import hashlib
import json
import logging
import platform
import time
import traceback
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable

from app.reptech.core.rdi import dataset as D
from app.reptech.core.rdi import validate as V
from app.reptech.core.rdi import writer as W
from app.reptech.core.rdi.taxonomy import Taxonomy, load_taxonomy

DEFAULT_EMBEDDING = "intfloat/multilingual-e5-large"
# ripiego locale se l'embedding scelto non risponde (es. Foundry giù): il più forte tra i locali sul set
# di sviluppo realistico (sentiment 8,0/10, topic 10/10 contro 8,3/10 di text-embedding-3-large)
FALLBACK_EMBEDDING = "intfloat/multilingual-e5-large"
REPORT_FILE = "report.json"
METHOD_FILE = "metodologia.md"
METHOD_PDF = "metodologia.pdf"   # da firmare digitalmente sul portale
log = logging.getLogger(__name__)


@dataclass
class RunConfig:
    embedding_model: str | None = DEFAULT_EMBEDDING   # None = solo TF-IDF (nessun modello da caricare)
    sentiment_engine: str = "auto"                     # auto | local | llm
    topic_engine: str = "auto"                         # auto | local | llm
    llm_model: str | None = None                       # es. azure/<deployment>
    unclassified_mode: str = "gold_positive"           # gold_positive | literal
    seed: int = 42
    tm_sizes: tuple[int, ...] = (5, 10, 15)
    llm_topic_names: bool = True                       # task 3: nomi dei topic dall'LLM, se presente
    train_columns: dict | None = None
    test_columns: dict | None = None
    taxonomy_fields: dict | None = None
    review_margin: float = 0.15                        # sentiment: margine fra le prime due classi sotto cui è incerto
    review_band: float = 0.15                          # topic: |p−t| / soglia entro cui è incerto
    review_tm_sim: float = 0.30                        # topic modeling: similarità minima al centroide del topic
    review_tm_quota: float = 0.05                      # topic modeling: campione di controllo di ogni gruppo
    review_rationale_timeout: float = 60.0             # secondi per le motivazioni dell'LLM (0 = nessuna)


@dataclass
class Inputs:
    train: bytes
    train_name: str
    test: bytes
    test_name: str
    taxonomy: bytes
    taxonomy_name: str = "tassonomia.json"


@dataclass
class RunReport:
    ok: bool = False
    started_at: float = 0.0
    seconds: float = 0.0
    inputs: dict = field(default_factory=dict)
    taxonomy: dict = field(default_factory=dict)
    data: dict = field(default_factory=dict)
    tasks: dict = field(default_factory=dict)
    validation: list = field(default_factory=list)
    environment: dict = field(default_factory=dict)
    config: dict = field(default_factory=dict)
    log: list = field(default_factory=list)
    review: dict | None = None        # casi incerti (rdi_run.review): fuori da report.json
    predictions: dict | None = None   # output completi del modello (rdi_run.predictions): fuori da report.json


Progress = Callable[[str, float], None]          # (messaggio, frazione 0..1)


class RunCancelled(BaseException):
    """Sollevata dalla callback di avanzamento per interrompere il giro. BaseException di proposito:
    i ripieghi per task catturano `Exception` e non devono trasformare l'annullamento in un ripiego."""


def _embedding_info(model: str | None, cache: dict) -> dict:
    """Impronta dei vettori usati davvero: due giri con le stesse impronte partono dagli stessi numeri."""
    import numpy as np
    arr = {k: np.ascontiguousarray(np.asarray(cache[k], dtype="float32")) for k in ("train", "test")}
    return {"modello": model, "dimensioni": int(arr["test"].shape[1]) if arr["test"].ndim == 2 else None,
            **{f"sha256_{k}": _sha(v.tobytes()) for k, v in arr.items()}}


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()[:16]


def _env() -> dict:
    out = {"python": platform.python_version()}
    from importlib.metadata import PackageNotFoundError, version
    # nome del modulo → distribuzione: alcuni pacchetti (litellm) non espongono __version__
    dists = {"sklearn": "scikit-learn", "numpy": "numpy", "bertopic": "bertopic",
             "sentence_transformers": "sentence-transformers", "umap": "umap-learn", "hdbscan": "hdbscan",
             "gensim": "gensim", "litellm": "litellm"}
    for mod, dist in dists.items():
        try:
            out[mod] = version(dist)
        except PackageNotFoundError:
            out[mod] = None
    return out


def _majority(labels: list[str]) -> str:
    return Counter(labels).most_common(1)[0][0] if labels else "neutro"


def _sentiment_detail(gold: list[str], chosen, candidates: list, seed: int) -> dict:
    """Dove sbaglia il motore scelto, sui post del training giudicati senza averli visti."""
    from app.reptech.core.rdi import local as L
    from app.reptech.core.rdi.metrics import sentiment_metrics
    m = sentiment_metrics(gold, chosen.oof_pred)
    return {"dettaglio": {"per_classe": m["per_classe"], "confusione": m["confusione"], "n": m["n"]},
            "stima_prudente": L.nested_estimate(candidates, gold, sentiment_metrics, L.sentiment_points,
                                                lambda x: x["macro_f1"], seed=seed)}


def _topic_detail(gold: list[list[str]], chosen, candidates: list, tax: Taxonomy, mode: str, seed: int) -> dict:
    from app.reptech.core.rdi import local as L
    from app.reptech.core.rdi.metrics import per_topic_metrics, topic_metrics
    return {"dettaglio": {"per_topic": per_topic_metrics(gold, chosen.oof_pred, tax.names), "n": len(gold)},
            "stima_prudente": L.nested_estimate(candidates, gold, lambda g, p: topic_metrics(g, p, tax.names),
                                                lambda x: L.topic_points(x, mode), lambda x: -x["hamming_loss"],
                                                seed=seed)}


def run(inputs: Inputs, out_dir: str | Path, config: RunConfig | None = None, *,
        progress: Progress | None = None, embedder=None, llm=None, live: dict | None = None) -> RunReport:
    """`embedder`/`llm` iniettabili (test); altrimenti costruiti dalla configurazione. `live`, se dato, riceve i
    conteggi provvisori dei casi incerti (`live["incerti"][task]`) per l'avanzamento dal vivo."""
    from app.reptech.core.rdi import review as RV
    cfg = config or RunConfig()
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    rep = RunReport(started_at=time.time(), config=asdict(cfg), environment=_env())
    t0 = time.perf_counter()

    def step(msg: str, frac: float) -> None:
        rep.log.append(f"[{time.perf_counter() - t0:6.1f}s] {msg}")
        if progress:
            progress(msg, frac)

    # --- 1. lettura (errori qui = bloccanti: senza dati non c'è nulla da consegnare) -------------
    step("lettura di tassonomia, training e test", 0.02)
    rep.inputs = {"train": {"nome": inputs.train_name, "sha256": _sha(inputs.train)},
                  "test": {"nome": inputs.test_name, "sha256": _sha(inputs.test)},
                  "tassonomia": {"nome": inputs.taxonomy_name, "sha256": _sha(inputs.taxonomy)}}
    tax: Taxonomy = load_taxonomy(inputs.taxonomy, cfg.taxonomy_fields)
    train = D.load_training(D.read_table(inputs.train, inputs.train_name), tax, cfg.train_columns)
    test = D.load_test(D.read_table(inputs.test, inputs.test_name), cfg.test_columns)
    rep.taxonomy = tax.summary()
    rep.data = {
        "train": {"righe": len(train.records), "colonne": train.columns, "avvisi": train.issues[:50],
                  "sentiment": dict(Counter(r.sentiment for r in train.records if r.sentiment)),
                  "senza_topic": sum(1 for r in train.records if r.topics == [])},
        "test": {"righe": len(test.records), "colonne": test.columns, "avvisi": test.issues[:50]},
    }
    ids, test_texts = test.ids, test.texts

    # --- 2. embedding (una volta per tutti i task) -----------------------------------------------
    emb_cache: dict = {}
    if embedder is None and cfg.embedding_model:
        step(f"caricamento del modello di embedding {cfg.embedding_model}", 0.06)
        try:
            from app.reptech.core.rdi.local import make_embedder
            embedder = make_embedder(cfg.embedding_model)     # via API: chiave/endpoint dall'ambiente
        except Exception as exc:                       # noqa: BLE001
            step(f"embedding non disponibile ({exc}): si prosegue con il solo TF-IDF", 0.08)
            embedder = None
    if embedder is not None:
        step("calcolo degli embedding di training e test", 0.10)
        try:
            emb_cache["train"] = embedder(train.texts)
            emb_cache["test"] = embedder(test_texts)
        except Exception as exc:                       # noqa: BLE001 — l'embedding non deve far perdere il giro
            emb_cache.clear()
            name = getattr(embedder, "model_name", cfg.embedding_model)
            embedder = None
            if name != FALLBACK_EMBEDDING:
                step(f"embedding {name} non disponibile ({type(exc).__name__}: {str(exc)[:150]}): "
                     f"ripiego sul modello locale {FALLBACK_EMBEDDING}", 0.11)
                try:
                    from app.reptech.core.rdi import local as L
                    embedder = L.sentence_embedder(FALLBACK_EMBEDDING)
                    emb_cache["train"] = embedder(train.texts)
                    emb_cache["test"] = embedder(test_texts)
                except Exception as exc2:              # noqa: BLE001
                    emb_cache.clear()
                    embedder = None
                    exc = exc2
            if embedder is None:
                step(f"embedding non disponibili ({type(exc).__name__}: {str(exc)[:150]}): "
                     "si prosegue con il solo TF-IDF", 0.12)
    if emb_cache:
        rep.environment["embedding"] = _embedding_info(getattr(embedder, "model_name", cfg.embedding_model), emb_cache)
    wants_llm = cfg.sentiment_engine != "local" or cfg.topic_engine != "local" or cfg.llm_topic_names
    if llm is None and cfg.llm_model and wants_llm:
        from app.reptech.core.rdi.llm import LLMEngine, litellm_complete
        llm = LLMEngine(cfg.llm_model, litellm_complete(cfg.llm_model))
    if llm is not None:
        step(f"modello linguistico: {llm.model}", 0.12)

    def _sub(idx):
        if not emb_cache:
            return None, None
        return [emb_cache["train"][i] for i in idx], emb_cache["test"]

    params = RV.ReviewParams(margin=cfg.review_margin, band=cfg.review_band, tm_sim=cfg.review_tm_sim,
                             tm_quota=cfg.review_tm_quota, seed=cfg.seed)
    review_tasks: dict = {t: RV.empty(t, params) for t in RV.TASKS}

    def _review(task: str, frac: float, build) -> None:
        """I casi incerti non devono mai far perdere il giro: un errore qui lascia il task senza casi (e finisce
        nel registro del giro). `build` fa tutto il lavoro, preparazione compresa."""
        t_r = time.perf_counter()
        try:                                           # tutto qui dentro: chi chiama sta nel try del task
            res = build()
            if not isinstance(res, dict) or not isinstance(res.get("cases"), list) or "found" not in res:
                raise ValueError("risultato dei casi incerti malformato")
            review_tasks[task] = res
            n = int(res.get("found", 0))
            if live is not None:
                live.setdefault("incerti", {})[task] = n
            step(f"{RV.TASK_LABEL[task]}: {n} casi incerti segnati per la revisione "
                 f"({time.perf_counter() - t_r:.1f}s)", frac)
        except Exception as exc:                       # noqa: BLE001
            err = f"{type(exc).__name__}: {str(exc)[:200]}"
            review_tasks[task] = RV.empty(task, params, error=err)
            if live is not None:
                live.setdefault("incerti", {})[task] = 0
            try:
                step(f"{RV.TASK_LABEL[task]}: casi incerti non calcolati ({err}); il giro prosegue", frac)
            except Exception:                          # noqa: BLE001 — RunCancelled (BaseException) passa
                pass

    def _diagnose(task: str, build) -> None:
        """Controlli in più sul motore scelto: se falliscono il giro e la consegna non cambiano."""
        try:
            rep.tasks[task].update(build())
        except Exception as exc:                       # noqa: BLE001
            log.warning("diagnostica %s non calcolata: %s", task, exc)

    # --- 3. sentiment ---------------------------------------------------------------------------
    sent_pred: list[str]
    lab = [(r.text, r.sentiment) for r in train.records if r.sentiment]
    try:
        step("task 1 — sentiment: addestramento e validazione incrociata", 0.20)
        from app.reptech.core.rdi import local as L
        idx = [i for i, r in enumerate(train.records) if r.sentiment]
        sub = {"train": [emb_cache["train"][i] for i in idx], "test": emb_cache["test"]} if emb_cache else None
        res = L.train_sentiment([t for t, _ in lab], [s for _, s in lab], test_texts,
                                embedder=embedder, emb_cache=sub, seed=cfg.seed)
        chosen = res.best
        if cfg.sentiment_engine in ("auto", "llm") and llm is not None:
            step("task 1 — sentiment: LLM con esempi simili dal training, e confronto", 0.30)
            try:
                e_tr, e_te = _sub(idx)
                chosen = llm.compete_sentiment(res, [t for t, _ in lab], [s for _, s in lab], test_texts,
                                               e_tr, e_te, force=cfg.sentiment_engine == "llm")
            except Exception as exc:                   # noqa: BLE001 — si resta sul locale
                res.notes.append(f"LLM non disponibile per il sentiment ({exc}): usato il motore locale")
                step(f"task 1 — LLM fallito ({exc}): resta il motore locale", 0.35)
        sent_pred = list(chosen.test_pred)
        rep.tasks["sentiment"] = {"motore": chosen.name, "parametri": chosen.params, "cv": chosen.cv,
                                  "punti_cv": chosen.points, "candidati": res.table(), "note": res.notes,
                                  "distribuzione_test": dict(Counter(sent_pred))}
        _diagnose("sentiment", lambda res=res, chosen=chosen: _sentiment_detail(
            [s for _, s in lab], chosen, res.candidates, cfg.seed))

        def _sent_review(res=res, idx=idx):
            lab_texts, lab_labels = [t for t, _ in lab], [s for _, s in lab]
            e_tr, e_te = _sub(idx)
            llm_raw = ((getattr(llm, "raw_test", None) or {}).get("sentiment")
                       if cfg.sentiment_engine != "local" else None)
            base = res.best                            # probabilità del miglior motore locale
            return RV.sentiment_cases(ids, test_texts, sent_pred, base.extra.get("classes", []), base.test_proba,
                                      base.test_pred, llm_raw,
                                      RV.train_neighbors(lab_texts, lab_labels, test_texts, e_tr, e_te), params)
        _review("sentiment", 0.37, _sent_review)
    except Exception as exc:                           # noqa: BLE001
        maj = _majority([s for _, s in lab])
        sent_pred = [maj] * len(ids)
        rep.tasks["sentiment"] = {"motore": f"RIPIEGO: classe più frequente del training ({maj})",
                                  "errore": f"{exc}", "traceback": traceback.format_exc()[-2000:]}
        step(f"task 1 FALLITO ({exc}): ripiego sulla classe più frequente", 0.35)

    # --- 4. topic analysis ----------------------------------------------------------------------
    topic_pred: list[list[str]]
    try:
        step("task 2 — topic analysis: addestramento e validazione incrociata", 0.40)
        from app.reptech.core.rdi import local as L
        idx = [i for i, r in enumerate(train.records) if r.topics is not None]
        if not idx:
            raise ValueError("nessuna colonna di topic nel training")
        sub = {"train": [emb_cache["train"][i] for i in idx], "test": emb_cache["test"]} if emb_cache else None
        res = L.train_topics([train.records[i].text for i in idx], [train.records[i].topics for i in idx],
                             test_texts, tax, embedder=embedder, emb_cache=sub, seed=cfg.seed,
                             unclassified_mode=cfg.unclassified_mode)
        chosen = res.best
        if cfg.topic_engine in ("auto", "llm") and llm is not None:
            step("task 2 — topic analysis: LLM con esempi simili dal training, e confronto", 0.50)
            try:
                e_tr, e_te = _sub(idx)
                chosen = llm.compete_topics(res, [train.records[i].text for i in idx],
                                            [train.records[i].topics for i in idx], test_texts, tax, e_tr, e_te,
                                            unclassified_mode=cfg.unclassified_mode,
                                            force=cfg.topic_engine == "llm")
            except Exception as exc:                   # noqa: BLE001
                res.notes.append(f"LLM non disponibile per i topic ({exc}): usato il motore locale")
                step(f"task 2 — LLM fallito ({exc}): resta il motore locale", 0.55)
        topic_pred = [tax.finalize(p) for p in chosen.test_pred]           # rete di sicurezza §4
        rep.tasks["topic_analysis"] = {
            "motore": chosen.name, "parametri": chosen.params, "cv": chosen.cv, "punti_cv": chosen.points,
            "candidati": res.table(), "note": res.notes,
            "test_senza_topic": sum(1 for p in topic_pred if not p),
            "topic_medi_test": round(sum(len(p) for p in topic_pred) / max(1, len(topic_pred)), 2)}
        _diagnose("topic_analysis", lambda res=res, idx=idx, chosen=chosen: _topic_detail(
            [list(train.records[i].topics) for i in idx], chosen, res.candidates, tax, cfg.unclassified_mode, cfg.seed))

        def _topic_review(res=res, idx=idx):
            tr_texts = [train.records[i].text for i in idx]
            tr_topics = [list(train.records[i].topics or []) for i in idx]
            e_tr, e_te = _sub(idx)
            llm_raw = (getattr(llm, "raw_test", None) or {}).get("topic") if cfg.topic_engine != "local" else None
            base = res.best
            return RV.topic_cases(ids, test_texts, topic_pred, base.extra.get("labels", []),
                                  base.extra.get("thresholds", []), base.test_proba, base.test_pred, llm_raw, tax,
                                  RV.train_neighbors(tr_texts, tr_topics, test_texts, e_tr, e_te), params)
        _review("topic", 0.57, _topic_review)
    except Exception as exc:                           # noqa: BLE001
        topic_pred = [[] for _ in ids]
        rep.tasks["topic_analysis"] = {"motore": "RIPIEGO: nessun topic", "errore": f"{exc}",
                                       "traceback": traceback.format_exc()[-2000:]}
        step(f"task 2 FALLITO ({exc}): ripiego su insieme vuoto", 0.55)

    W.write_all(out, classification=W.classification_rows(ids, sent_pred, topic_pred))

    # --- 5. topic modeling ----------------------------------------------------------------------
    tm_assign, tm_topics = [-1] * len(ids), []
    try:
        step("task 3 — topic modeling sul corpus del test", 0.60)
        from app.reptech.core.rdi.topic_modeling import run_topic_modeling
        tm, table = run_topic_modeling(test_texts, emb_cache.get("test"), seed=cfg.seed, sizes=cfg.tm_sizes,
                                       word_model=getattr(embedder, "st_model", None),
                                       log=lambda m: step(m, 0.7))
        if llm is not None and cfg.llm_topic_names:
            step("task 3 — nomi dei topic dall'LLM (solo a partire dalle parole chiave)", 0.85)
            try:
                names = llm.name_topics(tm.words)
                if names:
                    tm.names = names
                    tm.params = {**tm.params, "nomi": f"llm:{llm.model}"}
            except Exception as exc:                   # noqa: BLE001 — restano i nomi dalle parole
                step(f"nomi dall'LLM non disponibili ({exc}): restano quelli dalle parole chiave", 0.86)
        W.write_all(out, assignments=list(zip(ids, tm.assignments)), topics=tm.rows())
        rep.tasks["topic_modeling"] = {
            "metodo": tm.method, "parametri": tm.params, "regola_assegnazione": tm.rule,
            "numero_topic": tm.n_topics, "outlier": sum(1 for a in tm.assignments if a == -1),
            "qualita": tm.quality, "punti_stimati": tm.points, "alternative": table, "scelta": tm.choice,
            "topic": [{"topic_id": t, "nome": n, "parole": w, "documenti": sum(1 for a in tm.assignments if a == t)}
                      for t, n, w in tm.rows()]}
        step("task 3 — controllo di stabilità con altri seed", 0.87)
        from app.reptech.core.rdi.topic_modeling import stability
        _diagnose("topic_modeling", lambda: {"stabilita": stability(test_texts, emb_cache.get("test"), tm,
                                                                    log=lambda m: step(m, 0.87))})
        tm_assign = [int(a) for a in tm.assignments]
        tm_topics = [[int(t), n, list(w)] for t, n, w in tm.rows()]
        _review("topic_modeling", 0.88, lambda: RV.tm_cases(ids, test_texts, tm.assignments, tm.words, tm.names,
                                                             RV.doc_vectors(test_texts, emb_cache.get("test")),
                                                             params))
    except Exception as exc:                           # noqa: BLE001
        tm_assign, tm_topics = [-1] * len(ids), []     # gli output completi seguono il ripiego dei CSV
        W.write_all(out, assignments=[(i, -1) for i in ids], topics=[])
        rep.tasks["topic_modeling"] = {"metodo": "RIPIEGO: tutti i post non assegnati (-1)", "errore": f"{exc}",
                                       "traceback": traceback.format_exc()[-2000:]}
        step(f"task 3 FALLITO ({exc}): ripiego tutti -1", 0.9)

    # --- revisione: casi incerti e output completi (vanno in colonne JSON del giro, non in report.json) --
    rationale = {"status": "off", "requested": 0, "received": 0}
    if llm is not None and cfg.review_rationale_timeout > 0:
        step("Motivazioni dell'LLM per i casi incerti", 0.90)
        rationale = RV.add_rationales(review_tasks, llm, cfg.review_rationale_timeout)
        step(f"Motivazioni ricevute: {rationale['received']} su {rationale['requested']}", 0.92)
    try:
        rep.review = {"version": 1, "params": asdict(params), "tasks": review_tasks, "rationale": rationale}
        json.dumps(rep.review, allow_nan=False)        # deve andare in una colonna JSON
    except Exception as exc:                           # noqa: BLE001 — la revisione non deve far perdere il giro
        rep.review = None
        step(f"casi incerti non salvabili ({type(exc).__name__}: {str(exc)[:200]}): giro senza revisione", 0.9)
    llm_info = getattr(llm, "info", None)
    try:                       # llm_info con le istruzioni (pochi KB): la metodologia rigenerata le riporta
        rep.predictions = {"ids": list(ids), "sentiment": list(sent_pred), "topic": [list(t) for t in topic_pred],
                           "tm_assign": tm_assign, "tm_topics": tm_topics,
                           "llm_info": json.loads(json.dumps(llm_info, default=str)) if isinstance(llm_info, dict) else None}
        json.dumps(rep.predictions, allow_nan=False)
    except Exception as exc:                           # noqa: BLE001
        rep.predictions = None
        step(f"output completi del modello non salvabili ({type(exc).__name__}: {str(exc)[:200]})", 0.9)

    # --- 6. validazione §7 ----------------------------------------------------------------------
    step("validazione dei file di consegna (§7)", 0.95)
    checks = V.check_all(out, ids, tax)
    rep.validation = [{"file": c.name, "ok": c.ok, "errori": c.errors, "avvisi": c.warnings, "stat": c.stats}
                      for c in checks]
    rep.ok = all(c.ok for c in checks) and not any("errore" in t for t in rep.tasks.values())
    rep.seconds = round(time.perf_counter() - t0, 1)
    step("fine", 1.0)
    dump = {k: v for k, v in asdict(rep).items() if k not in ("review", "predictions")}
    dump["modello_linguistico"] = llm_info if isinstance(llm_info, dict) else None    # istruzioni complete comprese
    (out / REPORT_FILE).write_text(json.dumps(dump, ensure_ascii=False, indent=2, default=str), "utf-8")
    from app.reptech.core.rdi.methodology import render
    md = render(rep, llm_info=getattr(llm, "info", None))
    (out / METHOD_FILE).write_text(md, "utf-8")
    try:  # il PDF è una comodità per la firma: se fallisce resta il Markdown, il giro non si perde
        from app.reptech.core.rdi.pdf import markdown_to_pdf
        (out / METHOD_PDF).write_bytes(markdown_to_pdf(md, title="Prova RDI - documentazione metodologica"))
    except Exception as e:  # noqa: BLE001
        log.warning("PDF della metodologia non generato: %s", e)
    return rep


def run_paths(train: str | Path, test: str | Path, taxonomy: str | Path, out_dir: str | Path,
              config: RunConfig | None = None, **kw) -> RunReport:
    tr, te, tx = Path(train), Path(test), Path(taxonomy)
    return run(Inputs(tr.read_bytes(), tr.name, te.read_bytes(), te.name, tx.read_bytes(), tx.name),
               out_dir, config, **kw)
