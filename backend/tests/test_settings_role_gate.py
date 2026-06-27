"""Test: /settings/llm-keys è accessibile solo ad admin/owner — i member ottengono 403."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import sessionmaker

from app.models import Organization, User
from app.models import Session as DbSession
from app.security.passwords import hash_password
from app.security.tokens import new_token


def _make_user(s, org_id: int, email: str, role: str) -> str:
    """Crea un utente con sessione reale; ritorna il cookie plain-token."""
    u = User(
        org_id=org_id,
        email=email,
        password_hash=hash_password("x"),
        name=role,
        role=role,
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
    return plain


def _setup_org(db_engine) -> dict:
    """Crea un'org con un owner, un admin e un member; ritorna i cookie."""
    S = sessionmaker(bind=db_engine)
    with S() as s:
        org = Organization(name="RoleGateOrg")
        s.add(org)
        s.flush()
        owner_cookie = _make_user(s, org.id, "owner@rg.io", "owner")
        admin_cookie = _make_user(s, org.id, "admin@rg.io", "admin")
        member_cookie = _make_user(s, org.id, "member@rg.io", "member")
        s.commit()
        return {
            "owner": owner_cookie,
            "admin": admin_cookie,
            "member": member_cookie,
        }


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

_PROVIDER = "openrouter"


def _set_cookie(raw_client, cookie: str):
    raw_client.cookies.clear()
    raw_client.cookies.set("ri_session", cookie)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_member_cannot_get_llm_keys(raw_client, db_engine):
    cookies = _setup_org(db_engine)
    _set_cookie(raw_client, cookies["member"])
    r = raw_client.get("/settings/llm-keys")
    assert r.status_code == 403, f"Expected 403, got {r.status_code}: {r.text}"


def test_member_cannot_put_llm_key(raw_client, db_engine):
    cookies = _setup_org(db_engine)
    _set_cookie(raw_client, cookies["member"])
    r = raw_client.put(f"/settings/llm-keys/{_PROVIDER}", json={"key": "sk-should-fail"})
    assert r.status_code == 403, f"Expected 403, got {r.status_code}: {r.text}"


def test_member_cannot_delete_llm_key(raw_client, db_engine):
    cookies = _setup_org(db_engine)
    _set_cookie(raw_client, cookies["member"])
    r = raw_client.delete(f"/settings/llm-keys/{_PROVIDER}")
    assert r.status_code == 403, f"Expected 403, got {r.status_code}: {r.text}"


def test_member_cannot_test_llm_key(raw_client, db_engine):
    cookies = _setup_org(db_engine)
    _set_cookie(raw_client, cookies["member"])
    r = raw_client.post(f"/settings/llm-keys/{_PROVIDER}/test")
    assert r.status_code == 403, f"Expected 403, got {r.status_code}: {r.text}"


def test_admin_can_get_llm_keys(raw_client, db_engine):
    cookies = _setup_org(db_engine)
    _set_cookie(raw_client, cookies["admin"])
    r = raw_client.get("/settings/llm-keys")
    assert r.status_code == 200, f"Expected 200, got {r.status_code}: {r.text}"


def test_admin_can_put_llm_key(raw_client, db_engine):
    cookies = _setup_org(db_engine)
    _set_cookie(raw_client, cookies["admin"])
    r = raw_client.put(f"/settings/llm-keys/{_PROVIDER}", json={"key": "sk-admin-key"})
    assert r.status_code == 200, f"Expected 200, got {r.status_code}: {r.text}"


def test_owner_can_get_llm_keys(raw_client, db_engine):
    cookies = _setup_org(db_engine)
    _set_cookie(raw_client, cookies["owner"])
    r = raw_client.get("/settings/llm-keys")
    assert r.status_code == 200, f"Expected 200, got {r.status_code}: {r.text}"


def test_owner_can_put_llm_key(raw_client, db_engine):
    cookies = _setup_org(db_engine)
    _set_cookie(raw_client, cookies["owner"])
    r = raw_client.put(f"/settings/llm-keys/{_PROVIDER}", json={"key": "sk-owner-key"})
    assert r.status_code == 200, f"Expected 200, got {r.status_code}: {r.text}"
