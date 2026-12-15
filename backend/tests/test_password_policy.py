"""Regole delle password delle utenze locali di amministrazione (RNF-SEC-OBB-003)."""
from datetime import datetime, timedelta, timezone

import pytest

from app.config import settings
from app.models import PasswordHistory, User
from app.security import password_policy as pp
from app.security.passwords import hash_password

GOOD = "Una-Password-Lunga-1!"


@pytest.fixture(autouse=True)
def strict(monkeypatch):
    monkeypatch.setattr(settings, "password_policy_strict", True)


def _user(db, org_id, pw=GOOD, **kw):
    u = User(org_id=org_id, email=kw.pop("email", "admin@fornitore.it"), password_hash="", name="Admin",
             role="owner", email_verified=True, **kw)
    pp.set_password(db, u, pw)
    db.commit()
    return u


@pytest.mark.parametrize("pw,missing", [
    ("Corta-1!", "almeno 15 caratteri"),
    ("tutta-minuscola-123!", "una lettera maiuscola"),
    ("TUTTA-MAIUSCOLA-123!", "una lettera minuscola"),
    ("Senza-Cifre-Per-Niente!", "una cifra"),
    ("SenzaSpeciali1234567", "un carattere speciale"),
])
def test_weak_passwords_are_refused(pw, missing):
    assert any(missing in p for p in pp.problems(pw))


def test_good_password_is_accepted_and_error_never_contains_the_password(db, db_org_id):
    assert pp.problems(GOOD) == []
    u = User(org_id=db_org_id, email="a@f.it", password_hash="", name="A", role="owner")
    with pytest.raises(pp.PasswordPolicyError) as e:
        pp.set_password(db, u, "debole")
    assert "debole" not in str(e.value)


def test_last_15_passwords_cannot_be_reused(db, db_org_id, monkeypatch):
    monkeypatch.setattr(settings, "password_history", 3)
    u = _user(db, db_org_id)
    for i in range(3):
        pp.set_password(db, u, f"{GOOD}-{i}")
    db.commit()
    with pytest.raises(pp.PasswordPolicyError, match="ultime 3"):
        pp.set_password(db, u, f"{GOOD}-1")
    pp.set_password(db, u, GOOD)                       # la più vecchia è uscita dallo storico
    assert db.query(PasswordHistory).filter(PasswordHistory.user_id == u.id).count() == 3


def test_status_expiry_and_warning(db, db_org_id):
    u = _user(db, db_org_id)
    assert pp.status(u) == {**pp.status(u), "must_change": False, "warn": False, "days_left": 59}
    u.password_changed_at = datetime.now(timezone.utc) - timedelta(days=55)
    st = pp.status(u)
    assert st["warn"] is True and st["must_change"] is False and st["days_left"] == 4
    u.password_changed_at = datetime.now(timezone.utc) - timedelta(days=61)
    assert pp.status(u)["must_change"] is True
    u.password_changed_at, u.must_change_password = datetime.now(timezone.utc), True
    assert pp.status(u)["must_change"] is True
    u.source = "bank"
    assert pp.status(u)["must_change"] is False


def _login(c, pw=GOOD):
    return c.post("/auth/login", json={"email": "admin@fornitore.it", "password": pw})


def test_expired_password_blocks_everything_until_changed(raw_client, db, db_org_id):
    u = _user(db, db_org_id)
    u.password_changed_at = datetime.now(timezone.utc) - timedelta(days=61)
    db.commit()
    assert _login(raw_client).status_code == 200
    r = raw_client.get("/projects")
    assert r.status_code == 403 and r.headers["x-password-change"] == "required"
    me = raw_client.get("/auth/me").json()
    assert me["password"]["must_change"] is True and me["password"]["rules"]["min_length"] == 15

    bad = raw_client.post("/auth/password-change", json={"current_password": "sbagliata", "new_password": GOOD + "x"})
    assert bad.status_code == 400
    weak = raw_client.post("/auth/password-change", json={"current_password": GOOD, "new_password": "corta"})
    assert weak.status_code == 422 and "15 caratteri" in weak.json()["detail"]
    same = raw_client.post("/auth/password-change", json={"current_password": GOOD, "new_password": GOOD})
    assert same.status_code == 422 and "ultime" in same.json()["detail"]
    ok = raw_client.post("/auth/password-change", json={"current_password": GOOD, "new_password": GOOD + "-nuova"})
    assert ok.status_code == 200 and ok.json()["password"]["must_change"] is False
    assert raw_client.get("/projects").status_code == 200
    raw_client.post("/auth/logout")
    assert _login(raw_client).status_code == 401 and _login(raw_client, GOOD + "-nuova").status_code == 200


def test_register_and_reset_apply_the_rules(raw_client, db):
    assert raw_client.post("/auth/register", json={"email": "x@f.it", "password": "corta"}).status_code == 422
    assert db.query(User).filter(User.email == "x@f.it").count() == 0
    assert raw_client.post("/auth/register", json={"email": "x@f.it", "password": GOOD}).status_code == 200
    assert db.query(User).filter(User.email == "x@f.it").one().password_changed_at is not None


def test_bank_and_inactive_users_cannot_login_with_password(raw_client, db, db_org_id):
    db.add(User(org_id=db_org_id, email="anna@banca.it", password_hash=hash_password(GOOD), name="A", role="member",
                email_verified=True, source="bank"))
    u = _user(db, db_org_id)
    db.commit()
    assert raw_client.post("/auth/login", json={"email": "anna@banca.it", "password": GOOD}).status_code == 401
    assert _login(raw_client).status_code == 200
    u.active = False
    db.commit()
    assert raw_client.get("/auth/me").status_code == 401          # sessione aperta ma utenza disattivata
    assert _login(raw_client).status_code == 401


def test_expiry_notice_is_sent_once(db, db_org_id):
    u = _user(db, db_org_id)
    u.password_changed_at = datetime.now(timezone.utc) - timedelta(days=55)
    db.commit()

    class Box:
        sent = []
        def send(self, to, subject, body):
            self.sent.append((to, body))

    assert pp.notify_expiring(db, Box()) == 1 and pp.notify_expiring(db, Box()) == 0
    assert Box.sent[0][0] == "admin@fornitore.it" and GOOD not in Box.sent[0][1]
