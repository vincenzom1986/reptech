"""Registro di sicurezza, blocco degli accessi (RNF-SEC-OBB-010/011/012) e banner nella pagina di
accesso (RNF-PRIV-OBB-003)."""
from datetime import datetime, timedelta, timezone

import pytest

from app.config import settings
from app.models import AuditEvent, Organization, Project, User
from app.security import audit
from app.security.passwords import hash_password

PWD = "Password-Giusta-1"


def _user(db, org_id, email="anna@banca.it", role="member"):
    u = User(org_id=org_id, email=email, password_hash=hash_password(PWD), name="Anna", role=role, email_verified=True)
    db.add(u)
    db.commit()
    return u


def _events(db, event=None):
    q = db.query(AuditEvent).order_by(AuditEvent.id)
    return [e for e in q if event is None or e.event == event]


def _login(c, email="anna@banca.it", password=PWD, **kw):
    return c.post("/auth/login", json={"email": email, "password": password, **kw})


def test_login_ok_and_fail_are_logged(raw_client, db, db_org_id):
    _user(db, db_org_id)
    r = _login(raw_client, password="sbagliata")
    assert r.status_code == 401 and "Credenziali non valide" in r.json()["detail"]
    assert _login(raw_client, email="nessuno@x.it").status_code == 401
    assert _login(raw_client).status_code == 200
    ev = _events(db, "auth.login")
    assert [(e.outcome, (e.detail or {}).get("reason")) for e in ev] == [
        ("fail", "password errata"), ("fail", "utente sconosciuto"), ("ok", None)]
    assert ev[0].org_id == db_org_id and ev[1].org_id is None and ev[1].user_email == "nessuno@x.it"
    assert all(e.ip for e in ev)                                   # IP del client registrato
    raw_client.post("/auth/logout")
    assert _events(db, "auth.logout")[0].user_email == "anna@banca.it"


def test_account_locked_after_too_many_attempts(raw_client, db, db_org_id, monkeypatch):
    monkeypatch.setattr(settings, "login_max_attempts", 3)
    u = _user(db, db_org_id)
    for _ in range(3):
        assert _login(raw_client, password="no").status_code == 401
    assert len(_events(db, "auth.locked")) == 1
    r = _login(raw_client)                                         # password giusta ma account bloccato
    assert r.status_code == 401
    assert r.json()["detail"] == _login(raw_client, email="nessuno@x.it").json()["detail"]   # non rivela il blocco
    db.refresh(u)
    u.locked_until = datetime.now(timezone.utc) - timedelta(minutes=1)          # blocco scaduto
    db.commit()
    assert _login(raw_client).status_code == 200
    db.refresh(u)
    assert u.failed_logins == 0 and u.locked_until is None


def test_failed_counter_resets_on_success(raw_client, db, db_org_id, monkeypatch):
    monkeypatch.setattr(settings, "login_max_attempts", 3)
    _user(db, db_org_id)
    _login(raw_client, password="no")
    _login(raw_client, password="no")
    assert _login(raw_client).status_code == 200
    raw_client.post("/auth/logout")
    _login(raw_client, password="no")
    _login(raw_client, password="no")
    assert _login(raw_client).status_code == 200                   # 2+2 errori non consecutivi: nessun blocco
    assert _events(db, "auth.locked") == []


def test_access_denied_and_other_org_are_logged(raw_client, db, db_org_id):
    _user(db, db_org_id)
    other = Organization(name="Altra")
    db.add(other)
    db.commit()
    p = Project(name="riservato", org_id=other.id)
    db.add(p)
    db.commit()
    _login(raw_client)
    assert raw_client.get("/audit/events").status_code == 403     # member: registro solo per il Supervisor
    assert raw_client.get(f"/projects/{p.id}/datasets").status_code == 404
    denied = _events(db, "access.denied")[0]
    assert denied.outcome == "fail" and denied.detail["path"] == "/audit/events"
    assert _events(db, "access.other_org")[0].detail == {"project_id": p.id}


