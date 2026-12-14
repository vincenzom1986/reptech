"""Posta in uscita configurabile da «Amministrazione» (SMTP per organizzazione)."""
import smtplib

import pytest

from app.api.deps import AuthCtx, get_current_user
from app.config import settings
from app.email import org_config
from app.email.sender import ConsoleEmailSender, SmtpEmailSender
from app.main import app
from app.models import AuditEvent, ServiceConfig, User
from app.security import crypto

SECRET = "abcd efgh ijkl mnop"
GMAIL = {"enabled": True, "host": "smtp.gmail.com", "port": 587, "security": "starttls",
         "username": "reptech.prova@gmail.com", "from_address": "reptech.prova@gmail.com", "password": SECRET}


class FakeSMTP:
    """smtplib finto: registra le chiamate, può rifiutare il login."""
    calls: list = []
    fail_login = False

    def __init__(self, host, port, timeout=None, context=None):
        FakeSMTP.calls.append(("connect", type(self).__name__, host, port, timeout))

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def starttls(self, context=None):
        FakeSMTP.calls.append(("starttls",))

    def login(self, user, password):
        if FakeSMTP.fail_login:
            raise smtplib.SMTPAuthenticationError(535, b"5.7.8 Username and Password not accepted")
        FakeSMTP.calls.append(("login", user, password))

    def send_message(self, msg):
        FakeSMTP.calls.append(("send", msg["From"], msg["To"], msg["Subject"]))


class FakeSMTPSSL(FakeSMTP):
    pass


@pytest.fixture
def fake_smtp(monkeypatch):
    FakeSMTP.calls, FakeSMTP.fail_login = [], False
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(smtplib, "SMTP_SSL", FakeSMTPSSL)
    monkeypatch.setattr(settings, "smtp_host", None)
    return FakeSMTP


def _as_member(org_id):
    u = User(id=7, org_id=org_id, email="u7@banca.it", password_hash="x", name="U", role="member", email_verified=True)
    app.dependency_overrides[get_current_user] = lambda: AuthCtx(user=u, org_id=org_id, role="member")


def test_password_is_stored_encrypted_and_never_returned(client, db, db_org_id, fake_smtp):
    r = client.put("/service/mail", json=GMAIL)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["password_set"] is True and body["source"] == "interfaccia" and body["from_name"] == "EY RepTech"
    assert "password" not in body and "password_enc" not in body and SECRET not in r.text
    assert SECRET not in client.get("/service/mail").text
    stored = db.query(ServiceConfig).filter(ServiceConfig.org_id == db_org_id).one().data["mail"]
    assert stored["password_enc"] and SECRET not in str(stored)
    assert crypto.decrypt(stored["password_enc"]) == SECRET
    # la configurazione generale non espone la posta e salvarla non la cancella
    assert "mail" not in client.get("/service/config").json()
    client.put("/service/config", json={"helpdesk": {"email": "hd@banca.it"}})
    assert client.get("/service/mail").json()["password_set"] is True
    ev = db.query(AuditEvent).filter(AuditEvent.event == "service.mail").one()
    assert SECRET not in str(ev.detail) and ev.detail["password"] == "cambiata"


def test_empty_password_keeps_the_old_one_and_clear_removes_it(client, db, db_org_id, fake_smtp):
    client.put("/service/mail", json=GMAIL)
    r = client.put("/service/mail", json={**GMAIL, "password": "", "port": 465, "security": "ssl"})
    assert r.json()["password_set"] is True and r.json()["port"] == 465
    r = client.put("/service/mail", json={k: v for k, v in GMAIL.items() if k != "password"})
    assert r.json()["password_set"] is True
    r = client.put("/service/mail", json={**GMAIL, "password": "", "clear_password": True})
    assert r.json()["password_set"] is False


