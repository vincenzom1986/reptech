"""Dati comuni alle prove di conformità."""
import sys
from pathlib import Path

import pytest
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "ml"))


@pytest.fixture
def demo(client, db, db_engine, monkeypatch):
    """Progetto con i dati dimostrativi (`demo_seed`), arricchito: id del progetto."""
    from reptech_ml.demo_seed import seed
    from app.api import reptech_jobs
    monkeypatch.setattr(reptech_jobs, "_spawn", lambda target: target())
    monkeypatch.setattr(reptech_jobs, "_SESSION_FACTORY", sessionmaker(bind=db_engine))
    out = seed(client, name="Demo conformità", users=120, months=6, wait=True, timeout=120, log=lambda *_: None)
    assert out["enrich"]["status"] == "done"
    return out["project_id"]
