"""Prova generale dentro il prodotto: kit finti generati sul server, golden facoltativo con punteggio
nel giro, e un pulsante che accoda i kit A/B/C (più, a scelta, un giro con Foundry spento)."""
from __future__ import annotations

import pytest
from sqlalchemy.orm import sessionmaker

pytest.importorskip("sklearn")

from app.models import RdiRun  # noqa: E402
from app.reptech import rdi_jobs as J  # noqa: E402
from app.reptech.core.rdi import dataset as D  # noqa: E402
from app.reptech.core.rdi.kit import kit_files  # noqa: E402
from app.reptech.core.rdi.taxonomy import load_taxonomy  # noqa: E402
from app.reptech.worker import run_rdi_once  # noqa: E402

LOCAL_FAST = {"embedding_model": "", "sentiment_engine": "local", "topic_engine": "local", "tm_sizes": "3,5",
              "llm_topic_names": False}


@pytest.mark.parametrize("variant", ["A", "B", "C"])
def test_kit_files_are_readable_by_the_engine(variant):
    k = kit_files(variant, seed=3, n_train=40, n_test=30)
    assert set(k) == {"train", "test", "taxonomy", "golden"}
    tax = load_taxonomy(k["taxonomy"][1])
    assert len(D.load_training(D.read_table(k["train"][1], k["train"][0]), tax).records) == 40
    assert len(D.load_test(D.read_table(k["test"][1], k["test"][0])).ids) == 30
    assert len(D.load_golden(D.read_table(k["golden"][1], k["golden"][0]), tax).records) == 30


def test_run_with_golden_reports_points(db, db_engine, db_org_id):
    files = {k: v for k, v in kit_files("A", seed=3, n_train=60, n_test=40).items()}
    run = J.create_run(db, db_org_id, files=files, overrides=LOCAL_FAST, label="con golden", user=None)
    assert run.golden_name == "golden_test.csv" and run.golden_data
    assert run_rdi_once(sessionmaker(bind=db_engine)) is True
    db.expire_all()
    g = db.get(RdiRun, run.id).summary["golden"]
    assert 0 <= g["sentiment_punti"] <= 10 and 0 <= g["topic_punti"] <= 10
    assert {"macro_f1", "neg_precision", "neg_recall"} <= set(g["sentiment"])


def test_run_without_golden_has_no_score(db, db_engine, db_org_id):
    k = kit_files("A", seed=3, n_train=60, n_test=40)
    files = {x: k[x] for x in ("train", "test", "taxonomy")}
    run = J.create_run(db, db_org_id, files=files, overrides=LOCAL_FAST, label=None, user=None)
    run_rdi_once(sessionmaker(bind=db_engine))
    db.expire_all()
    assert db.get(RdiRun, run.id).summary.get("golden") is None


def test_bad_golden_does_not_fail_the_run(db, db_engine, db_org_id):
    k = kit_files("A", seed=3, n_train=60, n_test=40)
    files = {**{x: k[x] for x in ("train", "test", "taxonomy")}, "golden": ("golden.csv", b"\xff\xfe rotto")}
    run = J.create_run(db, db_org_id, files=files, overrides=LOCAL_FAST, label=None, user=None)
    run_rdi_once(sessionmaker(bind=db_engine))
    db.expire_all()
    r = db.get(RdiRun, run.id)
    assert r.status == "done" and "errore" in r.summary["golden"]


def test_rehearsal_queues_three_kits_and_optional_foundry_down(db, db_org_id):
    runs = J.create_rehearsal(db, db_org_id, foundry_down=True, user="a@b")
    assert [r.label for r in runs] == ["Prova generale · kit A (CSV ;)", "Prova generale · kit B (Excel)",
                                       "Prova generale · kit C (CSV , + JSON)",
                                       "Prova generale · Foundry spento (kit A)"]
    assert all(r.golden_data and r.status == "queued" for r in runs)
    assert runs[-1].config["llm_model"] == "azure/prova-spento"
    assert runs[-1].config["azure_api_base"].endswith(".invalid")
    assert all(r.config["llm_model"] == J.DEFAULTS["llm_model"] for r in runs[:3])
    assert len(J.create_rehearsal(db, db_org_id, foundry_down=False, user=None)) == 3


def test_api_golden_upload_and_rehearsal(client, db):
    k = kit_files("A", seed=3, n_train=60, n_test=40)
    files = {x: (k[x][0], k[x][1]) for x in ("train", "test", "taxonomy", "golden")}
    r = client.post("/rdi/runs", files=files)
    assert r.status_code == 202, r.text
    assert r.json()["has_golden"] is True
    r = client.post("/rdi/rehearsal", json={"foundry_down": False})
    assert r.status_code == 202 and len(r.json()["runs"]) == 3
    assert client.get("/rdi/runs").json()[0]["label"].startswith("Prova generale")


def test_inline_mode_drains_the_whole_queue(monkeypatch):
    """RDI_INLINE (sviluppo): la prova generale accoda 4 giri, il thread deve eseguirli tutti."""
    from app.api import rdi as api
    calls = []
    monkeypatch.setattr("app.reptech.worker.run_rdi_once", lambda sf: calls.append(1) or len(calls) < 4)

    class SyncThread:
        def __init__(self, target, daemon):
            self.target = target

        def start(self):
            self.target()
    monkeypatch.setattr(api.threading, "Thread", SyncThread)
    api._spawn_inline()
    assert len(calls) == 4                      # 3 giri eseguiti + la chiamata che trova la coda vuota
