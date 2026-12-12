"""Script di preparazione della demo (ml/reptech_ml/demo_seed.py) contro l'app reale."""
import sys
from pathlib import Path

import pytest
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ml"))

from reptech_ml.demo_seed import SeedError, seed  # noqa: E402


@pytest.fixture
def inline_jobs(monkeypatch, db_engine):
    from app.api import reptech_jobs
    monkeypatch.setattr(reptech_jobs, "_spawn", lambda target: target())
    monkeypatch.setattr(reptech_jobs, "_SESSION_FACTORY", sessionmaker(bind=db_engine))


def test_seed_end_to_end_and_reset(client, inline_jobs):
    logs = []
    out = seed(client, name="Demo T", users=120, months=6, wait=True, timeout=60, log=logs.append)
    pid = out["project_id"]
    assert out["rows"] > 150 and out["enrich"]["status"] == "done"
    assert "lessicale" in (out["enrich"]["warning"] or "")           # nessuna chiave LLM nei test
    home = client.get(f"/projects/{pid}/reptech/home").json()
    assert home["totals"]["posts"] > 0 and home["totals"]["interlocutions"] > 0 and home["totals"]["articles"] > 0
    social = client.get(f"/projects/{pid}/reptech/social").json()
    assert social["interlocutions"]["answered"] > 0 and sum(social["interlocutions"]["outcomes"].values()) > 0
    assert any(a["kind"] in ("interlocutions", "likes", "reposts") for a in social["anomalies"])   # ondata simulata
    assert client.get(f"/projects/{pid}/reptech/topic-model").json()["latest"]["status"] == "queued"
    # di nuovo senza reset: rifiuta; con reset: elimina e ricrea
    with pytest.raises(SeedError, match="--reset"):
        seed(client, name="Demo T", users=20, months=4, wait=False, log=logs.append)
    out2 = seed(client, name="Demo T", users=20, months=4, reset=True, wait=False, log=logs.append)
    names = [p["name"] for p in client.get("/projects").json()]
    assert names.count("Demo T") == 1 and out2["rows"] < out["rows"]          # dati del nuovo progetto
    assert any("eliminato" in x for x in logs)


def test_elenco_dimostrativo_degli_account_non_privati(tmp_path):
    """Scelta deterministica tra autori che il generatore produce davvero: i primi due che hanno
    ricevuto una risposta dell'ente e i primi due tra gli altri, con quattro categorie diverse."""
    import csv

    from reptech_ml.demo_seed import ENTI, demo_non_private_accounts
    from reptech_ml.dictionaries import load_entities
    from reptech_ml.synthetic import synthetic_reptech_export

    enti = load_entities(ENTI)
    percorso = synthetic_reptech_export(tmp_path / "demo.csv", enti, 120, months=6, seed=7)
    voci = demo_non_private_accounts(percorso, enti)
    assert voci == demo_non_private_accounts(percorso, enti)             # stesso file, stesse voci
    assert [v["category"] for v in voci] == ["testata", "azienda", "istituzione", "associazione"]
    assert len({(v["channel"].lower(), v["handle"].lower()) for v in voci}) == 4
    assert all(v["note"] == "dato dimostrativo" for v in voci)
    with percorso.open(newline="", encoding="utf-8") as f:
        righe = list(csv.DictReader(f))
    account_enti = {h.lower() for e in enti for hs in e.accounts.values() for h in hs}
    autori = {(r["Channel"], r["Author"]) for r in righe if r["Channel"] != "News"}
    per_id = {r["Id"]: r for r in righe}
    con_risposta = {(per_id[r["Parent Post Id"]]["Channel"], per_id[r["Parent Post Id"]]["Author"])
                    for r in righe if r["Parent Post Id"] and r["Author"].lower() in account_enti}
    for v in voci:
        assert (v["channel"], v["handle"]) in autori and v["handle"].lower() not in account_enti
    assert all((v["channel"], v["handle"]) in con_risposta for v in voci[:2])
    assert all((v["channel"], v["handle"]) not in con_risposta for v in voci[2:])


def test_seed_carica_lelenco_dimostrativo_prima_dellarricchimento(client, inline_jobs, db):
    from app.models import MentionEnrichment, NonPrivateAccount
    out = seed(client, name="Demo elenco", users=120, months=6, wait=True, timeout=60, log=lambda *_: None)
    pid = out["project_id"]
    voci = db.query(NonPrivateAccount).filter_by(project_id=pid).all()
    assert len(voci) == 4 and out["non_private_accounts"] == 4
    motivi = {e.non_private_reason for e in db.query(MentionEnrichment).filter_by(project_id=pid)
              if e.non_private_reason}
    assert motivi == {f"elenco:{v.category}" for v in voci}              # già applicato dal primo arricchimento
