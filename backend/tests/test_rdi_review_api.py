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
             ("post", f"/rdi/runs/{rid}/retry", None), ("get", "/rdi/kit/A", None),
             ("post", "/rdi/synthetic", {})]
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


def test_delivery_and_download_by_version(client, db_engine, monkeypatch):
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
    # un singolo CSV non rigenera metodologia e PDF
    import app.reptech.core.rdi.methodology as M

    def boom(*a, **k):
        raise AssertionError("metodologia rigenerata per un CSV")
    monkeypatch.setattr(M, "render", boom)
    again = client.get(f"/rdi/runs/{rid}/download", params={"file": "predizioni_classificazione.csv"})
    assert again.status_code == 200 and again.content == corr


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


def test_retry_rechecks_real_data_and_refreshes_profile(client, db, db_org_id):
    from app.models import AiConfig
    client.put("/rdi/settings", json={"values": {"llm_model": "azure/gpt-6-sol", "embedding_model": ""}})
    client.put("/ai-config/deployments", json={"deployments": [{"name": "gpt-6-sol", "kind": "llm", "residency": "eu"}]})
    over = {**LOCAL_ONLY, "dati_reali": True}
    d = client.post("/rdi/runs", files=_files(), data={"overrides": json.dumps(over)})
    assert d.status_code == 202 and d.json()["real_data"] is True
    rid = d.json()["id"]
    db.get(RdiRun, rid).status = "failed"
    cfg = db.get(AiConfig, db_org_id)
    cfg.active_profile = "Nuovo profilo"
    db.commit()
    ok = client.post(f"/rdi/runs/{rid}/retry")
    assert ok.status_code == 202 and ok.json()["profile"] == "Nuovo profilo" and ok.json()["real_data"] is True
    client.put("/ai-config/deployments", json={"deployments": [{"name": "gpt-6-sol", "kind": "llm", "residency": "global"}]})
    n = db.query(RdiRun).count()
    bad = client.post(f"/rdi/runs/{rid}/retry")
    assert bad.status_code == 409 and "Global" in bad.json()["detail"]
    assert db.query(RdiRun).count() == n


def test_retry_is_audited(client, db):
    rid = client.post("/rdi/runs", files=_files(), data={"overrides": json.dumps(LOCAL_ONLY)}).json()["id"]
    db.get(RdiRun, rid).status = "cancelled"
    db.commit()
    new = client.post(f"/rdi/runs/{rid}/retry").json()["id"]
    ev = db.query(AuditEvent).filter_by(event="rdi.retry").one()
    assert ev.detail == {"run": new, "from": rid}


def test_decision_is_not_saved_if_audit_fails(client, db, monkeypatch):
    """Decisione ed evento di audit si confermano insieme: se il registro fallisce, la decisione non resta.
    La PUT si verifica solo su Postgres: con pysqlite il RELEASE del savepoint (aperto senza BEGIN) conferma
    da solo; che `save_decision` non faccia commit lo verifica test_review_store_functions_do_not_commit."""
    from app.api import rdi_review as api
    rid = _fake_done(client, db)

    def broken(*a, **k):
        raise RuntimeError("registro non disponibile")
    if db.bind.dialect.name == "postgresql":
        monkeypatch.setattr(api.audit, "record", broken)
        with pytest.raises(RuntimeError):
            client.put(f"/rdi/runs/{rid}/review/sentiment/2", json={"value": "negativo"})
        db.expire_all()
        assert db.query(RdiCorrection).filter_by(run_id=rid).count() == 0
        monkeypatch.undo()
    assert client.put(f"/rdi/runs/{rid}/review/sentiment/2", json={"value": "negativo"}).status_code == 200
    monkeypatch.setattr(api.audit, "record", broken)
    with pytest.raises(RuntimeError):
        client.delete(f"/rdi/runs/{rid}/review/sentiment/2")
    db.expire_all()
    assert db.query(RdiCorrection).filter_by(run_id=rid).count() == 1


