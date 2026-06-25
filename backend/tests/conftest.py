import pytest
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
def client(db_engine):
    TestingSessionLocal = sessionmaker(bind=db_engine, autoflush=False, autocommit=False)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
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
