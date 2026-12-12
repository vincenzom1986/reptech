"""API della revisione e della consegna (Classificazione testi)."""
from __future__ import annotations

import base64
import io
import json
import zipfile

import pytest
from sqlalchemy.orm import sessionmaker

from app.models import AuditEvent, RdiCorrection, RdiRun
from tests.test_rdi_product import LOCAL_ONLY, _files
from tests.test_rdi_review_store import PRED, _case

REVIEW = {"version": 1, "params": {}, "rationale": {"status": "off"}, "tasks": {
    "sentiment": {"criterion": "c1", "found": 1, "cases": [_case(1, "2", "neutro", "sentiment")]},
    "topic": {"criterion": "c2", "found": 0, "cases": []},
    "topic_modeling": {"criterion": "c3", "found": 1, "cases": [_case(1, "2", -1, "topic_modeling")]}}}


def _fake_done(client, db) -> int:
    rid = client.post("/rdi/runs", files=_files(), data={"overrides": json.dumps(LOCAL_ONLY)}).json()["id"]
    r = db.get(RdiRun, rid)
    r.status, r.predictions, r.review = "done", dict(PRED), json.loads(json.dumps(REVIEW))
    db.commit()
    return rid


def test_review_get_put_delete_and_audit(client, db):
    rid = _fake_done(client, db)
    g = client.get(f"/rdi/runs/{rid}/review", params={"task": "sentiment"})
    assert g.status_code == 200 and g.json()["cases"][0]["post_id"] == "2" and g.json()["cases"][0]["decision"] is None
    assert client.get(f"/rdi/runs/{rid}/review", params={"task": "boh"}).status_code == 422
    p = client.put(f"/rdi/runs/{rid}/review/sentiment/2", json={"value": "negativo", "note": "ironico"})
    assert p.status_code == 200, p.text
    assert p.json()["decision"]["confirmed_model"] is False and p.json()["counts"]["sentiment"]["corrected"] == 1
    assert p.json()["decision"]["decided_by"] == "test@test.io"
    ev = db.query(AuditEvent).filter_by(event="rdi.review").order_by(AuditEvent.id.desc()).first()
    assert ev.detail == {"run": rid, "task": "sentiment", "post": "2", "azione": "correzione"}
    c = client.put(f"/rdi/runs/{rid}/review/sentiment/2", json={"value": "neutro"})
    assert c.json()["decision"]["confirmed_model"] is True
    assert client.put(f"/rdi/runs/{rid}/review/sentiment/999", json={"value": "neutro"}).status_code == 422
    bad = client.put(f"/rdi/runs/{rid}/review/sentiment/2", json={"value": "boh"})
    assert bad.status_code == 422 and "Sentiment non valido" in bad.json()["detail"]
    assert client.put(f"/rdi/runs/{rid}/review/topic/2", json={"value": ["Nulla"]}).status_code == 422
    assert client.put(f"/rdi/runs/{rid}/review/boh/2", json={"value": "neutro"}).status_code == 422
    log = client.get(f"/rdi/runs/{rid}/corrections").json()
    assert log == []                                                  # una conferma non è una correzione
    assert client.delete(f"/rdi/runs/{rid}/review/sentiment/2").status_code == 204
    assert client.delete(f"/rdi/runs/{rid}/review/sentiment/2").status_code == 404
    ev = db.query(AuditEvent).filter_by(event="rdi.review").order_by(AuditEvent.id.desc()).first()
    assert ev.detail["azione"] == "ripristino"


def test_post_ids_with_slashes_and_old_runs(client, db):
    rid = _fake_done(client, db)
    r = db.get(RdiRun, rid)
    r.predictions = {**PRED, "ids": ["a/b", "2", "3"]}
    db.commit()
    assert client.put(f"/rdi/runs/{rid}/review/sentiment/a/b", json={"value": "neutro"}).status_code == 200
    r.review = None
    db.commit()
    assert client.get(f"/rdi/runs/{rid}/review", params={"task": "sentiment"}).json()["available"] is False
    old = client.put(f"/rdi/runs/{rid}/review/sentiment/2", json={"value": "neutro"})
    assert old.status_code == 409 and "rilancialo" in old.json()["detail"]


def test_review_of_running_run_conflicts_and_other_org_is_404(client, db):
    rid = _fake_done(client, db)
    db.get(RdiRun, rid).status = "running"
    db.commit()
    assert client.put(f"/rdi/runs/{rid}/review/sentiment/2", json={"value": "neutro"}).status_code == 409
    assert client.get("/rdi/runs/99999/review").status_code == 404


def test_delete_run_removes_its_corrections(client, db):
    rid = _fake_done(client, db)
    client.put(f"/rdi/runs/{rid}/review/sentiment/2", json={"value": "negativo"})
    assert db.query(RdiCorrection).filter_by(run_id=rid).count() == 1
    assert client.delete(f"/rdi/runs/{rid}").status_code == 204
    db.expire_all()
    assert db.query(RdiCorrection).filter_by(run_id=rid).count() == 0


def test_review_routes_are_for_supervisors_only(client, db, db_org_id):
    """Come il resto di /rdi: solo admin/owner (gli altri ruoli ricevono 403)."""
    from app.api.deps import AuthCtx, get_current_user
    from app.main import app
    from app.models import User
    rid = _fake_done(client, db)
    analyst = User(id=2, org_id=db_org_id, email="a@test.io", password_hash="x", name="A", role="analyst",
                   email_verified=True)
    app.dependency_overrides[get_current_user] = lambda: AuthCtx(user=analyst, org_id=db_org_id, role="analyst")
    calls = [("get", f"/rdi/runs/{rid}/review", None), ("put", f"/rdi/runs/{rid}/review/sentiment/2", {"value": "neutro"}),
             ("delete", f"/rdi/runs/{rid}/review/sentiment/2", None), ("get", f"/rdi/runs/{rid}/corrections", None)]
    for method, url, body in calls:
        r = getattr(client, method)(url, **({"json": body} if body is not None else {}))
        assert r.status_code == 403, (method, url, r.status_code)
    assert db.query(RdiCorrection).count() == 0


def test_review_routes_need_login(raw_client):
    assert raw_client.get("/rdi/runs/1/review").status_code == 401
    assert raw_client.put("/rdi/runs/1/review/sentiment/2", json={"value": "neutro"}).status_code == 401