@pytest.mark.parametrize("patch,msg", [
    ({"port": 0}, "porta"), ({"port": 70000}, "porta"), ({"port": "x"}, "porta"),
    ({"from_address": "non-una-mail"}, "mittente"), ({"host": ""}, "server SMTP"),
    ({"security": "tls13"}, "Sicurezza"), ({"from_name": "EY\nBcc: x@y.it"}, "a capo"),
    ({"from_name": "x" * 101}, "Nome del mittente"),
])
def test_validation(client, fake_smtp, patch, msg):
    r = client.put("/service/mail", json={**GMAIL, **patch})
    assert r.status_code == 422 and msg.lower() in r.json()["detail"].lower()


def test_inactive_config_may_have_empty_host(client, fake_smtp):
    r = client.put("/service/mail", json={"enabled": False, "host": ""})
    assert r.status_code == 200 and r.json()["source"] == "console"


def test_precedence_interface_then_env_then_console(client, db, db_org_id, fake_smtp, monkeypatch):
    assert isinstance(org_config.sender_for_org(db, db_org_id), ConsoleEmailSender)
    monkeypatch.setattr(settings, "smtp_host", "smtp.ambiente.local")
    s = org_config.sender_for_org(db, db_org_id)
    assert isinstance(s, SmtpEmailSender) and s.host == "smtp.ambiente.local"
    assert client.get("/service/mail").json()["source"] == "ambiente"
    client.put("/service/mail", json=GMAIL)
    db.expire_all()
    s = org_config.sender_for_org(db, db_org_id)
    assert s.host == "smtp.gmail.com" and s.password == SECRET and s.from_name == "EY RepTech"
    client.put("/service/mail", json={**GMAIL, "enabled": False})
    db.expire_all()
    assert org_config.sender_for_org(db, db_org_id).host == "smtp.ambiente.local"


def test_send_test_email_with_starttls_and_display_name(client, fake_smtp, db):
    client.put("/service/mail", json={**GMAIL, "from_name": "EY RepTech"})
    r = client.post("/service/mail/test", json={"to": "dest@banca.it"})
    assert r.status_code == 200 and r.json()["ok"] is True, r.text
    assert fake_smtp.calls[0] == ("connect", "FakeSMTP", "smtp.gmail.com", 587, 20)
    assert ("starttls",) in fake_smtp.calls
    assert ("login", GMAIL["username"], SECRET) in fake_smtp.calls
    send = [c for c in fake_smtp.calls if c[0] == "send"][0]
    assert send[1] == "EY RepTech <reptech.prova@gmail.com>" and send[2] == "dest@banca.it"
    assert "EY RepTech" in send[3]
    ev = db.query(AuditEvent).filter(AuditEvent.event == "service.mail").order_by(AuditEvent.id.desc()).first()
    assert ev.detail["action"] == "prova" and ev.outcome == "ok"


def test_send_test_email_with_ssl(client, fake_smtp):
    client.put("/service/mail", json={**GMAIL, "port": 465, "security": "ssl"})
    assert client.post("/service/mail/test", json={"to": "dest@banca.it"}).json()["ok"] is True
    assert fake_smtp.calls[0][:4] == ("connect", "FakeSMTPSSL", "smtp.gmail.com", 465)
    assert ("starttls",) not in fake_smtp.calls


def test_auth_failure_gives_readable_message_without_password(client, fake_smtp, db):
    client.put("/service/mail", json=GMAIL)
    fake_smtp.fail_login = True
    r = client.post("/service/mail/test", json={"to": "dest@banca.it"})
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is False and "password per le app" in body["message"] and SECRET not in r.text
    ev = db.query(AuditEvent).filter(AuditEvent.event == "service.mail").order_by(AuditEvent.id.desc()).first()
    assert ev.outcome == "fail" and SECRET not in str(ev.detail)


def test_test_email_without_any_server_is_not_a_success(client, fake_smtp):
    r = client.post("/service/mail/test", json={"to": "dest@banca.it"}).json()
    assert r["ok"] is False and r["source"] == "console"