def test_review_store_functions_do_not_commit(client, db, monkeypatch):
    from app.reptech import rdi_review as RR
    rid = _fake_done(client, db)
    run = db.get(RdiRun, rid)
    commits = []
    monkeypatch.setattr(db, "commit", lambda: commits.append(1))
    RR.save_decision(db, run, "sentiment", "2", "negativo", None, "a@b.it")
    assert RR.delete_decision(db, run, "sentiment", "2") is True
    assert commits == []


def test_unknown_task_in_path_is_422(client, db):
    rid = _fake_done(client, db)
    r = db.get(RdiRun, rid)
    r.review = None                                    # giro vecchio: il task si controlla comunque prima
    db.commit()
    assert client.put(f"/rdi/runs/{rid}/review/boh/2", json={"value": "neutro"}).status_code == 422
    assert client.delete(f"/rdi/runs/{rid}/review/boh/2").status_code == 422


def test_review_loads_only_the_columns_it_needs(client, db, db_org_id):
    from sqlalchemy import inspect

    from app.api.deps import AuthCtx
    from app.api.rdi import DELIVERY_COLS, REVIEW_COLS, _get_run
    rid = _fake_done(client, db)
    ctx = AuthCtx(user=None, org_id=db_org_id, role="owner")
    for cols in (REVIEW_COLS, DELIVERY_COLS):
        db.expunge_all()
        run = _get_run(db, ctx, rid, load=cols)
        unloaded = inspect(run).unloaded
        assert {"train_data", "test_data"} <= unloaded, cols
        assert not ({"predictions", "review"} & unloaded), cols
    assert "result_zip" not in inspect(run).unloaded


def test_other_org_runs_are_invisible(client, db):
    from app.models import Organization
    other = Organization(name="Altra")
    db.add(other)
    db.flush()
    run = RdiRun(org_id=other.id, status="failed", config=dict(LOCAL_ONLY), train_name="a", train_data=b"x",
                 test_name="b", test_data=b"y", taxonomy_name="t.json", taxonomy_data=b"[]",
                 progress={}, predictions=dict(PRED), review=json.loads(json.dumps(REVIEW)), result_zip=b"PK")
    db.add(run)
    db.commit()
    rid = run.id
    for method, url, body in [("get", f"/rdi/runs/{rid}/review", None),
                              ("put", f"/rdi/runs/{rid}/review/sentiment/2", {"value": "neutro"}),
                              ("delete", f"/rdi/runs/{rid}/review/sentiment/2", None),
                              ("get", f"/rdi/runs/{rid}/corrections", None),
                              ("get", f"/rdi/runs/{rid}/delivery", None),
                              ("get", f"/rdi/runs/{rid}/download", None),
                              ("post", f"/rdi/runs/{rid}/retry", None)]:
        r = getattr(client, method)(url, **({"json": body} if body is not None else {}))
        assert r.status_code == 404, (method, url, r.status_code)
    assert db.query(RdiRun).count() == 1 and db.query(RdiCorrection).count() == 0


def _last_review_event(db):
    return db.query(AuditEvent).filter_by(event="rdi.review").order_by(AuditEvent.id.desc()).first()


def test_bulk_save_and_restore_with_one_audit_event(client, db):
    rid = _fake_done(client, db)
    url = f"/rdi/runs/{rid}/review/sentiment/bulk"
    before = db.query(AuditEvent).filter_by(event="rdi.review").count()
    r = client.post(url, json={"action": "save", "items": [{"post_id": "1", "value": "positivo"},
                                                           {"post_id": "2", "value": "negativo"}, {"post_id": "3", "value": "neutro"}]})
    assert r.status_code == 200, r.text
    assert {k: r.json()[k] for k in ("saved", "confirmed", "corrected", "removed")} == {"saved": 3, "confirmed": 1, "corrected": 2, "removed": 0}
    assert db.query(RdiCorrection).filter_by(run_id=rid, task="sentiment").count() == 3
    assert db.query(AuditEvent).filter_by(event="rdi.review").count() == before + 1
    assert _last_review_event(db).detail == {"run": rid, "task": "sentiment", "azione": "massiva decisione", "casi": 3,
                                             "conferme": 1, "correzioni": 2, "ripristini": 0}
    back = client.post(url, json={"action": "restore", "items": [{"post_id": "1"}, {"post_id": "2"}]})
    assert back.status_code == 200 and back.json()["removed"] == 2
    db.expire_all()
    assert [c.post_id for c in db.query(RdiCorrection).filter_by(run_id=rid, task="sentiment")] == ["3"]
    assert _last_review_event(db).detail["azione"] == "massiva ripristino"


