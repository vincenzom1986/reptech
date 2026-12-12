"""Requisiti di servizio: avvisi di manutenzione (RNF-LIV-OBB-002), Help Desk (RNF-LIV-OBB-006),
manuali (RNF-DOC-OBB-001), configurazione parametrica."""
from datetime import datetime, timedelta, timezone

import pytest

from app.api.deps import AuthCtx, get_current_user
from app.api.service import get_email_sender
from app.main import app
from app.models import AuditEvent, User


class Outbox:
    def __init__(self, fail=()):
        self.sent, self.fail = [], set(fail)

    def send(self, to, subject, body):
        if to in self.fail:
            raise RuntimeError("smtp")
        self.sent.append((to, subject, body))


@pytest.fixture
def outbox(client):
    box = Outbox()
    app.dependency_overrides[get_email_sender] = lambda: box
    return box


def _as_member(db_org_id, uid=7):
    u = User(id=uid, org_id=db_org_id, email=f"u{uid}@banca.it", password_hash="x", name="U", role="member", email_verified=True)
    app.dependency_overrides[get_current_user] = lambda: AuthCtx(user=u, org_id=db_org_id, role="member")


def _when(hours):
    return (datetime.now(timezone.utc) + timedelta(hours=hours)).isoformat()


def test_notice_is_published_emailed_and_shown(client, outbox, db):
    client.put("/service/config", json={"maintenance": {"contacts": ["Ref1@Banca.it", "ref2@banca.it"]}})
    r = client.post("/service/notices", json={"starts_at": _when(30), "ends_at": _when(32), "message": "Aggiornamento"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["state"] == "programmato" and body["late"] is False and body["emailed_to"] == 2
    assert [m[0] for m in outbox.sent] == ["ref1@banca.it", "ref2@banca.it"]
    assert "non sarà disponibile" in outbox.sent[0][2] and "Aggiornamento" in outbox.sent[0][2]
    cur = client.get("/service/notices/current").json()
    assert len(cur) == 1 and cur[0]["starts_at"] and cur[0]["ends_at"]
    assert db.query(AuditEvent).filter(AuditEvent.event == "service.notice").count() == 1


def test_notice_under_24h_is_flagged_and_bad_dates_rejected(client, outbox):
    r = client.post("/service/notices", json={"starts_at": _when(2), "ends_at": _when(3)})
    assert r.json()["late"] is True and r.json()["no_contacts"] is True
    assert client.post("/service/notices", json={"starts_at": _when(5), "ends_at": _when(4)}).status_code == 422
    assert client.post("/service/notices", json={"starts_at": _when(-5), "ends_at": _when(-4)}).status_code == 422


def test_cancelled_and_past_notices_are_not_shown(client, outbox):
    nid = client.post("/service/notices", json={"starts_at": _when(30), "ends_at": _when(31)}).json()["id"]
    assert client.delete(f"/service/notices/{nid}").json() == {"ok": True}
    assert client.get("/service/notices/current").json() == []
    assert client.get("/service/notices").json()[0]["state"] == "annullato"


def test_one_failing_address_does_not_block_the_notice(client, db_org_id):
    box = Outbox(fail={"rotto@banca.it"})
    app.dependency_overrides[get_email_sender] = lambda: box
    client.put("/service/config", json={"maintenance": {"contacts": ["rotto@banca.it", "ok@banca.it"]}})
    r = client.post("/service/notices", json={"starts_at": _when(30), "ends_at": _when(31)}).json()
    assert r["emailed_to"] == 1 and r["email_failed"] == ["rotto@banca.it"]


def test_member_sees_notices_but_cannot_manage(client, outbox, db_org_id):
    client.post("/service/notices", json={"starts_at": _when(30), "ends_at": _when(31)})
    _as_member(db_org_id)
    assert len(client.get("/service/notices/current").json()) == 1
    assert client.get("/service/notices").status_code == 403
    assert client.post("/service/notices", json={"starts_at": _when(30), "ends_at": _when(31)}).status_code == 403
    assert client.get("/service/config").status_code == 403
    assert client.put("/service/config", json={}).status_code == 403


def test_support_request_gets_unique_reference_and_is_forwarded(client, outbox, db_org_id):
    client.put("/service/config", json={"helpdesk": {"email": "helpdesk@fornitore.it", "tollfree": "800 000 000",
                                                     "international": "+39 06 0000"}})
    _as_member(db_org_id)
    a = client.post("/service/support", json={"kind": "malfunzionamento", "lang": "en", "subject": "Report fails",
                                              "body": "The PDF report does not download.", "section": "rt-report"})
    b = client.post("/service/support", json={"kind": "assistenza", "subject": "Filtri", "body": "Come filtro per ente?"})
    assert a.status_code == 200 and b.status_code == 200
    ra, rb = a.json()["reference"], b.json()["reference"]
    assert ra.startswith("HD-") and rb.startswith("HD-") and ra != rb
    assert outbox.sent[0][0] == "helpdesk@fornitore.it" and ra in outbox.sent[0][1] and a.json()["forwarded"] is True
    assert client.get("/service/helpdesk").json()["tollfree"] == "800 000 000"
    assert [r["reference"] for r in client.get("/service/support").json()] == [rb, ra]
    assert client.get("/service/support?scope=all").status_code == 403
    _as_member(db_org_id, uid=8)                       # un altro utente non vede le richieste altrui
    assert client.get("/service/support").json() == []


def test_support_validation(client, outbox):
    assert client.post("/service/support", json={"kind": "altro", "subject": "abc", "body": "x" * 20}).status_code == 422
    assert client.post("/service/support", json={"kind": "assistenza", "subject": "", "body": "x" * 20}).status_code == 422


def test_config_validation(client):
    assert client.put("/service/config", json={"maintenance": {"contacts": ["non-una-mail"]}}).status_code == 422
    assert client.put("/service/config", json={"directory": {"users": {"format": "xls"}}}).status_code == 422
    assert client.put("/service/config", json={"directory": {"roles": {"user_codes": ["A"], "supervisor_codes": ["a"]}}}).status_code == 422
    r = client.put("/service/config", json={"directory": {"users": {"format": "json"}}, "sconosciuto": 1})
    assert r.status_code == 200 and r.json()["directory"]["users"]["format"] == "json" and "sconosciuto" not in r.json()
    assert client.get("/service/config").json()["directory"]["roles"]["format"] == "csv"      # il resto resta ai default


def test_manuals_by_profile(client, db_org_id):
    assert [m["key"] for m in client.get("/service/manuals").json()] == ["user", "supervisor"]
    r = client.get("/service/manuals/supervisor.pdf")
    assert r.status_code == 200 and r.content[:5] == b"%PDF-" and "attachment" in r.headers["content-disposition"]
    _as_member(db_org_id)
    assert [m["key"] for m in client.get("/service/manuals").json()] == ["user"]
    assert client.get("/service/manuals/user.pdf").content[:5] == b"%PDF-"
    assert client.get("/service/manuals/supervisor.pdf").status_code == 404


def test_manual_text_has_no_unfilled_placeholders_and_shows_contacts():
    import re
    from app.service import config as sc, manuals
    cfg = sc.validate({"helpdesk": {"tollfree": "800 123 456"}})
    for key in ("user", "supervisor"):
        md = manuals.markdown(key, cfg)
        assert not re.search(r"\{[a-z_]+\}", md), key
        assert "800 123 456" in md
    assert "Monitoraggio dei modelli" in manuals.markdown("supervisor", cfg)
    assert "## 6." not in manuals.markdown("user", cfg)


def test_without_smtp_nothing_is_reported_as_sent(client):
    from app.email.sender import ConsoleEmailSender
    app.dependency_overrides[get_email_sender] = lambda: ConsoleEmailSender()
    client.put("/service/config", json={"maintenance": {"contacts": ["ref@banca.it"]}, "helpdesk": {"email": "hd@fornitore.it"}})
    r = client.post("/service/notices", json={"starts_at": _when(30), "ends_at": _when(31)}).json()
    assert r["no_mail"] is True and r["emailed_to"] == 0 and r["emailed_at"] is None
    s = client.post("/service/support", json={"kind": "assistenza", "subject": "Prova", "body": "Una richiesta di prova."}).json()
    assert s["forwarded"] is False and s["reference"].startswith("HD-")
