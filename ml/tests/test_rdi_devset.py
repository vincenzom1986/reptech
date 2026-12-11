"""Generatore del set di sviluppo realistico con un LLM finto."""
import json

from app.reptech.core.rdi import dataset as D
from app.reptech.core.rdi.taxonomy import load_taxonomy
from reptech_ml.rdi_devset import generate, write_kit
from reptech_ml.rdi_kit import build_kit


def fake(messages):
    req = json.loads(messages[1]["content"].split("POST DA SCRIVERE:\n")[1])
    return json.dumps([{"i": r["i"], "testo": f"post {r['i']} su {r['topic']} ({r['sentiment'][:20]})"} for r in req])


def test_generate_and_write_a_loadable_kit(tmp_path):
    kit = build_kit(tmp_path / "base", "B", n_train=10, n_test=10)
    tb = kit["taxonomy"].read_bytes()
    tax = load_taxonomy(tb)
    rows = generate(tax, 30, fake, batch_size=7, concurrency=2)
    assert len(rows) == 30
    assert all(tax.violations(r["topics"]) == [] for r in rows)       # specifiche già chiuse
    files = write_kit(rows, tb, tmp_path / "dev")
    train = D.load_training(D.read_path(files["train"]), tax)
    gold = D.load_golden(D.read_path(files["golden"]), tax)
    assert len(train.records) == 10 and len(gold.records) == 20
    assert train.issues == [] and gold.issues == []


def test_bad_batches_are_dropped_not_mislabelled(tmp_path):
    kit = build_kit(tmp_path / "base", "A", n_train=10, n_test=10)
    tax = load_taxonomy(kit["taxonomy"].read_bytes())
    rows = generate(tax, 16, lambda m: '[{"i": 1, "testo": "solo uno"}]', batch_size=8, concurrency=1)
    assert rows == []
