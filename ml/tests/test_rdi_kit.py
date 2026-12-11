"""I kit finti della prova RDI si leggono tutti con il riconoscimento automatico del core."""
import pytest

from app.reptech.core.rdi import dataset as D
from app.reptech.core.rdi.taxonomy import load_taxonomy
from reptech_ml.rdi_kit import build_kit


@pytest.mark.parametrize("variant", ["A", "B", "C"])
def test_kit_variants_load_without_configuration(tmp_path, variant):
    files = build_kit(tmp_path, variant, n_train=60, n_test=40)
    tax = load_taxonomy(files["taxonomy"].read_bytes())
    assert len(tax.names) == 17 and tax.summary()["con_propagazione"] == 7
    train = D.load_training(D.read_path(files["train"]), tax)
    test = D.load_test(D.read_path(files["test"]))
    gold = D.load_golden(D.read_path(files["golden"]), tax)
    assert gold.columns["text"] is None
    assert len(train.records) == 60 and len(test.records) == 40
    assert train.issues == [] and test.issues == [] and gold.issues == []
    assert set(test.ids) == set(gold.ids)
    assert {r.sentiment for r in train.records} <= {"positivo", "negativo", "neutro"}
    assert any(r.topics == [] for r in train.records + gold.records)
    for r in gold.records:                                   # il golden finto rispetta la propagazione
        assert tax.violations(r.topics) == []
