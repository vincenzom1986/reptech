"""CLI RepTech ml:  cd ml && python -m reptech_ml.cli <gruppo> <comando> …"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys


def _salt() -> bytes:
    s = os.environ.get("REPTECH_PSEUDO_SALT", "")
    if not s:
        sys.exit("REPTECH_PSEUDO_SALT non impostato: serve un salt segreto per pseudonimizzare gli autori")
    return s.encode()


def _cmd_corpus_build(a) -> None:
    from reptech_ml.corpus import build_corpus, stratified_sample, write_jsonl
    from reptech_ml.dictionaries import load_entities

    paths = sorted(p for pat in a.inputs for p in glob.glob(pat))
    if not paths:
        sys.exit("nessun file di input")
    recs, stats = build_corpus(paths, load_entities(a.dict_enti), salt=_salt())
    if a.sample:
        recs = stratified_sample(recs, a.sample, neg_oversample=a.neg_oversample, seed=a.seed)
    write_jsonl(recs, a.out)
    stats["written"] = len(recs)
    print(json.dumps(stats, indent=2))


def _cmd_label_distill(a) -> None:
    from reptech_ml.corpus import read_jsonl
    from reptech_ml.dictionaries import load_topics
    from reptech_ml.labeling.distill import LiteLLMLabeler, distill

    recs = read_jsonl(a.corpus)
    if a.limit:
        recs = recs[:a.limit]
    labelers = [LiteLLMLabeler(m.strip(), batch_size=a.batch_size) for m in a.labelers.split(",") if m.strip()]
    print(json.dumps(distill(recs, labelers, load_topics(a.dict_tematico), a.out_dir), indent=2))


def _cmd_label_merge(a) -> None:
    from dataclasses import asdict
    from pathlib import Path

    from reptech_ml.labeling.distill import merge, read_labels

    examples, review = merge(read_labels(a.a), read_labels(a.b))
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(json.dumps(asdict(e), ensure_ascii=False) + "\n" for e in examples), encoding="utf-8")
    Path(a.review).write_text("".join(u + "\n" for u in review), encoding="utf-8")
    full = sum(e.weight == 1.0 for e in examples)
    print(json.dumps({"examples": len(examples), "full_agreement": full, "review": len(review)}, indent=2))


def _cmd_golden_sample(a) -> None:
    from reptech_ml.corpus import read_jsonl, write_jsonl
    from reptech_ml.golden import sample_golden

    distilled = {}
    with open(a.distilled, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                d = json.loads(line)
                distilled[d["uid"]] = d["sentiment"]
    sample = sample_golden(read_jsonl(a.corpus), distilled, a.n, seed=a.seed)
    write_jsonl(sample, a.out)
    print(json.dumps({"sampled": len(sample),
                      "post": sum(r.source_type == "post" for r in sample)}, indent=2))


def _cmd_golden_sheets(a) -> None:
    from pathlib import Path

    from reptech_ml.corpus import read_jsonl
    from reptech_ml.dictionaries import load_topics
    from reptech_ml.golden import write_annotation_sheet

    recs, topics = read_jsonl(a.sample), load_topics(a.dict_tematico)
    for name in (x.strip() for x in a.annotators.split(",") if x.strip()):
        write_annotation_sheet(recs, topics, Path(a.out_dir) / f"annotazione_{name}.xlsx", name)
        print(f"annotazione_{name}.xlsx: {len(recs)} righe")


def _cmd_golden_agreement(a) -> None:
    from reptech_ml.dictionaries import load_topics
    from reptech_ml.golden import agreement, read_annotation_sheet

    topics = load_topics(a.dict_tematico)
    print(json.dumps(agreement(read_annotation_sheet(a.a, topics), read_annotation_sheet(a.b, topics)),
                     indent=2, ensure_ascii=False))


def _cmd_golden_adjudicate(a) -> None:
    from reptech_ml.corpus import read_jsonl
    from reptech_ml.dictionaries import load_topics
    from reptech_ml.golden import adjudication_sheet, read_annotation_sheet

    topics = load_topics(a.dict_tematico)
    recs = {r.uid: r for r in read_jsonl(a.sample)}
    n = adjudication_sheet(read_annotation_sheet(a.a, topics), read_annotation_sheet(a.b, topics),
                           recs, topics, a.out)
    print(f"{n} disaccordi da risolvere in {a.out}")


def _cmd_golden_finalize(a) -> None:
    from pathlib import Path

    from reptech_ml.corpus import read_jsonl
    from reptech_ml.dictionaries import load_topics
    from reptech_ml.golden import finalize, read_annotation_sheet, write_gold

    topics = load_topics(a.dict_tematico)
    recs = {r.uid: r for r in read_jsonl(a.sample)}
    adj = read_annotation_sheet(a.adjudicated, topics) if a.adjudicated else {}
    tune, test = finalize(read_annotation_sheet(a.a, topics), read_annotation_sheet(a.b, topics),
                          adj, recs, tune_size=a.tune_size, seed=a.seed)
    write_gold(tune, Path(a.out_dir) / "tune.xlsx")
    write_gold(test, Path(a.out_dir) / "test.xlsx")
    print(json.dumps({"tune": len(tune), "test": len(test)}, indent=2))


def _cmd_eval_run(a) -> None:
    from dataclasses import asdict

    from reptech_ml.baselines import make_predictor
    from reptech_ml.eval.harness import run

    pred = make_predictor(a.task, a.model, dict_tematico=a.dict_tematico)
    res = run(a.input, a.output, pred, gold_col=a.gold_col or None, report_path=a.report or None,
              bootstrap=a.bootstrap)
    d = asdict(res)
    d["texts_per_second"] = round(res.texts_per_second, 1)
    print(json.dumps(d, indent=2, ensure_ascii=False, default=str))


def _cmd_eval_rdi(a) -> None:
    from reptech_ml.baselines import make_predictor
    from reptech_ml.eval.harness import simulate_rdi

    specs = {"sentiment": a.sentiment, "topic_rules": a.topic_rules, "topic_unsup": a.topic_unsup}
    preds = {t: make_predictor(t, s, dict_tematico=a.dict_tematico) for t, s in specs.items() if s}
    rep = simulate_rdi(a.golden, preds, a.out_dir, budget_minutes=a.budget_minutes, bootstrap=a.bootstrap)
    print(json.dumps(rep.summary(), indent=2, ensure_ascii=False))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="reptech_ml")
    groups = p.add_subparsers(dest="group", required=True)

    corpus = groups.add_parser("corpus").add_subparsers(dest="cmd", required=True)
    b = corpus.add_parser("build", help="export.csv di research-insight → corpus JSONL")
    b.add_argument("--dict-enti", required=True)
    b.add_argument("--in", dest="inputs", nargs="+", required=True, help="file o glob CSV")
    b.add_argument("--out", required=True)
    b.add_argument("--sample", type=int, default=0, help="campione stratificato (0 = tutto)")
    b.add_argument("--neg-oversample", type=float, default=2.0)
    b.add_argument("--seed", type=int, default=13)
    b.set_defaults(func=_cmd_corpus_build)

    label = groups.add_parser("label").add_subparsers(dest="cmd", required=True)
    d = label.add_parser("distill", help="etichettatura LLM (append-only, riprendibile)")
    d.add_argument("--corpus", required=True)
    d.add_argument("--dict-tematico", required=True)
    d.add_argument("--labelers", required=True, help="modelli LiteLLM separati da virgola")
    d.add_argument("--out-dir", default="data/labels")
    d.add_argument("--batch-size", type=int, default=10)
    d.add_argument("--limit", type=int, default=0)
    d.set_defaults(func=_cmd_label_distill)
    m = label.add_parser("merge", help="unisce due etichettatori → training + coda di revisione")
    m.add_argument("--a", required=True)
    m.add_argument("--b", required=True)
    m.add_argument("--out", required=True)
    m.add_argument("--review", required=True)
    m.set_defaults(func=_cmd_label_merge)

    golden = groups.add_parser("golden").add_subparsers(dest="cmd", required=True)
    gs = golden.add_parser("sample", help="campione stratificato per il golden set")
    gs.add_argument("--corpus", required=True)
    gs.add_argument("--distilled", required=True, help="output di `label merge` (uid → sentiment)")
    gs.add_argument("--n", type=int, default=1500)
    gs.add_argument("--seed", type=int, default=7)
    gs.add_argument("--out", required=True)
    gs.set_defaults(func=_cmd_golden_sample)
    gh = golden.add_parser("sheets", help="un foglio xlsx per annotatore")
    gh.add_argument("--sample", required=True)
    gh.add_argument("--dict-tematico", required=True)
    gh.add_argument("--annotators", required=True, help="nomi separati da virgola")
    gh.add_argument("--out-dir", required=True)
    gh.set_defaults(func=_cmd_golden_sheets)
    ga = golden.add_parser("agreement", help="accordo tra i due annotatori (κ)")
    for c in (ga,):
        c.add_argument("--a", required=True)
        c.add_argument("--b", required=True)
        c.add_argument("--dict-tematico", required=True)
    ga.set_defaults(func=_cmd_golden_agreement)
    gj = golden.add_parser("adjudicate", help="foglio con i soli disaccordi per l'esperto")
    gj.add_argument("--a", required=True)
    gj.add_argument("--b", required=True)
    gj.add_argument("--dict-tematico", required=True)
    gj.add_argument("--sample", required=True)
    gj.add_argument("--out", required=True)
    gj.set_defaults(func=_cmd_golden_adjudicate)
    gf = golden.add_parser("finalize", help="gold definitivo + split tune/test")
    gf.add_argument("--a", required=True)
    gf.add_argument("--b", required=True)
    gf.add_argument("--adjudicated", default="")
    gf.add_argument("--dict-tematico", required=True)
    gf.add_argument("--sample", required=True)
    gf.add_argument("--tune-size", type=int, default=1000)
    gf.add_argument("--seed", type=int, default=7)
    gf.add_argument("--out-dir", required=True)
    gf.set_defaults(func=_cmd_golden_finalize)

    ev = groups.add_parser("eval").add_subparsers(dest="cmd", required=True)
    er = ev.add_parser("run", help="Excel → Excel (playground batch / valutazione)")
    er.add_argument("--task", required=True, choices=["sentiment", "topic_rules", "topic_unsup"])
    er.add_argument("--model", required=True, help="llm:<modello> | rules | bertopic[:<embedding>]")
    er.add_argument("--dict-tematico", default=None)
    er.add_argument("--gold-col", default="")
    er.add_argument("--report", default="")
    er.add_argument("--bootstrap", type=int, default=0)
    er.add_argument("input")
    er.add_argument("output")
    er.set_defaults(func=_cmd_eval_run)
    rd = ev.add_parser("rdi", help="simulazione della prova RDI sul golden test")
    rd.add_argument("--golden", required=True)
    rd.add_argument("--sentiment", default="", help="es. llm:anthropic/claude-sonnet-4-6")
    rd.add_argument("--topic-rules", default="", help="rules")
    rd.add_argument("--topic-unsup", default="", help="bertopic[:<embedding>]")
    rd.add_argument("--dict-tematico", default=None)
    rd.add_argument("--budget-minutes", type=float, default=30)
    rd.add_argument("--bootstrap", type=int, default=200)
    rd.add_argument("--out-dir", required=True)
    rd.set_defaults(func=_cmd_eval_rdi)
    return p


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    args.func(args)


if __name__ == "__main__":  # pragma: no cover
    main()