def test_bulk_is_all_or_nothing(client, db):
    rid = _fake_done(client, db)
    url = f"/rdi/runs/{rid}/review/sentiment/bulk"
    bad = client.post(url, json={"action": "save", "items": [{"post_id": "1", "value": "negativo"}, {"post_id": "2", "value": "boh"}]})
    assert bad.status_code == 422 and bad.json()["detail"].startswith("Nessuna decisione salvata")
    db.expire_all()
    assert db.query(RdiCorrection).filter_by(run_id=rid).count() == 0
    missing = client.post(url, json={"action": "save", "items": [{"post_id": "1", "value": "negativo"}, {"post_id": "999", "value": "neutro"}]})
    assert missing.status_code == 422
    dup = client.post(url, json={"action": "save", "items": [{"post_id": "1", "value": "neutro"}, {"post_id": "1", "value": "neutro"}]})
    assert dup.status_code == 422 and "più volte" in dup.json()["detail"]
    assert client.post(url, json={"action": "save", "items": []}).status_code == 422
    assert client.post(url, json={"action": "boh", "items": [{"post_id": "1", "value": "neutro"}]}).status_code == 422
    db.expire_all()
    assert db.query(RdiCorrection).filter_by(run_id=rid).count() == 0


def test_bulk_topics_and_conflicts(client, db):
    rid = _fake_done(client, db)
    ok = client.post(f"/rdi/runs/{rid}/review/topic/bulk", json={"action": "save", "items": [{"post_id": "3", "value": ["Mutui", "Surroga"]}]})
    assert ok.status_code == 200 and ok.json()["confirmed"] == 1
    db.get(RdiRun, rid).status = "running"
    db.commit()
    r = client.post(f"/rdi/runs/{rid}/review/sentiment/bulk", json={"action": "save", "items": [{"post_id": "1", "value": "neutro"}]})
    assert r.status_code == 409
    assert client.post("/rdi/runs/99999/review/sentiment/bulk", json={"action": "save", "items": [{"post_id": "1", "value": "neutro"}]}).status_code == 404


def test_bulk_needs_supervisor(client, db, db_org_id):
    from app.api.deps import AuthCtx, get_current_user
    from app.main import app
    from app.models import User
    rid = _fake_done(client, db)
    analyst = User(id=2, org_id=db_org_id, email="a@test.io", password_hash="x", name="A", role="analyst", email_verified=True)
    app.dependency_overrides[get_current_user] = lambda: AuthCtx(user=analyst, org_id=db_org_id, role="analyst")
    r = client.post(f"/rdi/runs/{rid}/review/sentiment/bulk", json={"action": "save", "items": [{"post_id": "1", "value": "neutro"}]})
    assert r.status_code == 403
    assert db.query(RdiCorrection).count() == 0


def test_bulk_needs_login(raw_client):
    r = raw_client.post("/rdi/runs/1/review/sentiment/bulk", json={"action": "save", "items": [{"post_id": "1", "value": "neutro"}]})
    assert r.status_code == 401


# --- priorità, divisione dei casi e decisioni contemporanee --------------------------------------

def _topic(i: int, pid: str, disagreement: bool, llm) -> dict:
    return {**_case(i, pid, [], "topic"), "disagreement": disagreement, "evidence": {"llm_topics": llm}}


def _user_row(db, org_id, uid: int, email: str, role: str = "admin", active: bool = True):
    from app.models import User
    u = User(id=uid, org_id=org_id, email=email, password_hash="x", name=email.split("@")[0], role=role,
             email_verified=True, active=active)
    db.add(u)
    db.commit()
    return u


