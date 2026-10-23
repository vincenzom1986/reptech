"""Tests for BW sync daemon and sync-config endpoints."""
from datetime import datetime, timezone, timedelta

import pytest
from sqlalchemy.orm import sessionmaker
from app.models import Project


@pytest.fixture
def project(db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="SyncTestProject", org_id=db_org_id)
        s.add(p)
        s.commit()
        s.refresh(p)
        return p


@pytest.fixture
def db(db_engine):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        yield s


def test_sync_config_put(client, project, db):
    client.put("/me/brandwatch-token", json={"token": "tok"})
    r = client.put(
        f"/projects/{project.id}/sources/brandwatch/sync-config",
        json={"enabled": True, "schedule": "daily", "bw_project_id": 1, "bw_query_id": 2},
    )
    assert r.status_code == 200


def test_sync_config_delete(client, project, db):
    client.put("/me/brandwatch-token", json={"token": "tok"})
    client.put(
        f"/projects/{project.id}/sources/brandwatch/sync-config",
        json={"enabled": True, "schedule": "daily", "bw_project_id": 1, "bw_query_id": 2},
    )
    r = client.delete(f"/projects/{project.id}/sources/brandwatch/sync-config")
    assert r.status_code == 204


def test_sync_worker_skips_missing_token(db, project):
    from app.ingest.sources import bw_sync
    from app.models import IndexConfig
    from app.metrics.indices import DEFAULT_INDEX_CONFIG
    import copy

    cfg = db.query(IndexConfig).filter_by(project_id=project.id).first()
    if cfg is None:
        cfg = IndexConfig(project_id=project.id, config=copy.deepcopy(DEFAULT_INDEX_CONFIG))
        db.add(cfg)
        db.commit()
    config = dict(cfg.config or {})
    config["bw_sync"] = {
        "enabled": True,
        "schedule": "daily",
        "user_id": 99999,  # utente inesistente
        "bw_project_id": 1,
        "bw_query_id": 2,
        "next_sync_at": (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(),
        "last_synced_at": None,
    }
    cfg.config = config
    db.commit()

    result = bw_sync._run_one_project(db, project.id)
    assert result == "no_token"


def test_sync_worker_runs_pull(db, project, db_org_id, monkeypatch):
    from app.ingest.sources import bw_sync
    from app.models import IndexConfig, User, UserBrandwatchToken
    from app.security.crypto import encrypt

    # L'org-check di Fix 4 richiede che esista un User con lo stesso org_id del progetto
    user = db.get(User, 1)
    if user is None:
        user = User(id=1, org_id=db_org_id, email="sync_test@test.io",
                    password_hash="x", name="Sync Tester", role="owner", email_verified=True)
        db.add(user)
        db.commit()

    db.add(UserBrandwatchToken(user_id=1, encrypted_token=encrypt("tok")))
    db.commit()

    cfg = db.query(IndexConfig).filter_by(project_id=project.id).first()
    if cfg is None:
        from app.metrics.indices import DEFAULT_INDEX_CONFIG
        import copy
        cfg = IndexConfig(project_id=project.id, config=copy.deepcopy(DEFAULT_INDEX_CONFIG))
        db.add(cfg)
        db.commit()
    config = dict(cfg.config or {})
    config["bw_sync"] = {
        "enabled": True,
        "schedule": "daily",
        "user_id": 1,
        "bw_project_id": 1,
        "bw_query_id": 2,
        "next_sync_at": (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(),
        "last_synced_at": None,
    }
    cfg.config = config
    db.commit()

    from app.ingest.sources.brandwatch import FakeBrandwatchClient
    import app.api.brandwatch as _bw_api
    monkeypatch.setattr(_bw_api, "BrandwatchClient", lambda token: FakeBrandwatchClient([]))

    result = bw_sync._run_one_project(db, project.id)
    assert result == "ok"

    db.refresh(cfg)
    assert cfg.config["bw_sync"]["last_synced_at"] is not None
