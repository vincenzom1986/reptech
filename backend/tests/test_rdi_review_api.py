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
             ("delete", f"/rdi/runs/{rid}/review/sentiment/2", None), ("get", f"/rdi/runs/{rid}/corrections", None),
             ("get", f"/rdi/runs/{rid}/delivery", None), ("get", f"/rdi/runs/{rid}/download", None),
             ("post", f"/rdi/runs/{rid}/retry", None), ("get", "/rdi/kit/A", None)]
    for method, url, body in calls:
        r = getattr(client, method)(url, **({"json": body} if body is not None else {}))
        assert r.status_code == 403, (method, url, r.status_code)
    assert db.query(RdiCorrection).count() == 0


def test_review_routes_need_login(raw_client):
    assert raw_client.get("/rdi/runs/1/review").status_code == 401
    assert raw_client.put("/rdi/runs/1/review/sentiment/2", json={"value": "neutro"}).status_code == 401
    assert raw_client.get("/rdi/kit/A").status_code == 401


def _real_done(client, db_engine) -> int:
    pytest.importorskip("sklearn")
    from app.reptech.worker import run_rdi_once
    over = {**LOCAL_ONLY, "review_margin": 50}
    rid = client.post("/rdi/runs", files=_files(), data={"overrides": json.dumps(over)}).json()["id"]
    assert run_rdi_once(sessionmaker(bind=db_engine)) is True
    assert client.get(f"/rdi/runs/{rid}").json()["status"] == "done"
    return rid


def test_delivery_and_download_by_version(client, db_engine):
    rid = _real_done(client, db_engine)
    case = client.get(f"/rdi/runs/{rid}/review", params={"task": "sentiment"}).json()["cases"][0]
    new = "positivo" if case["model"] != "positivo" else "negativo"
    assert client.put(f"/rdi/runs/{rid}/review/sentiment/{case['post_id']}", json={"value": new}).status_code == 200

    d = client.get(f"/rdi/runs/{rid}/delivery", params={"version": "corrected"}).json()
    assert d["version"] == "corrected" and d["available"] is True
    assert all(v["ok"] for v in d["validation"]) and d["counts"]["sentiment"]["corrected"] == 1
    assert isinstance(d["tm_names"], dict)
    assert client.get(f"/rdi/runs/{rid}/delivery", params={"version": "boh"}).status_code == 422

    corr = client.get(f"/rdi/runs/{rid}/download", params={"file": "predizioni_classificazione.csv"})
    assert corr.headers["content-type"].startswith("text/csv")
    assert 'filename="predizioni_classificazione.csv"' in corr.headers["content-disposition"]
    corr = corr.content
    model = client.get(f"/rdi/runs/{rid}/download",
                       params={"file": "predizioni_classificazione.csv", "version": "model"}).content
    assert f'"{case["post_id"]}";"{new}";'.encode() in corr and corr != model
    z = client.get(f"/rdi/runs/{rid}/download", params={"version": "model"})
    assert z.headers["content-type"] == "application/zip"
    assert 'rdi_giro_' in z.headers["content-disposition"] and "_solo_modello.zip" in z.headers["content-disposition"]
    with zipfile.ZipFile(io.BytesIO(z.content)) as zf:
        assert zf.read("predizioni_classificazione.csv") == model
        assert "solo modello" in zf.read("metodologia.md").decode()
    zc = client.get(f"/rdi/runs/{rid}/download")                           # predefinita: con correzioni
    assert "_solo_modello" not in zc.headers["content-disposition"]
    with zipfile.ZipFile(io.BytesIO(zc.content)) as zf:
        assert zf.read("predizioni_classificazione.csv") == corr
        names = zf.namelist()
    md = client.get(f"/rdi/runs/{rid}/download", params={"file": "metodologia.md"})
    assert md.headers["content-type"].startswith("text/markdown") and 'filename="metodologia.md"' in md.headers["content-disposition"]
    if "metodologia.pdf" in names:
        pdf = client.get(f"/rdi/runs/{rid}/download", params={"file": "metodologia.pdf"})
        assert pdf.headers["content-type"] == "application/pdf" and pdf.content.startswith(b"%PDF")
        assert 'filename="metodologia.pdf"' in pdf.headers["content-disposition"]
    assert client.get(f"/rdi/runs/{rid}/download", params={"version": "x"}).status_code == 422
    assert client.get(f"/rdi/runs/{rid}/download", params={"file": "../x"}).status_code == 404


def test_retry_creates_a_new_run_with_same_files_and_config(client, db):
    rid = client.post("/rdi/runs", files=_files(), data={"overrides": json.dumps(LOCAL_ONLY), "label": "Prova"}).json()["id"]
    assert client.post(f"/rdi/runs/{rid}/retry").status_code == 409            # in coda: non si riprova
    r = db.get(RdiRun, rid)
    r.status = "failed"
    db.commit()
    n = client.post(f"/rdi/runs/{rid}/retry")
    assert n.status_code == 202
    new = db.get(RdiRun, n.json()["id"])
    assert new.id != rid and new.status == "queued" and new.label == "Prova (riprova)"
    assert new.train_data == r.train_data and new.config == r.config and new.test_name == r.test_name
    assert client.get(f"/rdi/runs/{rid}").json()["status"] == "failed"        # il giro fallito resta
    assert client.post("/rdi/runs/99999/retry").status_code == 404


def test_run_out_has_profile_and_real_data(client, db, db_org_id):
    from app.models import AiConfig
    db.add(AiConfig(org_id=db_org_id, deployments=[], profiles=[], active_profile="Prova 17/12"))
    db.commit()
    d = client.post("/rdi/runs", files=_files(), data={"overrides": json.dumps(LOCAL_ONLY)}).json()
    assert d["profile"] == "Prova 17/12" and d["real_data"] is False


def test_kit_files_as_base64(client):
    r = client.get("/rdi/kit/B")
    assert r.status_code == 200
    files = r.json()["files"]
    assert set(files) == {"train", "test", "taxonomy", "golden"}
    assert files["train"]["name"].endswith(".xlsx")
    assert base64.b64decode(files["taxonomy"]["data"]).strip().startswith((b"[", b"{"))
    assert r.json()["label"] == "kit B (Excel)"
    for bad in ("Z", "AB", "..", "%2e%2e", "..%2fapp"):
        assert client.get(f"/rdi/kit/{bad}").status_code == 404, bad
