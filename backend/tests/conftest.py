import pytest
from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db
from app.main import app
from app import models  # noqa: F401  (registers all models on Base.metadata)
from app.ingest.ai.mapping_suggest import FakeMappingSuggester
from app.api.ingest import get_mapping_suggester
from app.ai.insight import FakeInsightGenerator
from app.api.output import get_insight_generator
from app.ai.themes import FakeThemeGenerator
from app.api.themes import get_theme_generator
from app.ai.ask import FakeAskGenerator
from app.api.ask import get_ask_generator
from app.api.deps import get_current_user, AuthCtx


@pytest.fixture
def db_engine():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    yield engine
    Base.metadata.drop_all(engine)


@pytest.fixture
def db_org_id(db_engine):
    """Creates a default organization and returns its ID for use in direct DB tests."""
    from app.models import Organization
    S = sessionmaker(bind=db_engine)
    with S() as s:
        org = Organization(name="TestOrg")
        s.add(org)
        s.commit()
        return org.id


@pytest.fixture
def client(db_engine, db_org_id):
    TestingSessionLocal = sessionmaker(bind=db_engine, autoflush=False, autocommit=False)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    # Fake AuthCtx so all endpoints work without real session cookie
    from app.models import User
    fake_user = User(id=1, org_id=db_org_id, email="test@test.io",
                     password_hash="x", name="Tester", role="owner", email_verified=True)
    fake_ctx = AuthCtx(user=fake_user, org_id=db_org_id, role="owner")

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = lambda: fake_ctx
    app.dependency_overrides[get_mapping_suggester] = lambda: FakeMappingSuggester({})
    app.dependency_overrides[get_insight_generator] = lambda: FakeInsightGenerator(
        {"summary": "fake", "themes": [], "anomalies": [], "recommendations": [], "caveats": []}
    )
    app.dependency_overrides[get_theme_generator] = lambda: FakeThemeGenerator([
        {"id": "consegne", "name": "Consegne", "description": "", "keywords": ["consegna", "spedizione", "ritardo"]},
        {"id": "prezzi", "name": "Prezzi", "description": "", "keywords": ["prezzo", "costo", "caro"]},
    ])
    app.dependency_overrides[get_ask_generator] = lambda: FakeAskGenerator()
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def raw_client(db_engine):
    """Client without get_current_user override — for testing the auth flow itself."""
    TestingSessionLocal = sessionmaker(bind=db_engine, autoflush=False, autocommit=False)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_mapping_suggester] = lambda: FakeMappingSuggester({})
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def auth_org(db_engine):
    from app.models import Organization, User, Session as DbSession
    from app.security.passwords import hash_password
    from app.security.tokens import new_token
    S = sessionmaker(bind=db_engine)
    with S() as s:
        org = Organization(name="T"); s.add(org); s.flush()
        u = User(org_id=org.id, email="owner@t.io", password_hash=hash_password("x"),
                 name="O", role="owner", email_verified=True); s.add(u); s.flush()
        plain, h = new_token()
        s.add(DbSession(user_id=u.id, token_hash=h, expires_at=datetime.now(timezone.utc)+timedelta(days=7)))
        s.commit()
        return {"org_id": org.id, "user_id": u.id, "cookie": plain}


@pytest.fixture
def auth_client(client, auth_org):
    """Client with real session cookie (get_current_user override is already in place)."""
    client.cookies.set("ri_session", auth_org["cookie"])
    return client
