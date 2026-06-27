from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import sessionmaker

from app.models import Organization, User, Session as DbSession, AuthToken, Invitation, Project, ProviderKey


def test_org_user_session_roundtrip(db_engine):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        org = Organization(name="Acme"); s.add(org); s.flush()
        u = User(org_id=org.id, email="a@acme.io", password_hash="x", name="A", role="owner", email_verified=True)
        s.add(u); s.flush()
        s.add(DbSession(user_id=u.id, token_hash="h", expires_at=datetime.now(timezone.utc) + timedelta(days=7)))
        s.add(AuthToken(user_id=u.id, type="verify", token_hash="t", expires_at=datetime.now(timezone.utc) + timedelta(hours=1)))
        s.add(Invitation(org_id=org.id, email="b@acme.io", role="member", token_hash="i",
                         status="pending", expires_at=datetime.now(timezone.utc) + timedelta(days=3)))
        s.commit()
        assert s.get(User, u.id).role == "owner"


def test_project_and_key_have_org(db_engine):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        org = Organization(name="Acme"); s.add(org); s.flush()
        p = Project(name="P", org_id=org.id); s.add(p)
        s.add(ProviderKey(org_id=org.id, provider="openrouter", encrypted_key="enc"))
        s.commit()
        assert s.get(Project, p.id).org_id == org.id
