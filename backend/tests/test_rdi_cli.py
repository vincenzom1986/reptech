"""Piano B dentro l'immagine del worker: `python -m app.reptech.rdi_cli run …` (stesso motore del prodotto).

Con `--org` usa la configurazione e la chiave LLM salvate nella pagina Configurazione (cifrata nel DB),
così sul worker Azure il piano B non dipende da variabili d'ambiente."""
from __future__ import annotations

import json

import pytest
from sqlalchemy.orm import sessionmaker

pytest.importorskip("sklearn")

from app.reptech import rdi_cli  # noqa: E402
from app.reptech import rdi_jobs as J  # noqa: E402
from tests.test_rdi_product import LOCAL_ONLY, TAX, _test, _train  # noqa: E402


def _kit(tmp_path):
    (tmp_path / "train.csv").write_bytes(_train())
    (tmp_path / "test.csv").write_bytes(_test())
    (tmp_path / "tax.json").write_bytes(TAX)
    return ["--train", str(tmp_path / "train.csv"), "--test", str(tmp_path / "test.csv"),
            "--taxonomy", str(tmp_path / "tax.json"), "--out", str(tmp_path / "out")]


def test_run_without_org_never_touches_the_database(tmp_path, monkeypatch):
    def no_db():
        raise AssertionError("senza --org la CLI non deve aprire il DB")
    monkeypatch.setattr(rdi_cli, "_session", no_db)
    assert rdi_cli.main(["run", *_kit(tmp_path), "--no-embedding"]) == 0
    rep = json.loads((tmp_path / "out" / "report.json").read_text("utf-8"))
    assert rep["ok"] and rep["config"]["sentiment_engine"] == "auto"
    assert (tmp_path / "out" / "metodologia.pdf").read_bytes().startswith(b"%PDF")


def test_run_with_org_uses_saved_settings_and_key(tmp_path, monkeypatch, db, db_engine, db_org_id):
    J.save_settings(db, db_org_id, {**LOCAL_ONLY, "seed": 7, "llm_model": "azure/dep",
                                    "azure_api_base": "https://x.openai.azure.com"}, "a@b")
    monkeypatch.setattr(rdi_cli, "_session", sessionmaker(bind=db_engine))
    seen = {}

    def fake_build(db_, org, values):
        seen.update(org=org, model=values["llm_model"])
        return None                                       # come se l'LLM non servisse: giro locale
    monkeypatch.setattr(J, "build_llm", fake_build)
    assert rdi_cli.main(["run", *_kit(tmp_path), "--org", str(db_org_id)]) == 0
    rep = json.loads((tmp_path / "out" / "report.json").read_text("utf-8"))
    assert seen == {"org": db_org_id, "model": "azure/dep"}
    assert rep["config"]["seed"] == 7 and rep["config"]["sentiment_engine"] == "local"
    assert rep["config"]["embedding_model"] is None       # LOCAL_ONLY: nessun embedding


def test_org_llm_that_cannot_be_built_falls_back_to_local(tmp_path, monkeypatch, db, db_engine, db_org_id, capsys):
    J.save_settings(db, db_org_id, {**LOCAL_ONLY, "sentiment_engine": "auto", "topic_engine": "auto",
                                    "llm_model": "azure/dep"}, "a@b")
    monkeypatch.setattr(rdi_cli, "_session", sessionmaker(bind=db_engine))

    def boom(*a, **k):
        raise ValueError("InvalidToken")
    monkeypatch.setattr(J, "build_llm", boom)
    assert rdi_cli.main(["run", *_kit(tmp_path), "--org", str(db_org_id)]) == 0
    assert "azure/dep non utilizzabile" in capsys.readouterr().out



def test_rerun_executes_a_stored_run_from_the_shell(monkeypatch, db, db_engine, db_org_id):
    """Piano B sul worker: il kit caricato dall'interfaccia si esegue da `az containerapp exec`; i risultati
    tornano nel giro, quindi si scaricano dalla pagina come sempre."""
    from app.models import RdiRun
    from tests.test_rdi_product import _files
    files = {k: (n, b) for k, (n, b, _) in _files().items()}
    run = J.create_run(db, db_org_id, files=files, overrides={"llm_model": "azure/dep"}, label="prova", user=None)
    monkeypatch.setattr(rdi_cli, "_session", sessionmaker(bind=db_engine))
    real_build = J.build_llm

    def build(db_, org, values):
        assert values["llm_model"] == "", "--local-only: nessun modello LLM"
        return real_build(db_, org, values)                   # modello vuoto → None, nessuna chiamata
    monkeypatch.setattr(J, "build_llm", build)
    assert rdi_cli.main(["rerun", "--run", str(run.id), "--local-only", "--no-embedding"]) == 0
    db.expire_all()
    r = db.get(RdiRun, run.id)
    assert r.status == "done" and r.result_zip and r.summary
    assert r.config["sentiment_engine"] == "local" and r.config["llm_model"] == "" and r.config["embedding_model"] == ""
    assert rdi_cli.main(["rerun", "--run", "999999"]) == 2
