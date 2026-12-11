"""Prova RDI da riga di comando: stesso motore della sezione «Valutazione su dataset».

Vive nel backend così è anche nell'immagine del worker ML (piano B sul worker Azure):

    python -m app.reptech.rdi_cli run --train T --test X --taxonomy J --out D [--org ID] [--no-embedding]
    python -m app.reptech.rdi_cli rerun --run ID [--local-only] [--no-embedding]   # giro già caricato dall'interfaccia
    python -m app.reptech.rdi_cli validate --out D --test X --taxonomy J
    python -m app.reptech.rdi_cli score --out D --golden G --taxonomy J      # solo prove interne

`--org ID` usa la configurazione e la chiave LLM salvate nella pagina Configurazione dell'organizzazione
(cifrata nel DB: serve la stessa APP_ENCRYPTION_KEY dell'api, che il worker ha). Senza `--org` il DB non
si apre: chiavi LLM solo dalle variabili d'ambiente. `python -m reptech_ml.rdi` resta un alias.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from app.reptech.core.rdi import dataset as D
from app.reptech.core.rdi import metrics as M
from app.reptech.core.rdi import validate as V
from app.reptech.core.rdi import writer as W
from app.reptech.core.rdi.runner import DEFAULT_EMBEDDING, RunConfig, run_paths
from app.reptech.core.rdi.taxonomy import load_taxonomy


def _print_checks(checks) -> bool:
    ok = True
    for c in checks:
        print(f"  {'OK ' if c.ok else 'ERR'} {c.name} {c.stats}")
        for e in c.errors[:20]:
            print(f"      ✗ {e}")
        for w in c.warnings[:10]:
            print(f"      ! {w}")
        ok &= c.ok
    return ok


def _session():
    from app.db import SessionLocal
    return SessionLocal()


def _org_config(a):
    """Configurazione salvata dell'organizzazione + LLM con la chiave risolta (come il job del prodotto).
    Le opzioni passate esplicitamente in riga di comando prevalgono."""
    from dataclasses import replace

    from app.reptech import rdi_jobs as J
    with _session() as db:
        values = J.get_settings(db, a.org)
        if a.llm_model:
            values["llm_model"] = a.llm_model
        for k in ("sentiment_engine", "topic_engine"):
            if getattr(a, k):
                values[k] = getattr(a, k)
        llm = None
        if values.get("llm_model"):
            try:
                llm = J.build_llm(db, a.org, values)
            except Exception as e:  # noqa: BLE001 — come nel prodotto: si va avanti con i motori locali
                print(f"LLM {values['llm_model']} non utilizzabile ({type(e).__name__}: {e}): "
                      "si procede con i motori locali.", flush=True)
                values["sentiment_engine"] = values["topic_engine"] = "local"
                values["llm_topic_names"] = False
    cfg = J.run_config(values)
    if a.no_embedding:
        cfg = replace(cfg, embedding_model=None)
    if a.seed is not None:
        cfg = replace(cfg, seed=a.seed)
    if llm is None:  # niente LLM dal DB: il runner non deve crearne uno con le chiavi d'ambiente
        cfg = replace(cfg, llm_model=None, llm_topic_names=False)
    return cfg, llm


def cmd_run(a) -> int:
    llm = None
    if a.org is not None:
        cfg, llm = _org_config(a)
        print(f"Configurazione dell'organizzazione {a.org}: LLM {cfg.llm_model or 'nessuno'}, "
              f"sentiment {cfg.sentiment_engine}, topic {cfg.topic_engine}, embedding {cfg.embedding_model or 'nessuno'}",
              flush=True)
    else:
        cfg = RunConfig(embedding_model=None if a.no_embedding else a.embedding,
                        seed=42 if a.seed is None else a.seed,
                        unclassified_mode=a.unclassified_mode, llm_model=a.llm_model,
                        sentiment_engine=a.sentiment_engine or "auto", topic_engine=a.topic_engine or "auto")
    rep = run_paths(a.train, a.test, a.taxonomy, a.out, cfg, llm=llm,
                    progress=lambda msg, f: print(f"[{f * 100:5.1f}%] {msg}", flush=True))
    print(f"\nDurata {rep.seconds}s — file in {a.out}")
    for k, v in rep.tasks.items():
        print(f"  {k}: {v.get('motore') or v.get('metodo')}  punti stimati {v.get('punti_cv', v.get('punti_stimati'))}"
              + (f"  ERRORE: {v['errore']}" if v.get("errore") else ""))
    print("Controlli §7:")
    for v in rep.validation:
        print(f"  {'OK ' if v['ok'] else 'ERR'} {v['file']} {v['stat']}")
        for e in v["errori"][:20]:
            print(f"      ✗ {e}")
    return 0 if rep.ok else 1


def cmd_rerun(a) -> int:
    """Esegue dalla shell (es. `az containerapp exec` sul worker) un giro già caricato dall'interfaccia,
    con lo stesso codice del job: avanzamento, registro, zip e download restano nella pagina del giro."""
    from app.models import RdiRun
    from app.reptech import rdi_jobs as J
    overrides: dict = {}
    if a.local_only:
        overrides.update(sentiment_engine="local", topic_engine="local", llm_topic_names=False, llm_model="")
    if a.no_embedding:
        overrides["embedding_model"] = ""
    with _session() as db:
        run = db.get(RdiRun, a.run)
        if run is None:
            print(f"Giro {a.run} inesistente.")
            return 2
        run.config = {**(run.config or {}), **overrides}
        run.status, run.started_at, run.finished_at = "running", J._now(), None   # il worker non lo reclama
        run.result_zip, run.summary, run.error = None, None, None
        run.progress = {"stage": "avvio da riga di comando", "frac": 0.0, "log": []}
        db.commit()
    print(f"Giro {a.run}: avvio (opzioni forzate: {overrides or 'nessuna'})…", flush=True)
    status = J.process(_session, a.run)
    with _session() as db:
        run = db.get(RdiRun, a.run)
        print(f"Esito: {status}" + (f" — {run.error}" if run.error else ""))
        for line in (run.progress or {}).get("log", [])[-15:]:
            print("  " + line)
    return 0 if status == "done" else 1


def cmd_validate(a) -> int:
    tax = load_taxonomy(Path(a.taxonomy).read_bytes())
    ids = D.load_test(D.read_path(a.test)).ids
    return 0 if _print_checks(V.check_all(a.out, ids, tax)) else 1


def cmd_score(a) -> int:
    tax = load_taxonomy(Path(a.taxonomy).read_bytes())
    gold = {r.id: r for r in D.load_golden(D.read_path(a.golden), tax).records}
    pred = D.load_golden(D.read_path(Path(a.out) / W.CLASSIFICATION_FILE), tax,
                         {"id": "id", "text": None, "sentiment": "sentiment", "topic": "topic"}).records
    ids = [p.id for p in pred if p.id in gold]
    ms = M.sentiment_metrics([gold[i].sentiment for i in ids], [p.sentiment for p in pred if p.id in gold])
    mt = M.topic_metrics([gold[i].topics for i in ids], [p.topics for p in pred if p.id in gold], tax.names)
    from app.reptech.core.rdi.local import sentiment_points, topic_points
    out = {"sentiment": {k: round(v, 2) for k, v in ms.items() if isinstance(v, float)},
           "sentiment_punti": sentiment_points(ms),
           "topic": {k: round(v, 2) for k, v in mt.items() if isinstance(v, float)},
           "topic_punti": topic_points(mt), "topic_punti_ur_letterale": topic_points(mt, "literal")}
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="app.reptech.rdi_cli", description="Prova RDI: sentiment, topic analysis, topic modeling")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="esegue i tre task e scrive i CSV di consegna")
    r.add_argument("--train", required=True)
    r.add_argument("--test", required=True)
    r.add_argument("--taxonomy", required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--embedding", default=DEFAULT_EMBEDDING)
    r.add_argument("--no-embedding", action="store_true", help="solo TF-IDF (nessun modello da caricare)")
    r.add_argument("--seed", type=int, default=None, help="default 42 (o quello salvato con --org)")
    r.add_argument("--unclassified-mode", choices=["gold_positive", "literal"], default="gold_positive")
    r.add_argument("--llm-model", default=None, help="id LiteLLM, es. azure/<deployment> (assente = solo locali)")
    r.add_argument("--sentiment-engine", choices=["auto", "local", "llm"], default=None, help="default auto")
    r.add_argument("--topic-engine", choices=["auto", "local", "llm"], default=None, help="default auto")
    r.add_argument("--org", type=int, default=None,
                   help="id organizzazione: configurazione e chiave LLM salvate nel prodotto (piano B sul worker)")
    r.set_defaults(fn=cmd_run)
    rr = sub.add_parser("rerun", help="esegue un giro già caricato dall'interfaccia (piano B sul worker)")
    rr.add_argument("--run", type=int, required=True, help="id del giro (pagina «Giri»)")
    rr.add_argument("--local-only", action="store_true", help="solo motori locali, nessuna chiamata LLM")
    rr.add_argument("--no-embedding", action="store_true", help="solo TF-IDF + NMF, nessun modello da caricare")
    rr.set_defaults(fn=cmd_rerun)
    v = sub.add_parser("validate", help="controlli §7 sui CSV già scritti")
    v.add_argument("--out", required=True)
    v.add_argument("--test", required=True)
    v.add_argument("--taxonomy", required=True)
    v.set_defaults(fn=cmd_validate)
    s = sub.add_parser("score", help="misura i CSV contro un golden (solo prove interne)")
    s.add_argument("--out", required=True)
    s.add_argument("--golden", required=True)
    s.add_argument("--taxonomy", required=True)
    s.set_defaults(fn=cmd_score)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
