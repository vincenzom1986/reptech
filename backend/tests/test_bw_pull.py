"""Tests for Brandwatch token CRUD and pull endpoint."""

from __future__ import annotations

import pytest
from sqlalchemy.orm import sessionmaker

from app.models import Project


@pytest.fixture
def project(db_engine, db_org_id):
    """Crea un Project nella org del fixture e ritorna l'oggetto Project."""
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="TestProject", org_id=db_org_id)
        s.add(p)
        s.commit()
        s.refresh(p)
        return p


@pytest.fixture
def db(db_engine):
    """Expose a direct DB session for assertions."""
    S = sessionmaker(bind=db_engine)
    with S() as s:
        yield s


def test_token_put_get_delete(client, db):
    r = client.put("/me/brandwatch-token", json={"token": "mytoken123"})
    assert r.status_code == 200
    r = client.get("/me/brandwatch-token")
    assert r.json()["has_token"] is True
    assert "mytoken123" not in str(r.json())  # il valore non deve trapelare
    r = client.delete("/me/brandwatch-token")
    assert r.status_code == 204
    assert client.get("/me/brandwatch-token").json()["has_token"] is False


def test_pull_no_token_returns_401(client, project):
    r = client.post(f"/projects/{project.id}/sources/brandwatch/pull", json={
        "bw_project_id": 1, "bw_query_id": 2,
        "start_date": "2026-01-01", "end_date": "2026-01-31"
    })
    assert r.status_code == 401


def test_pull_inserts_mentions(client, db, project, monkeypatch):
    # Prima salva un token
    client.put("/me/brandwatch-token", json={"token": "tok"})
    # Patcha il client BW con il Fake
    from app.ingest.sources.brandwatch import FakeBrandwatchClient
    fake_mentions = [
        {"resourceId": "1", "snippet": "Test mention", "pageTypeName": "Twitter",
         "author": "user1", "sentiment": "positive", "date": "2026-01-15T10:00:00.000+0000"}
    ]
    monkeypatch.setattr("app.api.brandwatch.BrandwatchClient",
                        lambda token: FakeBrandwatchClient(fake_mentions))
    r = client.post(f"/projects/{project.id}/sources/brandwatch/pull", json={
        "bw_project_id": 1, "bw_query_id": 2,
        "start_date": "2026-01-01", "end_date": "2026-01-31"
    })
    assert r.status_code == 202
    assert r.json()["inserted"] == 1
    assert r.json()["skipped"] == 0


def test_pull_dedup_cross_pull(client, db, project, monkeypatch):
    client.put("/me/brandwatch-token", json={"token": "tok"})
    from app.ingest.sources.brandwatch import FakeBrandwatchClient
    mention = {"resourceId": "1", "snippet": "Duplicate mention", "author": "u1",
               "pageTypeName": "Twitter", "date": "2026-01-15T10:00:00.000+0000"}
    monkeypatch.setattr("app.api.brandwatch.BrandwatchClient",
                        lambda token: FakeBrandwatchClient([mention]))
    # Primo pull
    client.post(f"/projects/{project.id}/sources/brandwatch/pull", json={
        "bw_project_id": 1, "bw_query_id": 2,
        "start_date": "2026-01-01", "end_date": "2026-01-31"
    })
    # Secondo pull stesso periodo
    r = client.post(f"/projects/{project.id}/sources/brandwatch/pull", json={
        "bw_project_id": 1, "bw_query_id": 2,
        "start_date": "2026-01-01", "end_date": "2026-01-31"
    })
    assert r.json()["skipped"] == 1
    assert r.json()["inserted"] == 0


def test_pull_bad_date_422(client, db, project):
    client.put("/me/brandwatch-token", json={"token": "tok"})
    r = client.post(f"/projects/{project.id}/sources/brandwatch/pull", json={
        "bw_project_id": 1, "bw_query_id": 2,
        "start_date": "not-a-date", "end_date": "2026-01-31"
    })
    assert r.status_code == 422
