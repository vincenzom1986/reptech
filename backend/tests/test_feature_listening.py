"""FEATURE_LISTENING spento: il vecchio prodotto listening non risponde, RepTech sì.
(La profilazione di persone fisiche — stima dell'età, influencer — non deve essere raggiungibile.)"""
import io
import json

import pytest

from app.api.deps import AuthCtx, get_current_user
from app.config import settings
from app.main import app


@pytest.fixture
def off(monkeypatch):
    monkeypatch.setattr(settings, "feature_listening", False)


def _member(db_org_id):
    from app.models import User
    m = User(id=2, org_id=db_org_id, email="m@t.io", password_hash="x", name="M", role="member", email_verified=True)
    app.dependency_overrides[get_current_user] = lambda: AuthCtx(user=m, org_id=db_org_id, role="member")


def test_listening_endpoints_are_hidden_when_off(client, off):
    rt = client.post("/projects", json={"name": "RT", "kind": "reptech"}).json()["id"]
    for method, path in [("post", f"/projects/{rt}/age/estimate"), ("get", f"/projects/{rt}/age/status"),
                         ("post", f"/projects/{rt}/age/refine"), ("get", f"/projects/{rt}/themes"),
                         ("post", f"/projects/{rt}/ask"), ("get", f"/projects/{rt}/insight"),
                         ("get", f"/projects/{rt}/analytics/summary"), ("get", f"/projects/{rt}/analytics/audience"),
                         ("get", f"/projects/{rt}/sentiment/enrich/status")]:
        assert getattr(client, method)(path).status_code == 404, path
    assert client.get(f"/projects/{rt}/reptech/home").status_code == 200
    assert client.get(f"/projects/{rt}/mentions").status_code == 200


def test_listening_endpoints_answer_when_on(client):
    pid = client.post("/projects", json={"name": "L"}).json()["id"]
    assert client.get(f"/projects/{pid}/age/status").status_code == 200
    assert client.get(f"/projects/{pid}/themes").status_code == 200


def test_only_supervisor_creates_the_reptech_workspace_when_off(client, off, db_org_id):
    assert client.post("/projects", json={"name": "L"}).status_code == 403                    # listening: no
    assert client.post("/projects", json={"name": "L", "kind": "listening"}).status_code == 403
    assert client.post("/projects", json={"name": "RT", "kind": "reptech"}).status_code == 201
    _member(db_org_id)
    assert client.post("/projects", json={"name": "RT2", "kind": "reptech"}).status_code == 403
    assert len(client.get("/projects").json()) == 1                                           # lo vede, non lo crea


def test_apply_now_is_demo_only(client, monkeypatch):
    monkeypatch.setattr("app.api.reptech_jobs._spawn", lambda target: None)
    rt = client.post("/projects", json={"name": "RT", "kind": "reptech"}).json()["id"]
    enti = {"entities": [{"id": "xyz", "denominazione": "Banca XYZ", "account": {"x": ["bancaxyz"]}}]}

    def up(apply_now):
        return client.post(f"/projects/{rt}/reptech/dictionaries",
                           data={"kind": "enti", "note": "v", "apply_now": str(apply_now).lower()},
                           files={"file": ("enti.json", io.BytesIO(json.dumps(enti).encode()), "application/json")})

    assert up(True).status_code == 201
    monkeypatch.setattr(type(settings), "is_prod", property(lambda self: True))
    assert up(True).status_code == 403
    assert up(False).status_code == 201
    assert client.get("/branding").json()["demo"] is False
