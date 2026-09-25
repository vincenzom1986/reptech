import io
import json
from datetime import date, datetime, timezone

import pytest

from app.api.deps import AuthCtx, get_current_user
from app.main import app

ENTI = {"entities": [{"id": "xyz", "denominazione": "Banca XYZ", "account": {"x": ["bancaxyz"]}}]}


@pytest.fixture
def spawned(monkeypatch):
    calls = []
    monkeypatch.setattr("app.api.reptech_jobs._spawn", lambda target: calls.append(target))
    return calls


@pytest.fixture
def rt(client):
    return client.post("/projects", json={"name": "RT", "kind": "reptech"}).json()["id"]


def _up(client, pid, obj=ENTI, kind="enti", note="v1", apply_now=False, raw=None):
    body = raw if raw is not None else json.dumps(obj).encode()
    return client.post(f"/projects/{pid}/reptech/dictionaries",
                       data={"kind": kind, "note": note, "apply_now": str(apply_now).lower()},
                       files={"file": ("enti.json", io.BytesIO(body), "application/json")})


def test_upload_list_download(client, rt, spawned):
    r = _up(client, rt)
    assert r.status_code == 201
    body = r.json()
    assert body["status"] == "valid" and body["note"] == "v1" and body["user"] == "Tester"
    assert len(spawned) == 1                                  # arricchimento accodato
    log = client.get(f"/projects/{rt}/reptech/dictionaries").json()
    assert [x["id"] for x in log] == [body["id"]] and log[0]["in_force"] is False
    f = client.get(f"/projects/{rt}/reptech/dictionaries/{body['id']}/file")
    assert json.loads(f.content) == ENTI and "enti.json" in f.headers["content-disposition"]


def test_invalid_upload_logged_without_job(client, rt, spawned):
    r = _up(client, rt, raw=b"{rotto")
    assert r.status_code == 201 and r.json()["status"] == "invalid" and r.json()["errors"]
    assert spawned == []


def test_apply_now_is_in_force(client, rt, spawned):
    assert _up(client, rt, apply_now=True).json()["in_force"] is True


def test_note_too_long_and_bad_kind(client, rt, spawned):
    assert _up(client, rt, note="x" * 201).status_code == 422
    assert _up(client, rt, kind="altro").status_code == 422


def test_member_cannot_see_interchange(client, rt, spawned, db_org_id):
    """Interscambio flussi (upload, log, download) solo per il RepTech Supervisor (RF-WEB-INTER-OBB-001)."""
    from app.models import User
    member = User(id=2, org_id=db_org_id, email="m@t.io", password_hash="x", name="M", role="member",
                  email_verified=True)
    app.dependency_overrides[get_current_user] = lambda: AuthCtx(user=member, org_id=db_org_id, role="member")
    assert _up(client, rt).status_code == 403
    assert client.get(f"/projects/{rt}/reptech/dictionaries").status_code == 403
    assert client.get(f"/projects/{rt}/reptech/home").status_code == 200          # la dashboard sì (RepTech User)


def test_listening_project_rejected(client, spawned):
    pid = client.post("/projects", json={"name": "L"}).json()["id"]
    assert _up(client, pid).status_code == 409
    assert client.get(f"/projects/{pid}/reptech/dictionaries").status_code == 409


def test_cross_org_404(client, spawned, db_engine):
    from sqlalchemy.orm import sessionmaker
    from app.models import Organization, Project
    S = sessionmaker(bind=db_engine)
    with S() as s:
        other = Organization(name="Altra")
        s.add(other)
        s.flush()
        p = Project(name="X", kind="reptech", org_id=other.id)
        s.add(p)
        s.commit()
        pid = p.id
    assert client.get(f"/projects/{pid}/reptech/dictionaries").status_code == 404


def test_delete_rule(client, rt, spawned, monkeypatch):
    uid = _up(client, rt).json()["id"]
    import app.reptech.dictionaries_store as ds
    real = ds.can_delete
    monkeypatch.setattr(ds, "can_delete", lambda u, now=None: False)
    assert client.delete(f"/projects/{rt}/reptech/dictionaries/{uid}").status_code == 409
    monkeypatch.setattr(ds, "can_delete", real)
    monkeypatch.setattr(ds, "can_delete", lambda u, now=None: u.deleted_at is None)
    assert client.delete(f"/projects/{rt}/reptech/dictionaries/{uid}").status_code == 204
    assert client.get(f"/projects/{rt}/reptech/dictionaries").json()[0]["deleted"] is True
    assert client.delete(f"/projects/{rt}/reptech/dictionaries/9999").status_code == 404