def _as(user, org_id):
    from app.api.deps import AuthCtx, get_current_user
    from app.main import app
    app.dependency_overrides[get_current_user] = lambda: AuthCtx(user=user, org_id=org_id, role=user.role)


def test_topic_priority_only_where_engines_disagree_or_llm_is_missing(client, db):
    rid = _fake_done(client, db)
    r = db.get(RdiRun, rid)
    r.review = {**r.review, "tasks": {**r.review["tasks"], "topic": {"criterion": "c", "found": 3, "cases": [
        _topic(0, "1", False, []), _topic(1, "2", True, ["Carte"]), _topic(2, "3", False, None)]}}}
    db.commit()
    d = client.get(f"/rdi/runs/{rid}/review", params={"task": "topic"}).json()
    assert [c["priority"] for c in d["cases"]] == [False, True, True]          # i concordi restano consultabili
    assert d["priority"]["topic"] == {"cases": 2, "reviewed": 0} and d["counts"]["topic"]["cases"] == 3
    client.put(f"/rdi/runs/{rid}/review/topic/2", json={"value": ["Carte"]})
    d = client.get(f"/rdi/runs/{rid}/review", params={"task": "topic"}).json()
    assert d["priority"]["topic"] == {"cases": 2, "reviewed": 1}


def test_assign_splits_evenly_and_redistributes_only_what_is_left(client, db, db_org_id):
    rid = _fake_done(client, db)
    people = [_user_row(db, db_org_id, 10 + i, f"{n}@x.it").email for i, n in enumerate("abcd")]
    _user_row(db, db_org_id, 20, "analista@x.it", role="analyst")
    _user_row(db, db_org_id, 21, "spento@x.it", active=False)
    r = db.get(RdiRun, rid)
    ids = [str(i) for i in range(10)]
    r.predictions = {**PRED, "ids": ids, "sentiment": ["neutro"] * 10, "topic": [[]] * 10, "tm_assign": [0] * 10}
    r.review = {**r.review, "tasks": {
        "sentiment": {"criterion": "", "found": 10, "cases": [_case(i, p, "neutro", "sentiment") for i, p in enumerate(ids)]},
        "topic": {"criterion": "", "found": 10, "cases": [_topic(i, p, i < 7, []) for i, p in enumerate(ids)]},
        "topic_modeling": {"criterion": "", "found": 0, "cases": []}}}
    db.commit()
    got = client.post(f"/rdi/runs/{rid}/review-assign", json={"people": people})
    assert got.status_code == 200, got.text
    load = got.json()["assigned"]
    assert sum(load.values()) == 17 and max(load.values()) - min(load.values()) <= 1
    d = client.get(f"/rdi/runs/{rid}/review", params={"task": "topic"}).json()
    assert d["assigned_to"] == people and d["me"] == "test@test.io"
    assert {p["email"] for p in d["people"]} >= set(people) and "spento@x.it" not in {p["email"] for p in d["people"]}
    assert all((c["assignee"] in people) == c["priority"] for c in d["cases"])
    for bad in ("analista@x.it", "spento@x.it", "nessuno@x.it"):
        assert client.post(f"/rdi/runs/{rid}/review-assign", json={"people": [bad]}).status_code == 422
    # ogni caso è di una persona sola, e solo lei può deciderlo
    from app.models import User
    a, b = (db.query(User).filter_by(email=e).one() for e in people[:2])
    url = f"/rdi/runs/{rid}/review/sentiment/0"
    assert client.get(f"/rdi/runs/{rid}/review").json()["cases"][0]["assignee"] == a.email
    _as(b, db_org_id)
    r = client.put(url, json={"value": "neutro", "seen": None})
    assert r.status_code == 409 and "assegnato a a@x.it" in r.json()["detail"]
    for action in ("save", "restore"):
        r = client.post(f"/rdi/runs/{rid}/review/sentiment/bulk", json={"action": action, "items": [
            {"post_id": "1", "value": "neutro"}, {"post_id": "0", "value": "neutro"}]})
        assert r.status_code == 409
    assert db.query(RdiCorrection).count() == 0
    assert client.put(f"/rdi/runs/{rid}/review/topic/9", json={"value": []}).status_code == 200   # concordi: di tutti
    _as(a, db_org_id)
    assert client.put(url, json={"value": "neutro", "seen": None}).status_code == 200
    _as(b, db_org_id)
    assert client.delete(url).status_code == 409
    # nuova divisione: il caso deciso resta a chi l'ha deciso, il resto passa agli altri
    assert client.post(f"/rdi/runs/{rid}/review-assign", json={"people": [people[0], people[3]]}).json() == {
        "assigned": {people[0]: 8, people[3]: 8}}
    cs = client.get(f"/rdi/runs/{rid}/review").json()["cases"]
    assert cs[0]["assignee"] == people[0] and {c["assignee"] for c in cs} == {people[0], people[3]}
    # chi ha deciso non è più fra i revisori: il caso torna aperto
    assert client.post(f"/rdi/runs/{rid}/review-assign", json={"people": [people[3]]}).json() == {"assigned": {people[3]: 16}}
    assert client.get(f"/rdi/runs/{rid}/review").json()["cases"][0]["assignee"] is None
    assert client.post(f"/rdi/runs/{rid}/review-assign", json={"people": []}).status_code == 200
    assert all(c["assignee"] is None for c in client.get(f"/rdi/runs/{rid}/review").json()["cases"])


