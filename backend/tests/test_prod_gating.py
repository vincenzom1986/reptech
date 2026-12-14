"""
Tests for prod-gating of dev_link and secure-cookie (M5.2a Task 2).

- dev (default app_env="dev"): register/password-reset return a non-null dev_link.
- prod (monkeypatch app_env="prod"): register, password-reset, invite return dev_link is None.
- cookie: login in prod → Set-Cookie header contains "Secure"; in dev → it does NOT.
"""
from datetime import datetime, timedelta, timezone

import smtplib

import pytest
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.models import Organization, User
from app.models.auth import Session as DbSession
from app.security.passwords import hash_password
from app.security.tokens import new_token


class _QuietSMTP:
    """Server di posta di test: in produzione senza server l'invio fallisce apposta (email/org_config.py)."""
    def __init__(self, *a, **k): pass
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def starttls(self, *a, **k): pass
    def login(self, *a, **k): pass
    def send_message(self, *a, **k): pass


@pytest.fixture
def mail_server(monkeypatch):
    monkeypatch.setattr(settings, "smtp_host", "smtp.test.local")
    monkeypatch.setattr(smtplib, "SMTP", _QuietSMTP)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _register(c, email="a@t.io"):
    return c.post("/auth/register", json={"email": email, "password": "pw12345678", "org_name": "Org"})


def _make_verified_user(db_engine, *, email: str, password: str = "pw12345678") -> str:
    """Insert a verified User + DbSession; return cookie plain token."""
    S = sessionmaker(bind=db_engine)
    with S() as s:
        org = Organization(name="TestOrg")
        s.add(org)
        s.flush()
        u = User(
            org_id=org.id,
            email=email,
            password_hash=hash_password(password),
            name="Test",
            role="owner",
            email_verified=True,
        )
        s.add(u)
        s.flush()
        plain, h = new_token()
        s.add(DbSession(
            user_id=u.id,
            token_hash=h,
            expires_at=datetime.now(timezone.utc) + timedelta(days=7),
        ))
        s.commit()
        return plain


def _make_org_with_admin(db_engine, *, org_name: str = "Org") -> tuple[int, str]:
    """Create org + admin user + session; return (org_id, cookie_plain)."""
    S = sessionmaker(bind=db_engine)
    with S() as s:
        org = Organization(name=org_name)
        s.add(org)
        s.flush()
        u = User(
            org_id=org.id,
            email=f"admin-{org_name}@t.io",
            password_hash=hash_password("pw12345678"),
            name="Admin",
            role="admin",
            email_verified=True,
        )
        s.add(u)
        s.flush()
        plain, h = new_token()
        s.add(DbSession(
            user_id=u.id,
            token_hash=h,
            expires_at=datetime.now(timezone.utc) + timedelta(days=7),
        ))
        s.commit()
        return org.id, plain


# ---------------------------------------------------------------------------
# dev_link tests
# ---------------------------------------------------------------------------

def test_devlink_present_in_dev(raw_client):
    r = _register(raw_client, "dev1@t.io")
    assert r.status_code == 200 and r.json()["dev_link"]   # dev: link presente


def test_devlink_suppressed_in_prod(raw_client, monkeypatch, mail_server):
    monkeypatch.setattr(settings, "app_env", "prod")
    r = _register(raw_client, "prod1@t.io")
    assert r.status_code == 200 and r.json()["dev_link"] is None   # prod: soppresso


def test_password_reset_devlink_present_in_dev(raw_client):
    _register(raw_client, "u_dev@t.io")
    r = raw_client.post("/auth/password-reset/request", json={"email": "u_dev@t.io"})
    assert r.status_code == 200 and r.json()["dev_link"] is not None


def test_password_reset_devlink_suppressed_in_prod(raw_client, monkeypatch, mail_server):
    _register(raw_client, "u@t.io")
    monkeypatch.setattr(settings, "app_env", "prod")
    r = raw_client.post("/auth/password-reset/request", json={"email": "u@t.io"})
    assert r.status_code == 200 and r.json()["dev_link"] is None


def test_invite_devlink_suppressed_in_prod(raw_client, db_engine, monkeypatch, mail_server):
    """In prod, POST /orgs/invitations returns dev_link is None."""
    _, admin_cookie = _make_org_with_admin(db_engine, org_name="InvOrg")
    raw_client.cookies.set(settings.session_cookie_name, admin_cookie)

    monkeypatch.setattr(settings, "app_env", "prod")
    resp = raw_client.post("/orgs/invitations", json={"email": "invitee@t.io", "role": "member"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["dev_link"] is None

    raw_client.cookies.clear()


def test_invite_devlink_present_in_dev(raw_client, db_engine):
    """In dev (default), POST /orgs/invitations returns a non-null dev_link."""
    _, admin_cookie = _make_org_with_admin(db_engine, org_name="InvOrgDev")
    raw_client.cookies.set(settings.session_cookie_name, admin_cookie)

    resp = raw_client.post("/orgs/invitations", json={"email": "invitee_dev@t.io", "role": "member"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["dev_link"] is not None

    raw_client.cookies.clear()


# ---------------------------------------------------------------------------
# Cookie Secure tests
# ---------------------------------------------------------------------------

def test_cookie_secure_in_prod(raw_client, db_engine, monkeypatch, mail_server):
    """Login in prod → Set-Cookie header contains 'Secure'."""
    _make_verified_user(db_engine, email="secure@t.io", password="pw12345678")

    monkeypatch.setattr(settings, "app_env", "prod")
    r = raw_client.post("/auth/login", json={"email": "secure@t.io", "password": "pw12345678"})
    assert r.status_code == 200, r.text
    cookie_header = r.headers.get("set-cookie", "")
    assert "secure" in cookie_header.lower(), f"Expected 'Secure' in Set-Cookie header, got: {cookie_header!r}"


def test_cookie_not_secure_in_dev(raw_client, db_engine):
    """Login in dev (default) → Set-Cookie header does NOT contain 'Secure'."""
    _make_verified_user(db_engine, email="nosecure@t.io", password="pw12345678")

    r = raw_client.post("/auth/login", json={"email": "nosecure@t.io", "password": "pw12345678"})
    assert r.status_code == 200, r.text
    cookie_header = r.headers.get("set-cookie", "")
    assert "secure" not in cookie_header.lower(), f"Expected no 'Secure' in Set-Cookie header, got: {cookie_header!r}"