def test_member_gets_403(client, db_org_id, fake_smtp):
    _as_member(db_org_id)
    assert client.get("/service/mail").status_code == 403
    assert client.put("/service/mail", json=GMAIL).status_code == 403
    assert client.post("/service/mail/test", json={"to": "dest@banca.it"}).status_code == 403


def test_invitation_uses_org_mail_and_failure_does_not_block_retry(client, fake_smtp, monkeypatch):
    monkeypatch.setattr(settings, "smtp_host", "smtp.fittizio.invalid")   # come su Azure oggi
    client.put("/service/mail", json=GMAIL)
    r = client.post("/orgs/invitations", json={"email": "nuovo@banca.it", "role": "member"})
    assert r.status_code == 200, r.text
    send = [c for c in fake_smtp.calls if c[0] == "send"][0]
    assert fake_smtp.calls[0][2] == "smtp.gmail.com" and send[3] == "Invito a EY RepTech"

    fake_smtp.fail_login = True
    r = client.post("/orgs/invitations", json={"email": "altro@banca.it", "role": "member"})
    assert r.status_code == 502 and "password per le app" in r.json()["detail"] and SECRET not in r.text
    assert all(i["email"] != "altro@banca.it" for i in client.get("/orgs/invitations").json())
    fake_smtp.fail_login = False
    assert client.post("/orgs/invitations", json={"email": "altro@banca.it", "role": "member"}).status_code == 200


def test_password_reset_uses_the_recipient_org_mail(client, db, db_org_id, fake_smtp):
    db.add(User(org_id=db_org_id, email="persona@banca.it", password_hash="x", name="P", role="member",
                email_verified=True))
    db.commit()
    client.put("/service/mail", json=GMAIL)
    r = client.post("/auth/password-reset/request", json={"email": "persona@banca.it"})
    assert r.status_code == 200 and r.json()["dev_link"] is None       # spedita davvero, nessun link di sviluppo
    assert any(c[0] == "send" and c[2] == "persona@banca.it" for c in fake_smtp.calls)


def test_test_email_names_the_server_used(client, fake_smtp, monkeypatch):
    # configurazione della pagina non attiva → si usa l'ambiente, e il messaggio lo dice
    monkeypatch.setattr(settings, "smtp_host", "smtp.non-configurato.invalid")
    client.put("/service/mail", json={**GMAIL, "enabled": False})
    monkeypatch.setattr(smtplib, "SMTP", lambda *a, **k: (_ for _ in ()).throw(__import__("socket").gaierror()))
    r = client.post("/service/mail/test", json={"to": "dest@banca.it"}).json()
    assert r["ok"] is False and r["source"] == "ambiente"
    assert "smtp.non-configurato.invalid" in r["message"] and "variabili d'ambiente" in r["message"]
    assert SECRET not in str(r)


def test_test_email_success_names_the_server(client, fake_smtp):
    client.put("/service/mail", json=GMAIL)
    r = client.post("/service/mail/test", json={"to": "dest@banca.it"}).json()
    assert r["ok"] is True and "smtp.gmail.com:587" in r["message"]


def test_prod_without_any_server_fails_clearly(client, fake_smtp, monkeypatch):
    monkeypatch.setattr(settings, "app_env", "prod")
    r = client.post("/service/mail/test", json={"to": "dest@banca.it"}).json()
    assert r["ok"] is False and r["source"] == "nessuna" and "Posta in uscita non configurata" in r["message"]
    assert client.get("/service/mail").json()["source"] == "nessuna"
    r = client.post("/orgs/invitations", json={"email": "nuovo@banca.it", "role": "member"})
    assert r.status_code == 502 and "Posta in uscita non configurata" in r.json()["detail"]
    assert all(i["email"] != "nuovo@banca.it" for i in client.get("/orgs/invitations").json())