def test_assign_can_leave_out_topic_modeling(client, db):
    rid = _fake_done(client, db)
    from app.models import User
    me = db.query(User).filter(User.role.in_(("owner", "admin"))).first()
    email = me.email if me else _user_row(db, db.get(RdiRun, rid).org_id, 10, "a@x.it").email
    url = f"/rdi/runs/{rid}/review-assign"
    assert client.post(url, json={"people": [email], "tasks": ["sentiment", "topic"]}).json() == {"assigned": {email: 1}}
    tm = client.get(f"/rdi/runs/{rid}/review", params={"task": "topic_modeling"}).json()["cases"]
    assert [c["assignee"] for c in tm] == [None]
    assert client.post(url, json={"people": [email]}).json() == {"assigned": {email: 2}}         # predefinito: tutti
    assert client.post(url, json={"people": [email], "tasks": ["boh"]}).status_code == 422


def test_second_person_does_not_overwrite_silently(client, db, db_org_id):
    rid = _fake_done(client, db)
    a, b = _user_row(db, db_org_id, 10, "a@x.it"), _user_row(db, db_org_id, 11, "b@x.it")
    url = f"/rdi/runs/{rid}/review/sentiment/2"
    get = lambda: client.get(f"/rdi/runs/{rid}/review").json()["cases"][0]["decision"]  # noqa: E731
    _as(a, db_org_id)
    assert client.put(url, json={"value": "negativo", "seen": None}).status_code == 200
    assert client.put(url, json={"value": "positivo", "seen": None}).status_code == 200    # le proprie si cambiano
    _as(b, db_org_id)
    r = client.put(url, json={"value": "neutro", "seen": None})                            # b non l'aveva vista
    assert r.status_code == 409 and "a@x.it" in r.json()["detail"] and "positivo" in r.json()["detail"]
    r = client.post(f"/rdi/runs/{rid}/review/sentiment/bulk", json={"items": [{"post_id": "2", "value": "neutro", "seen": None}]})
    assert r.status_code == 409 and get()["value"] == "positivo"
    assert client.delete(url, params={"seen": "2020-01-01T00:00:00"}).status_code == 409
    old = get()["created_at"]
    assert client.put(url, json={"value": "neutro", "seen": old}).status_code == 200       # vista e cambiata apposta
    assert get()["decided_by"] == "b@x.it"
    _as(a, db_org_id)
    assert client.put(url, json={"value": "negativo", "seen": old}).status_code == 409
    assert client.delete(url, params={"seen": get()["created_at"]}).status_code == 204
    r = client.put(url, json={"value": "negativo", "seen": old})                           # nel frattempo ripristinato
    assert r.status_code == 409 and "ripristinato" in r.json()["detail"]
