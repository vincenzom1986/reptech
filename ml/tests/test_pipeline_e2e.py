"""Pipeline completa su dati sintetici: export → corpus → distillazione → golden → harness → RDI."""
import json
from pathlib import Path

from openpyxl import load_workbook

from reptech_ml.cli import main
from reptech_ml.corpus import read_jsonl
from reptech_ml.dictionaries import load_entities, load_topics
from reptech_ml.eval.harness import simulate_rdi
from reptech_ml.eval.predictors import FakePredictor
from reptech_ml.baselines.rules_topics import RulesTopicBaseline
from reptech_ml.labeling.distill import FakeLabeler, distill, labels_path
from reptech_ml.synthetic import synthetic_export

DATA = Path(__file__).resolve().parents[1] / "data"
ENTI, TEM = DATA / "dizionario_enti_proxy.json", DATA / "dizionario_tematico_proxy.json"


def _fill_sheet(path, fn):
    wb = load_workbook(path)
    ws = wb["Annotazione"]
    for row in range(2, ws.max_row + 1):
        text, src = ws.cell(row=row, column=3).value, ws.cell(row=row, column=2).value
        sent, topic = fn(text)
        ws.cell(row=row, column=4, value=sent)
        ws.cell(row=row, column=5, value=topic)
        ws.cell(row=row, column=7, value="sì" if src == "post" else None)
    wb.save(path)


def _guess(text):
    t = text.lower()
    sent = ("fortemente negativo" if "denuncio" in t or "vergogna" in t else
            "negativo" if "pazienza" in t or "deludente" in t else
            "fortemente positivo" if "eccezionale" in t or "di cuore" in t else
            "positivo" if "grazie" in t or "bene" in t else "neutro")
    return sent


def test_full_pipeline(tmp_path, monkeypatch, capsys):
    topics, ents = load_topics(TEM), load_entities(ENTI)
    export = synthetic_export(tmp_path / "raw" / "export.csv", ents, topics, n=400, seed=1)

    monkeypatch.setenv("REPTECH_PSEUDO_SALT", "e2e")
    corpus = tmp_path / "corpus.jsonl"
    main(["corpus", "build", "--dict-enti", str(ENTI), "--in", str(export), "--out", str(corpus)])
    stats = json.loads(capsys.readouterr().out)
    assert stats["kept"] > 300
    recs = read_jsonl(corpus)
    assert all("Banca Esempio" not in r.text_masked for r in recs)

    rules = RulesTopicBaseline(topics)
    fn = lambda r: (_guess(r.text_masked), (rules.classify(r.text_masked)[0],), None)
    labels_dir = tmp_path / "labels"
    distill(recs, [FakeLabeler("llm-a", fn), FakeLabeler("llm-b", fn)], topics, labels_dir)
    main(["label", "merge", "--a", str(labels_path(labels_dir, "llm-a")),
          "--b", str(labels_path(labels_dir, "llm-b")), "--out", str(tmp_path / "train.jsonl"),
          "--review", str(tmp_path / "review.txt")])
    capsys.readouterr()

    common = ["--dict-tematico", str(TEM)]
    main(["golden", "sample", "--corpus", str(corpus), "--distilled", str(tmp_path / "train.jsonl"),
          "--n", "100", "--out", str(tmp_path / "golden" / "sample.jsonl")])
    main(["golden", "sheets", "--sample", str(tmp_path / "golden" / "sample.jsonl"), "--annotators", "a,b",
          "--out-dir", str(tmp_path / "golden")] + common)
    for who in "ab":
        _fill_sheet(tmp_path / "golden" / f"annotazione_{who}.xlsx",
                    lambda t: (_guess(t), rules.classify(t)[0].replace("__none__", "nessuno")))
    capsys.readouterr()
    main(["golden", "finalize", "--a", str(tmp_path / "golden" / "annotazione_a.xlsx"),
          "--b", str(tmp_path / "golden" / "annotazione_b.xlsx"), "--sample",
          str(tmp_path / "golden" / "sample.jsonl"), "--tune-size", "60",
          "--out-dir", str(tmp_path / "golden")] + common)
    split = json.loads(capsys.readouterr().out)
    assert split["tune"] + split["test"] == 100

    sentiment = FakePredictor("sentiment", lambda t, e: {
        "sentiment": _guess(t), "score": {"fortemente negativo": -0.8, "negativo": -0.4, "neutro": 0.0,
                                          "positivo": 0.4, "fortemente positivo": 0.8}[_guess(t)]})
    rep = simulate_rdi(tmp_path / "golden" / "test.xlsx",
                       {"sentiment": sentiment, "topic_rules": rules}, tmp_path / "rdi", bootstrap=20)
    s = rep.summary()
    # le etichette sintetiche sono generate dalle stesse regole → punteggio pieno atteso
    assert s["punti"] == {"sentiment": 10.0, "topic_rules": 10.0}
    assert s["soglia_6"] and s["entro_budget"]

    main(["eval", "run", "--task", "topic_rules", "--model", "rules", "--gold-col", "topic_atteso",
          str(tmp_path / "golden" / "test.xlsx"), str(tmp_path / "out.xlsx")] + common)
    assert json.loads(capsys.readouterr().out)["requirement_points"] == 10.0


def test_synthetic_reptech_export_has_threads(tmp_path):
    import csv
    from reptech_ml.synthetic import REPTECH_HEADER, synthetic_reptech_export
    p = synthetic_reptech_export(tmp_path / "d.csv", load_entities(DATA / "demo" / "enti_demo.json"), 200, seed=1)
    rows = list(csv.DictReader(open(p, encoding="utf-8")))
    assert list(rows[0]) == REPTECH_HEADER
    ids = {r["Id"] for r in rows}
    replies = [r for r in rows if r["Parent Post Id"]]
    assert replies and all(r["Parent Post Id"] in ids for r in replies)
    assert any(r["Channel"] == "News" and r["Title"] for r in rows)
    assert max(r["Date"] for r in rows) < "2026-09-21"
    news = [r for r in rows if r["Channel"] == "News"]
    assert any(r["Title"] == "Rassegna stampa del giorno" for r in news)          # da escludere
    keys = [(r["Title"], r["Message"]) for r in news]
    assert len(keys) > len(set(keys))                                             # duplicati tra testate
