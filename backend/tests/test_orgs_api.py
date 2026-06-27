"""
Tests for /orgs/* (invitations + member management) and /auth/accept-invite.

All role-gated tests use raw_client + real sessions (no get_current_user override).
See conftest.py: raw_client does NOT override get_current_user.
"""
import re
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.models import Organization, User, Invitation
from app.models.auth import Session as DbSession
from app.security.passwords import hash_password
from app.security.tokens import new_token


# ---------------------------------------------------------------------------
# Helpers: create a real org + user + session in the DB
# ---------------------------------------------------------------------------

def _make_user_session(db_engine, *, org_id: int, email: str, role: str, name: str = "U"):
    """Insert a User + DbSession; return (user_id, cookie_plain)."""
    S = sessionmaker(bind=db_engine)
    with S() as s:
        u = User(
            org_id=org_id,
            email=email,
            password_hash=hash_password("pw"),
            name=name,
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
        s.commit()
        return u.id, plain


def _make_org(db_engine, *, name: str = "OrgA"):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        org = Organization(name=name)
        s.add(org)
        s.commit()
        return org.id


def _set_cookie(raw_client, plain: str):
    raw_client.cookies.set(settings.session_cookie_name, plain)


def _clear_cookie(raw_client):
    raw_client.cookies.clear()


# ---------------------------------------------------------------------------
# Fixture: org_a with owner + admin + member
# ---------------------------------------------------------------------------

@pytest.fixture()
def org_setup(db_engine):
    """
    Returns dict with:
      org_id, owner_id, owner_cookie,
      admin_id, admin_cookie,
      member_id, member_cookie
    """
    org_id = _make_org(db_engine, name="OrgA")
    owner_id, owner_cookie = _make_user_session(
        db_engine, org_id=org_id, email="owner@t.io", role="owner", name="Owner"
    )
    admin_id, admin_cookie = _make_user_session(
        db_engine, org_id=org_id, email="admin@t.io", role="admin", name="Admin"
    )
    member_id, member_cookie = _make_user_session(
        db_engine, org_id=org_id, email="member@t.io", role="member", name="Member"
    )
    return {
        "org_id": org_id,
        "owner_id": owner_id,
        "owner_cookie": owner_cookie,
        "admin_id": admin_id,
        "admin_cookie": admin_cookie,
        "member_id": member_id,
        "member_cookie": member_cookie,
    }


# ---------------------------------------------------------------------------
# 1. Admin invites b@t.io (role member) → 200 + dev_link with token
# ---------------------------------------------------------------------------

def test_admin_invite(raw_client, org_setup):
    _set_cookie(raw_client, org_setup["admin_cookie"])
    resp = raw_client.post("/orgs/invitations", json={"email": "b@t.io", "role": "member"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert "id" in body
    assert body["dev_link"] is not None
    # dev_link contains the token in the URL
    assert "token=" in body["dev_link"]


# ---------------------------------------------------------------------------
# 2. accept-invite creates the user, logs them in, verified=True, role=member
# ---------------------------------------------------------------------------

def test_accept_invite(raw_client, org_setup, db_engine):
    _set_cookie(raw_client, org_setup["admin_cookie"])
    invite_resp = raw_client.post(
        "/orgs/invitations", json={"email": "b@t.io", "role": "member"}
    )
    assert invite_resp.status_code == 200, invite_resp.text
    dev_link = invite_resp.json()["dev_link"]
    token = dev_link.split("token=", 1)[1]

    _clear_cookie(raw_client)
    accept_resp = raw_client.post(
        "/auth/accept-invite",
        json={"token": token, "name": "Bob", "password": "secret123"},
    )
    assert accept_resp.status_code == 200, accept_resp.text
    assert accept_resp.json()["ok"] is True

    # Cookie must be set in the response
    assert settings.session_cookie_name in accept_resp.cookies

    # Verify user was created in DB with correct attrs
    S = sessionmaker(bind=db_engine)
    with S() as s:
        user = s.query(User).filter(User.email == "b@t.io").first()
        assert user is not None
        assert user.org_id == org_setup["org_id"]
        assert user.role == "member"
        assert user.email_verified is True
        assert user.name == "Bob"

    # Invitation must be marked accepted
    with S() as s:
        inv = s.query(Invitation).filter(Invitation.email == "b@t.io").first()
        assert inv is not None
        assert inv.status == "accepted"


# ---------------------------------------------------------------------------
# 3. GET /orgs/members shows all members (admin can see them)
# ---------------------------------------------------------------------------

def test_get_members_shows_all(raw_client, org_setup):
    _set_cookie(raw_client, org_setup["admin_cookie"])
    resp = raw_client.get("/orgs/members")
    assert resp.status_code == 200, resp.text
    members = resp.json()
    emails = {m["email"] for m in members}
    assert "owner@t.io" in emails
    assert "admin@t.io" in emails
    assert "member@t.io" in emails


# ---------------------------------------------------------------------------
# 4. Member cannot POST /orgs/invitations → 403
# ---------------------------------------------------------------------------

def test_member_cannot_invite(raw_client, org_setup):
    _set_cookie(raw_client, org_setup["member_cookie"])
    resp = raw_client.post("/orgs/invitations", json={"email": "x@t.io", "role": "member"})
    assert resp.status_code == 403, resp.text


# ---------------------------------------------------------------------------
# 5. Last-owner guard: cannot demote (PATCH) or remove (DELETE) the only owner
# ---------------------------------------------------------------------------

def test_last_owner_patch_guard(raw_client, org_setup):
    """PATCH demoting the only owner → 400."""
    _set_cookie(raw_client, org_setup["admin_cookie"])
    owner_id = org_setup["owner_id"]
    resp = raw_client.patch(f"/orgs/members/{owner_id}", json={"role": "member"})
    assert resp.status_code == 400, resp.text


def test_last_owner_delete_guard(raw_client, org_setup):
    """DELETE removing the only owner → 400."""
    _set_cookie(raw_client, org_setup["admin_cookie"])
    owner_id = org_setup["owner_id"]
    resp = raw_client.delete(f"/orgs/members/{owner_id}")
    assert resp.status_code == 400, resp.text


# ---------------------------------------------------------------------------
# 6. Cross-org isolation: admin of org A cannot see org B's data
# ---------------------------------------------------------------------------

def test_cross_org_isolation(raw_client, org_setup, db_engine):
    """Admin of org A gets empty list for members (or can't read org B's)."""
    # Create org B with its own member
    org_b_id = _make_org(db_engine, name="OrgB")
    _make_user_session(db_engine, org_id=org_b_id, email="orgb@t.io", role="owner", name="OrgBOwner")

    _set_cookie(raw_client, org_setup["admin_cookie"])

    # GET /orgs/members only returns org A's members (org B's member not in list)
    resp = raw_client.get("/orgs/members")
    assert resp.status_code == 200
    emails = {m["email"] for m in resp.json()}
    assert "orgb@t.io" not in emails

    # GET /orgs/invitations only shows org A's invitations
    resp2 = raw_client.get("/orgs/invitations")
    assert resp2.status_code == 200
    # all invitations belong to org A
    for inv in resp2.json():
        assert inv.get("email") != "orgb@t.io"


# ---------------------------------------------------------------------------
# 7. Duplicate invite guard (409 if pending invite already exists)
# ---------------------------------------------------------------------------

def test_duplicate_invite_rejected(raw_client, org_setup):
    _set_cookie(raw_client, org_setup["admin_cookie"])
    raw_client.post("/orgs/invitations", json={"email": "dup@t.io", "role": "member"})
    resp2 = raw_client.post("/orgs/invitations", json={"email": "dup@t.io", "role": "member"})
    assert resp2.status_code == 409, resp2.text


# ---------------------------------------------------------------------------
# 8. Invite existing org member → 409
# ---------------------------------------------------------------------------

def test_invite_existing_member_rejected(raw_client, org_setup):
    _set_cookie(raw_client, org_setup["admin_cookie"])
    resp = raw_client.post("/orgs/invitations", json={"email": "member@t.io", "role": "member"})
    assert resp.status_code == 409, resp.text


# ---------------------------------------------------------------------------
# 9. GET /orgs/invitations + DELETE (revoke)
# ---------------------------------------------------------------------------

def test_list_and_revoke_invitation(raw_client, org_setup, db_engine):
    _set_cookie(raw_client, org_setup["admin_cookie"])
    inv_resp = raw_client.post("/orgs/invitations", json={"email": "c@t.io", "role": "member"})
    inv_id = inv_resp.json()["id"]

    list_resp = raw_client.get("/orgs/invitations")
    assert list_resp.status_code == 200
    ids = [i["id"] for i in list_resp.json()]
    assert inv_id in ids
    # token_hash must not be exposed
    for inv in list_resp.json():
        assert "token_hash" not in inv

    del_resp = raw_client.delete(f"/orgs/invitations/{inv_id}")
    assert del_resp.status_code == 200

    # After revoke, invitation status = revoked
    S = sessionmaker(bind=db_engine)
    with S() as s:
        inv = s.get(Invitation, inv_id)
        assert inv.status == "revoked"


# ---------------------------------------------------------------------------
# 10. accept-invite with invalid/expired token → 400
# ---------------------------------------------------------------------------

def test_accept_invite_invalid_token(raw_client):
    resp = raw_client.post(
        "/auth/accept-invite",
        json={"token": "totallyinvalid", "name": "X", "password": "pw"},
    )
    assert resp.status_code == 400, resp.text


# ---------------------------------------------------------------------------
# 11. accept-invite: already-used token → 400
# ---------------------------------------------------------------------------

def test_accept_invite_already_used(raw_client, org_setup, db_engine):
    _set_cookie(raw_client, org_setup["admin_cookie"])
    invite_resp = raw_client.post(
        "/orgs/invitations", json={"email": "once@t.io", "role": "member"}
    )
    dev_link = invite_resp.json()["dev_link"]
    token = dev_link.split("token=", 1)[1]
    _clear_cookie(raw_client)

    # First accept → 200
    r1 = raw_client.post(
        "/auth/accept-invite",
        json={"token": token, "name": "Once", "password": "pw"},
    )
    assert r1.status_code == 200

    # Second accept → 400 (already accepted)
    r2 = raw_client.post(
        "/auth/accept-invite",
        json={"token": token, "name": "Once", "password": "pw"},
    )
    assert r2.status_code == 400, r2.text


# ---------------------------------------------------------------------------
# 12. Owner invites too (owner ⊃ admin)
# ---------------------------------------------------------------------------

def test_owner_can_invite(raw_client, org_setup):
    _set_cookie(raw_client, org_setup["owner_cookie"])
    resp = raw_client.post("/orgs/invitations", json={"email": "byowner@t.io", "role": "admin"})
    assert resp.status_code == 200, resp.text


# ---------------------------------------------------------------------------
# 13. Member cannot GET members? (no — GET /orgs/members is any authed)
# ---------------------------------------------------------------------------

def test_member_can_list_members(raw_client, org_setup):
    _set_cookie(raw_client, org_setup["member_cookie"])
    resp = raw_client.get("/orgs/members")
    assert resp.status_code == 200, resp.text


# ---------------------------------------------------------------------------
# 14. 404 cross-org: can't delete another org's invitation
# ---------------------------------------------------------------------------

def test_cross_org_invitation_delete(raw_client, org_setup, db_engine):
    """admin of org A cannot revoke an invitation from org B."""
    org_b_id = _make_org(db_engine, name="OrgBInv")
    owner_b_id, owner_b_cookie = _make_user_session(
        db_engine, org_id=org_b_id, email="ownerb2@t.io", role="owner"
    )
    # org B owner creates an invitation
    _set_cookie(raw_client, owner_b_cookie)
    inv_resp = raw_client.post("/orgs/invitations", json={"email": "target@t.io", "role": "member"})
    assert inv_resp.status_code == 200
    inv_id = inv_resp.json()["id"]

    # org A admin tries to delete that invitation → 404
    _set_cookie(raw_client, org_setup["admin_cookie"])
    del_resp = raw_client.delete(f"/orgs/invitations/{inv_id}")
    assert del_resp.status_code == 404, del_resp.text


# ---------------------------------------------------------------------------
# 15. Role validation: invite with an invalid role → 422 (Literal guard)
# ---------------------------------------------------------------------------

def test_invite_invalid_role_rejected(raw_client, org_setup):
    """An admin must not be able to invite an owner / arbitrary role → 422."""
    _set_cookie(raw_client, org_setup["admin_cookie"])
    resp = raw_client.post(
        "/orgs/invitations", json={"email": "esc@t.io", "role": "superadmin"}
    )
    assert resp.status_code == 422, resp.text
    # owner is also rejected (admins cannot mint owners)
    resp2 = raw_client.post(
        "/orgs/invitations", json={"email": "esc2@t.io", "role": "owner"}
    )
    assert resp2.status_code == 422, resp2.text


# ---------------------------------------------------------------------------
# 16. accept-invite: expired (but pending) invitation → 400
# ---------------------------------------------------------------------------

def test_accept_invite_expired(raw_client, org_setup, db_engine):
    """A pending invitation past its expiry must be rejected with 400."""
    plain, token_hash = new_token()
    S = sessionmaker(bind=db_engine)
    with S() as s:
        s.add(Invitation(
            org_id=org_setup["org_id"],
            email="expired@t.io",
            role="member",
            token_hash=token_hash,
            status="pending",
            expires_at=datetime.now(timezone.utc) - timedelta(days=1),
        ))
        s.commit()

    resp = raw_client.post(
        "/auth/accept-invite",
        json={"token": plain, "name": "Exp", "password": "pw"},
    )
    assert resp.status_code == 400, resp.text


# ---------------------------------------------------------------------------
# 17. accept-invite: email already a global User → 409
# ---------------------------------------------------------------------------

def test_accept_invite_email_already_exists(raw_client, org_setup, db_engine):
    """If a User with the invited email already exists globally → 409."""
    # An existing user (in any org) with the email x@t.io
    other_org = _make_org(db_engine, name="OrgOther")
    _make_user_session(db_engine, org_id=other_org, email="x@t.io", role="member")

    # A pending invitation for x@t.io in org A
    plain, token_hash = new_token()
    S = sessionmaker(bind=db_engine)
    with S() as s:
        s.add(Invitation(
            org_id=org_setup["org_id"],
            email="x@t.io",
            role="member",
            token_hash=token_hash,
            status="pending",
            expires_at=datetime.now(timezone.utc) + timedelta(days=7),
        ))
        s.commit()

    resp = raw_client.post(
        "/auth/accept-invite",
        json={"token": plain, "name": "Dup", "password": "pw"},
    )
    assert resp.status_code == 409, resp.text
