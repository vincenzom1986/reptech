"""CLI della prova RDI (stesso motore dell'applicazione: `app.reptech.core.rdi`).

    python -m reptech_ml.rdi run --train T --test X --taxonomy J --out D [--no-embedding]
    python -m reptech_ml.rdi validate --out D --test X --taxonomy J
    python -m reptech_ml.rdi score --out D --golden G --taxonomy J      # solo prove interne

Funziona senza rete se il modello di embedding è già nella cache (HF_HUB_OFFLINE=1).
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


def cmd_run(a) -> int:
    cfg = RunConfig(embedding_model=None if a.no_embedding else a.embedding, seed=a.seed,
                    unclassified_mode=a.unclassified_mode, llm_model=a.llm_model,
                    sentiment_engine=a.sentiment_engine, topic_engine=a.topic_engine)
    rep = run_paths(a.train, a.test, a.taxonomy, a.out, cfg,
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
    ap = argparse.ArgumentParser(prog="reptech_ml.rdi", description="Prova RDI: sentiment, topic analysis, topic modeling")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="esegue i tre task e scrive i CSV di consegna")
    r.add_argument("--train", required=True)
    r.add_argument("--test", required=True)
    r.add_argument("--taxonomy", required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--embedding", default=DEFAULT_EMBEDDING)
    r.add_argument("--no-embedding", action="store_true", help="solo TF-IDF (nessun modello da caricare)")
    r.add_argument("--seed", type=int, default=42)
    r.add_argument("--unclassified-mode", choices=["gold_positive", "literal"], default="gold_positive")
    r.add_argument("--llm-model", default=None, help="id LiteLLM, es. azure/<deployment> (assente = solo locali)")
    r.add_argument("--sentiment-engine", choices=["auto", "local", "llm"], default="auto")
    r.add_argument("--topic-engine", choices=["auto", "local", "llm"], default="auto")
    r.set_defaults(fn=cmd_run)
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