def test_config_and_member_changes_are_logged(client, db, db_org_id):
    m = _user(db, db_org_id, email="bruno@banca.it")
    assert client.patch(f"/orgs/members/{m.id}", json={"role": "admin"}).status_code == 200
    pid = client.post("/projects", json={"name": "RT", "kind": "reptech"}).json()["id"]
    assert client.put(f"/projects/{pid}/reptech/field-rules/report.anno", json={"min": 2020}).status_code == 200
    assert client.put("/help/rt-home/tutti", json={"title": "T", "body": "B"}).status_code == 200
    kinds = [e.event for e in _events(db)]
    assert {"org.member_role", "project.create", "config.field_rule", "config.help"} <= set(kinds)
    role = _events(db, "org.member_role")[0]
    assert role.detail == {"member": "bruno@banca.it", "from": "member", "to": "admin"}


def test_supervisor_reads_filters_exports_and_verifies(client, db, db_org_id):
    for i in range(3):
        audit.record(db, "auth.login", outcome="fail", org_id=db_org_id, email=f"x{i}@t.it")
    audit.record(db, "auth.login", org_id=db_org_id, email="ok@t.it")
    other = Organization(name="Altra")
    db.add(other)
    db.commit()
    audit.record(db, "auth.login", org_id=other.id, email="altra@t.it")
    r = client.get("/audit/events", params={"event": "auth", "outcome": "fail"})
    assert r.status_code == 200 and r.headers["X-Total-Count"] == "3"
    assert {e["user"] for e in r.json()} == {"x0@t.it", "x1@t.it", "x2@t.it"}          # solo la propria organizzazione
    assert r.json()[0]["label"] == "Accesso"
    csv = client.get("/audit/events.csv").content.decode("utf-8-sig")
    assert csv.splitlines()[0].startswith("id;data_ora_utc;evento") and "altra@t.it" not in csv
    assert _events(db, "audit.export")                                   # anche l'esportazione è registrata
    a = client.get("/audit/alerts").json()
    assert a["failed_logins"] == 3 and a["alert"] is False
    v = client.get("/audit/verify").json()
    assert v["ok"] and v["checked"] == len(_events(db))
    assert client.get("/audit/events", params={"from": "ieri"}).status_code == 422


def test_chain_detects_tampering(db, db_org_id):
    for i in range(4):
        audit.record(db, "auth.login", org_id=db_org_id, email=f"u{i}@t.it")
    assert audit.verify_chain(db) == {"ok": True, "checked": 4, "broken_at": None}
    ev = _events(db)[1]
    if db.bind.dialect.name == "postgresql":
        pytest.skip("su Postgres di test (create_all) il trigger non c'è; la catena è verificata su SQLite")
    ev.user_email = "altro@t.it"                                        # manomissione a posteriori
    db.commit()
    res = audit.verify_chain(db)
    assert res["ok"] is False and res["broken_at"] == ev.id


def test_chain_detects_deletion(db, db_org_id):
    if db.bind.dialect.name == "postgresql":
        pytest.skip("vedi sopra")
    for i in range(3):
        audit.record(db, "auth.login", org_id=db_org_id, email=f"u{i}@t.it")
    mid = _events(db)[1]
    db.delete(mid)
    db.commit()
    res = audit.verify_chain(db)
    assert res["ok"] is False and res["broken_at"] == _events(db)[1].id


# --- banner nella pagina di accesso --------------------------------------------------------------

def test_login_notice_absent_by_default(raw_client):
    assert raw_client.get("/login-notice").json() == {"notice": None}


def test_login_notice_requires_acceptance(raw_client, db, db_org_id, monkeypatch):
    monkeypatch.setattr(settings, "login_notice_title", "Condizioni d'uso")
    monkeypatch.setattr(settings, "login_notice_text", "Uso riservato al personale autorizzato.")
    monkeypatch.setattr(settings, "login_notice_require_accept", True)
    _user(db, db_org_id)
    n = raw_client.get("/login-notice").json()["notice"]
    assert n["title"] == "Condizioni d'uso" and n["require_accept"] and len(n["version"]) == 16
    r = _login(raw_client)
    assert r.status_code == 422 and "condizioni d'uso" in r.json()["detail"]
    assert _login(raw_client, notice_version="vecchia").status_code == 422      # testo cambiato → riaccettare
    assert _login(raw_client, notice_version=n["version"]).status_code == 200
    assert _events(db, "auth.login")[-1].detail == {"notice_version": n["version"]}


def test_login_notice_informative_only(raw_client, db, db_org_id, monkeypatch):
    monkeypatch.setattr(settings, "login_notice_text", "Informativa privacy: …")
    _user(db, db_org_id)
    assert raw_client.get("/login-notice").json()["notice"]["require_accept"] is False
    assert _login(raw_client).status_code == 200
