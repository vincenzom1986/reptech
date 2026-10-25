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


def test_token_put_get_delete(client, db, monkeypatch):
    monkeypatch.setattr("app.api.brandwatch.login_with_password",
                        lambda email, password: "mytoken123")
    r = client.put("/me/brandwatch-token", json={"email": "u@example.com", "password": "pw"})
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
    monkeypatch.setattr("app.api.brandwatch.login_with_password", lambda e, p: "tok")
    client.put("/me/brandwatch-token", json={"email": "u@example.com", "password": "pw"})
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
    monkeypatch.setattr("app.api.brandwatch.login_with_password", lambda e, p: "tok")
    client.put("/me/brandwatch-token", json={"email": "u@example.com", "password": "pw"})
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


def test_pull_bad_date_422(client, db, project, monkeypatch):
    monkeypatch.setattr("app.api.brandwatch.login_with_password", lambda e, p: "tok")
    client.put("/me/brandwatch-token", json={"email": "u@example.com", "password": "pw"})
    r = client.post(f"/projects/{project.id}/sources/brandwatch/pull", json={
        "bw_project_id": 1, "bw_query_id": 2,
        "start_date": "not-a-date", "end_date": "2026-01-31"
    })
    assert r.status_code == 422


def test_pull_marks_duplicates(client, db, project, monkeypatch):
    """5 mention con stesso autore+testo: la prima resta, le altre 4 devono essere is_duplicate=True."""
    monkeypatch.setattr("app.api.brandwatch.login_with_password", lambda e, p: "tok")
    client.put("/me/brandwatch-token", json={"email": "u@example.com", "password": "pw"})
    from app.ingest.sources.brandwatch import FakeBrandwatchClient
    # 5 mention identiche per autore e testo — cluster di 5 ≥ soglia min_cluster=5
    fake_mentions = [
        {
            "resourceId": str(i),
            "snippet": "Promo text identica per tutti",
            "pageTypeName": "Twitter",
            "author": "promo_bot",
            "date": f"2026-01-{10 + i:02d}T10:00:00.000+0000",
        }
        for i in range(5)
    ]
    monkeypatch.setattr("app.api.brandwatch.BrandwatchClient",
                        lambda token: FakeBrandwatchClient(fake_mentions))
    r = client.post(f"/projects/{project.id}/sources/brandwatch/pull", json={
        "bw_project_id": 1, "bw_query_id": 2,
        "start_date": "2026-01-01", "end_date": "2026-01-31",
    })
    assert r.status_code == 202
    assert r.json()["inserted"] == 5

    from sqlalchemy import select as sa_select
    from app.models import Mention
    rows = db.execute(sa_select(Mention).where(Mention.project_id == project.id)).scalars().all()
    assert len(rows) == 5
    duplicates = [m for m in rows if m.is_duplicate is True]
    # Il cluster ha 5 mention con stesso (author, text) → tutte tranne la prima marcate
    assert len(duplicates) == 4


def test_pull_logs_phase_timings(client, db, project, monkeypatch, caplog):
    import logging
    monkeypatch.setattr("app.api.brandwatch.login_with_password", lambda e, p: "tok")
    client.put("/me/brandwatch-token", json={"email": "u@example.com", "password": "pw"})
    from app.ingest.sources.brandwatch import FakeBrandwatchClient
    fake_mentions = [{"resourceId": "t1", "snippet": "Timing mention", "pageTypeName": "Twitter",
                      "author": "u1", "sentiment": "neutral", "date": "2026-01-15T10:00:00.000+0000"}]
    monkeypatch.setattr("app.api.brandwatch.BrandwatchClient", lambda token: FakeBrandwatchClient(fake_mentions))
    with caplog.at_level(logging.INFO, logger="app.api.brandwatch"):
        r = client.post(f"/projects/{project.id}/sources/brandwatch/pull", json={
            "bw_project_id": 1, "bw_query_id": 2,
            "start_date": "2026-01-01", "end_date": "2026-01-31"})
    assert r.status_code == 202
    line = next(m for m in caplog.messages if m.startswith("bw_pull timings"))
    for phase in ("fetch_insert", "commit", "duplicates", "themes", "brands", "daily", "total"):
        assert f"{phase}=" in line
    assert "inserted=1" in line


def test_pull_records_row_counts_on_the_dataset(client, db, project, monkeypatch):
    monkeypatch.setattr("app.api.brandwatch.login_with_password", lambda e, p: "tok")
    client.put("/me/brandwatch-token", json={"email": "u@example.com", "password": "pw"})
    from app.ingest.sources.brandwatch import FakeBrandwatchClient
    fake_mentions = [{"resourceId": "c1", "snippet": "uno", "pageTypeName": "Twitter", "author": "a",
                      "sentiment": "neutral", "date": "2026-01-15T10:00:00.000+0000"},
                     {"resourceId": "c2", "snippet": "due", "pageTypeName": "Twitter", "author": "b",
                      "sentiment": "neutral", "date": "2026-01-16T10:00:00.000+0000"}]
    monkeypatch.setattr("app.api.brandwatch.BrandwatchClient", lambda token: FakeBrandwatchClient(fake_mentions))
    r = client.post(f"/projects/{project.id}/sources/brandwatch/pull", json={
        "bw_project_id": 1, "bw_query_id": 2, "start_date": "2026-01-01", "end_date": "2026-01-31"})
    assert r.status_code == 202
    ds = client.get(f"/projects/{project.id}/datasets").json()[0]
    assert (ds["rows_total"], ds["rows_ok"], ds["rows_skipped"]) == (2, 2, 0)


def test_dataset_list_counts_rows_when_stored_counts_are_zero(client, db, project):
    """Old Brandwatch datasets were saved with 0/0: the list must show the real number of rows."""
    from app.models.dataset import Dataset
    from app.models.mention import Mention
    ds = Dataset(project_id=project.id, filename="brandwatch:1:2026-01-01:2026-01-31", source_tool="brandwatch",
                 file_format="api", status="done")
    db.add(ds)
    db.flush()
    db.add_all([Mention(project_id=project.id, dataset_id=ds.id, text="a"),
                Mention(project_id=project.id, dataset_id=ds.id, text="b"),
                Mention(project_id=project.id, dataset_id=ds.id, text="c")])
    db.commit()
    out = next(d for d in client.get(f"/projects/{project.id}/datasets").json() if d["id"] == ds.id)
    assert (out["rows_total"], out["rows_ok"]) == (3, 3)
