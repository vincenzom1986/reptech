"""Esecuzione completa della prova RDI sui kit finti (TF-IDF + NMF: niente modelli da scaricare)."""
import json

import pytest

pytest.importorskip("sklearn")

from app.reptech.core.rdi import writer as W  # noqa: E402
from reptech_ml.rdi import main  # noqa: E402
from reptech_ml.rdi_kit import build_kit  # noqa: E402


@pytest.mark.parametrize("variant", ["A", "B", "C"])
def test_cli_run_produces_valid_deliverables(tmp_path, variant):
    kit = build_kit(tmp_path / "kit", variant, n_train=120, n_test=80)
    out = tmp_path / "out"
    rc = main(["run", "--train", str(kit["train"]), "--test", str(kit["test"]), "--taxonomy",
               str(kit["taxonomy"]), "--out", str(out), "--no-embedding"])
    assert rc == 0
    for f in (W.CLASSIFICATION_FILE, W.ASSIGNMENTS_FILE, W.TOPICS_FILE, "report.json", "metodologia.md"):
        assert (out / f).exists(), f
    rep = json.loads((out / "report.json").read_text("utf-8"))
    assert rep["ok"] and all(v["ok"] for v in rep["validation"])
    assert rep["tasks"]["topic_modeling"]["metodo"] == "nmf"            # senza embedding → ripiego NMF
    assert "Task 3 — Topic Modeling" in (out / "metodologia.md").read_text("utf-8")
    assert main(["validate", "--out", str(out), "--test", str(kit["test"]), "--taxonomy", str(kit["taxonomy"])]) == 0


def test_task_failure_falls_back_and_other_files_still_valid(tmp_path, monkeypatch):
    from app.reptech.core.rdi import local as L
    kit = build_kit(tmp_path / "kit", "A", n_train=60, n_test=40)

    def boom(*a, **k):
        raise RuntimeError("guasto simulato")
    monkeypatch.setattr(L, "train_topics", boom)
    out = tmp_path / "out"
    rc = main(["run", "--train", str(kit["train"]), "--test", str(kit["test"]), "--taxonomy",
               str(kit["taxonomy"]), "--out", str(out), "--no-embedding"])
    assert rc == 1                                                     # segnalato…
    rep = json.loads((out / "report.json").read_text("utf-8"))
    assert "RIPIEGO" in rep["tasks"]["topic_analysis"]["motore"]
    assert all(v["ok"] for v in rep["validation"])                     # …ma i file sono comunque validi
    lines = (out / W.CLASSIFICATION_FILE).read_text("utf-8").splitlines()
    assert len(lines) == 41 and all(ln.endswith(';""') for ln in lines[1:])
