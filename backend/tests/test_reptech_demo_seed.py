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
    # classificazione sempre lessicale (nessun LLM automatico): niente avviso, il demo non ha un LLM attivo
    assert not out["enrich"].get("warning") and out["enrich"]["classified"] > 0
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
