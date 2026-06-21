# Research.Insight — M1: Foundation / Walking Skeleton — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build an end-to-end walking skeleton where a user can create a project, upload one well-formed CSV with an explicit column mapping, have it normalized into a canonical `mentions` table, and view the resulting mentions in a minimal React UI.

**Architecture:** FastAPI backend with SQLAlchemy 2.0 models over PostgreSQL; a pure, TDD-friendly normalization core built on Polars that maps arbitrary source columns to the canonical mention schema; a minimal Vite + React + TypeScript + Tailwind frontend with three screens (projects, upload, mentions). Everything runs via docker-compose.

**Tech Stack:** Python 3.11+, FastAPI, SQLAlchemy 2.0, Alembic, PostgreSQL 16, Polars, Pydantic v2; React 18 + TypeScript + Vite + Tailwind; pytest (backend), Vitest (frontend).

## Global Constraints

- **Python:** 3.11 or newer.
- **Node:** 20 or newer.
- **PostgreSQL:** 16 (app runtime). Backend tests run against in-memory SQLite for speed (portable schema only — no Postgres-specific column types in M1).
- **Backend dependency floors:** `fastapi>=0.115`, `uvicorn[standard]>=0.30`, `sqlalchemy>=2.0`, `alembic>=1.13`, `psycopg2-binary>=2.9`, `pydantic>=2.7`, `pydantic-settings>=2.3`, `polars>=1.0`, `python-dateutil>=2.9`, `python-multipart>=0.0.9`, `pytest>=8.0`, `httpx>=0.27`.
- **Canonical mention fields (M1 scope):** `text, url, channel, source_tool, external_id, author_handle, author_name, author_followers, published_at, language, media_type, likes, comments, shares, views, reach, engagement, sentiment, country`. Array/JSON analysis fields (`topics, keywords, tags, emotions`) are deferred to M3.
- **Sentiment is stored as a float in `[-1.0, +1.0]`.** Label inputs map: positive/pos/positivo → `1.0`, neutral/neu/neutro → `0.0`, negative/neg/negativo → `-1.0` (case-insensitive).
- **No secrets in code.** All config via env / `.env` (gitignored); `.env.example` is committed.
- **Commit message style:** Conventional Commits (`feat:`, `test:`, `chore:`, `docs:`).

---

## File Structure

```
Research.Insight/
├── .gitignore
├── .env.example
├── docker-compose.yml
├── README.md
├── CLAUDE.md
├── backend/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── pytest.ini
│   ├── alembic.ini
│   ├── alembic/
│   │   ├── env.py
│   │   └── versions/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py              # FastAPI app, CORS, router include, /health
│   │   ├── config.py            # Pydantic settings
│   │   ├── db.py                # engine, SessionLocal, Base, get_db
│   │   ├── models/
│   │   │   ├── __init__.py      # imports all models for metadata
│   │   │   ├── project.py
│   │   │   ├── dataset.py
│   │   │   └── mention.py
│   │   ├── schemas/
│   │   │   ├── __init__.py
│   │   │   ├── project.py
│   │   │   ├── dataset.py
│   │   │   └── mention.py
│   │   ├── ingest/
│   │   │   ├── __init__.py
│   │   │   └── normalize.py     # pure: normalize_dataframe(df, mapping) -> list[dict]
│   │   └── api/
│   │       ├── __init__.py
│   │       ├── projects.py
│   │       ├── ingest.py
│   │       └── mentions.py
│   └── tests/
│       ├── __init__.py
│       ├── conftest.py
│       ├── test_health.py
│       ├── test_models.py
│       ├── test_normalize.py
│       ├── test_projects_api.py
│       ├── test_ingest_api.py
│       └── test_mentions_api.py
└── frontend/
    ├── Dockerfile.dev
    ├── package.json
    ├── tsconfig.json
    ├── vite.config.ts
    ├── tailwind.config.js
    ├── postcss.config.js
    ├── index.html
    └── src/
        ├── main.tsx
        ├── index.css
        ├── api.ts
        ├── api.test.ts
        ├── App.tsx
        └── components/
            ├── ProjectsPanel.tsx
            ├── UploadPanel.tsx
            └── MentionsTable.tsx
```

---

## Task 1: Backend skeleton + health endpoint

**Files:**
- Create: `.gitignore`, `.env.example`, `backend/requirements.txt`, `backend/pytest.ini`, `backend/Dockerfile`
- Create: `backend/app/__init__.py`, `backend/app/config.py`, `backend/app/db.py`, `backend/app/main.py`
- Create: `backend/tests/__init__.py`, `backend/tests/conftest.py`, `backend/tests/test_health.py`

**Interfaces:**
- Produces: `app.main:app` (FastAPI instance); `app.db:Base`, `app.db:get_db`, `app.db:SessionLocal`, `app.db:engine`; `app.config:settings`.
- Consumes: nothing (first task).

- [ ] **Step 1: Create `.gitignore`**

```gitignore
# Python
__pycache__/
*.py[cod]
.venv/
venv/
*.egg-info/
.pytest_cache/

# Env / secrets
.env

# Node
node_modules/
dist/

# OS
.DS_Store
```

- [ ] **Step 2: Create `.env.example`**

```bash
DATABASE_URL=postgresql+psycopg2://postgres:postgres@db:5432/research_insight
CORS_ORIGINS=http://localhost:5173
```

- [ ] **Step 3: Create `backend/requirements.txt`**

```text
fastapi>=0.115
uvicorn[standard]>=0.30
sqlalchemy>=2.0
alembic>=1.13
psycopg2-binary>=2.9
pydantic>=2.7
pydantic-settings>=2.3
polars>=1.0
python-dateutil>=2.9
python-multipart>=0.0.9
pytest>=8.0
httpx>=0.27
```

- [ ] **Step 4: Create `backend/pytest.ini`**

```ini
[pytest]
testpaths = tests
python_files = test_*.py
addopts = -q
```

- [ ] **Step 5: Create `backend/app/__init__.py` (empty) and `backend/tests/__init__.py` (empty)**

Both files are empty.

- [ ] **Step 6: Create `backend/app/config.py`**

```python
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg2://postgres:postgres@localhost:5432/research_insight"
    cors_origins: str = "http://localhost:5173"

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
```

- [ ] **Step 7: Create `backend/app/db.py`**

```python
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings


class Base(DeclarativeBase):
    pass


engine = create_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
```

- [ ] **Step 8: Create `backend/app/main.py`**

```python
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings

app = FastAPI(title="Research.Insight API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
```

- [ ] **Step 9: Create `backend/tests/conftest.py`**

```python
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db
from app.main import app
from app import models  # noqa: F401  (registers all models on Base.metadata)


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
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
```

> Note: `from app import models` is resolved in Task 2 when `app/models/__init__.py` is created. This task's only test (`test_health`) does not use the `client`/`db_engine` fixtures, so it passes before Task 2. To keep `conftest.py` importable now, also create the placeholder in the next step.

- [ ] **Step 10: Create placeholder `backend/app/models/__init__.py`**

```python
# Models are registered here so SQLAlchemy metadata is fully populated
# whenever `app.models` is imported. Concrete models are added in Task 2.
```

- [ ] **Step 11: Write the failing test — `backend/tests/test_health.py`**

```python
from fastapi.testclient import TestClient

from app.main import app


def test_health_returns_ok():
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
```

- [ ] **Step 12: Create venv + install deps, run the test to verify it passes**

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pytest tests/test_health.py -v
```
Expected: `test_health_returns_ok PASSED`.

- [ ] **Step 13: Create `backend/Dockerfile`**

```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

- [ ] **Step 14: Commit**

```bash
cd ..
git add .gitignore .env.example backend/
git commit -m "feat: backend skeleton with health endpoint and test harness"
```

---

## Task 2: Database models (Project, Dataset, Mention)

**Files:**
- Create: `backend/app/models/project.py`, `backend/app/models/dataset.py`, `backend/app/models/mention.py`
- Modify: `backend/app/models/__init__.py`
- Test: `backend/tests/test_models.py`

**Interfaces:**
- Consumes: `app.db:Base`.
- Produces:
  - `Project(id:int, name:str, description:str|None, created_at:datetime)`
  - `Dataset(id:int, project_id:int, filename:str, source_tool:str|None, rows_total:int, rows_ok:int, rows_skipped:int, status:str, created_at:datetime)`
  - `Mention(id:int, project_id:int, dataset_id:int|None, source_tool, channel, external_id, url, text, language, published_at, media_type, author_handle, author_name, author_followers, likes, comments, shares, views, reach, engagement, sentiment, country, raw:dict|None)`

- [ ] **Step 1: Write the failing test — `backend/tests/test_models.py`**

```python
from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.models import Project, Dataset, Mention


def test_can_persist_project_dataset_and_mention(db_engine):
    Session = sessionmaker(bind=db_engine)
    with Session() as session:
        project = Project(name="Brand X Q2")
        session.add(project)
        session.flush()

        dataset = Dataset(project_id=project.id, filename="export.csv", rows_total=1, rows_ok=1)
        session.add(dataset)
        session.flush()

        mention = Mention(
            project_id=project.id,
            dataset_id=dataset.id,
            channel="instagram",
            text="great product",
            sentiment=1.0,
            likes=10,
            published_at=datetime(2026, 5, 1, tzinfo=timezone.utc),
            raw={"Author": "@joe"},
        )
        session.add(mention)
        session.commit()

        loaded = session.query(Mention).one()
        assert loaded.project_id == project.id
        assert loaded.channel == "instagram"
        assert loaded.sentiment == 1.0
        assert loaded.raw == {"Author": "@joe"}
        assert dataset.status == "done"
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `cd backend && pytest tests/test_models.py -v`
Expected: FAIL with `ImportError: cannot import name 'Project' from 'app.models'`.

- [ ] **Step 3: Create `backend/app/models/project.py`**

```python
from datetime import datetime

from sqlalchemy import DateTime, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text, default=None)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
```

- [ ] **Step 4: Create `backend/app/models/dataset.py`**

```python
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Dataset(Base):
    __tablename__ = "datasets"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    filename: Mapped[str] = mapped_column(String(512))
    source_tool: Mapped[str | None] = mapped_column(String(128), default=None)
    rows_total: Mapped[int] = mapped_column(Integer, default=0)
    rows_ok: Mapped[int] = mapped_column(Integer, default=0)
    rows_skipped: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(32), default="done")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
```

- [ ] **Step 5: Create `backend/app/models/mention.py`**

```python
from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

from app.db import Base


class Mention(Base):
    __tablename__ = "mentions"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    dataset_id: Mapped[int | None] = mapped_column(ForeignKey("datasets.id"), default=None)

    source_tool: Mapped[str | None] = mapped_column(String(128), default=None)
    channel: Mapped[str | None] = mapped_column(String(64), default=None, index=True)
    external_id: Mapped[str | None] = mapped_column(String(256), default=None)
    url: Mapped[str | None] = mapped_column(Text, default=None)

    text: Mapped[str | None] = mapped_column(Text, default=None)
    language: Mapped[str | None] = mapped_column(String(16), default=None)
    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None, index=True
    )
    media_type: Mapped[str | None] = mapped_column(String(32), default=None)

    author_handle: Mapped[str | None] = mapped_column(String(256), default=None)
    author_name: Mapped[str | None] = mapped_column(String(256), default=None)
    author_followers: Mapped[int | None] = mapped_column(Integer, default=None)

    likes: Mapped[int | None] = mapped_column(Integer, default=None)
    comments: Mapped[int | None] = mapped_column(Integer, default=None)
    shares: Mapped[int | None] = mapped_column(Integer, default=None)
    views: Mapped[int | None] = mapped_column(Integer, default=None)
    reach: Mapped[int | None] = mapped_column(Integer, default=None)
    engagement: Mapped[float | None] = mapped_column(Float, default=None)
    sentiment: Mapped[float | None] = mapped_column(Float, default=None)

    country: Mapped[str | None] = mapped_column(String(64), default=None)
    raw: Mapped[dict | None] = mapped_column(JSON, default=None)
```

- [ ] **Step 6: Replace `backend/app/models/__init__.py`**

```python
from app.models.project import Project
from app.models.dataset import Dataset
from app.models.mention import Mention

__all__ = ["Project", "Dataset", "Mention"]
```

- [ ] **Step 7: Run the test to verify it passes**

Run: `cd backend && pytest tests/test_models.py -v`
Expected: `test_can_persist_project_dataset_and_mention PASSED`.

- [ ] **Step 8: Commit**

```bash
git add backend/app/models/
git commit -m "feat: add Project, Dataset, and Mention models"
```

---

## Task 3: Normalization core (pure, Polars)

**Files:**
- Create: `backend/app/ingest/__init__.py` (empty), `backend/app/ingest/normalize.py`
- Test: `backend/tests/test_normalize.py`

**Interfaces:**
- Consumes: nothing app-specific (pure module; takes a `polars.DataFrame`).
- Produces:
  - `FIELD_TYPES: dict[str, str]` — canonical field → type tag (`"str"|"int"|"float"|"datetime"|"sentiment"`).
  - `coerce_value(field: str, value) -> object | None`
  - `normalize_dataframe(df: polars.DataFrame, mapping: dict[str, str]) -> list[dict]` where `mapping` is `{source_column: canonical_field}`. Each output dict contains the mapped canonical fields plus `"raw"` (the original row as a dict). Unknown canonical targets are ignored; missing/blank values become `None`.

- [ ] **Step 1: Write the failing test — `backend/tests/test_normalize.py`**

```python
from datetime import datetime

import polars as pl

from app.ingest.normalize import coerce_value, normalize_dataframe


def test_coerce_sentiment_labels():
    assert coerce_value("sentiment", "Positive") == 1.0
    assert coerce_value("sentiment", "neg") == -1.0
    assert coerce_value("sentiment", "neutro") == 0.0
    assert coerce_value("sentiment", 0.4) == 0.4
    assert coerce_value("sentiment", "") is None


def test_coerce_int_and_float():
    assert coerce_value("likes", "10") == 10
    assert coerce_value("likes", None) is None
    assert coerce_value("engagement", "3.5") == 3.5


def test_coerce_datetime_parses_iso_and_common():
    assert coerce_value("published_at", "2026-05-01") == datetime(2026, 5, 1)
    assert coerce_value("published_at", "01/05/2026 14:30") == datetime(2026, 5, 1, 14, 30)
    assert coerce_value("published_at", "not a date") is None


def test_normalize_maps_columns_and_preserves_raw():
    df = pl.DataFrame(
        {
            "Author": ["@joe", "@ann"],
            "Message": ["love it", "hate it"],
            "Sentiment": ["positive", "negative"],
            "Likes": ["5", "0"],
            "Ignore me": ["x", "y"],
        }
    )
    mapping = {
        "Author": "author_handle",
        "Message": "text",
        "Sentiment": "sentiment",
        "Likes": "likes",
    }
    rows = normalize_dataframe(df, mapping)

    assert len(rows) == 2
    assert rows[0]["author_handle"] == "@joe"
    assert rows[0]["text"] == "love it"
    assert rows[0]["sentiment"] == 1.0
    assert rows[0]["likes"] == 5
    assert rows[1]["sentiment"] == -1.0
    # Unmapped source column is not promoted to a canonical field but is kept in raw.
    assert "Ignore me" not in rows[0]
    assert rows[0]["raw"]["Ignore me"] == "x"
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `cd backend && pytest tests/test_normalize.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.ingest.normalize'`.

- [ ] **Step 3: Create `backend/app/ingest/__init__.py` (empty)**

Empty file.

- [ ] **Step 4: Create `backend/app/ingest/normalize.py`**

```python
from __future__ import annotations

from datetime import datetime

import polars as pl
from dateutil import parser as dateparser

# Canonical field -> coercion type tag.
FIELD_TYPES: dict[str, str] = {
    "text": "str",
    "url": "str",
    "channel": "str",
    "source_tool": "str",
    "external_id": "str",
    "author_handle": "str",
    "author_name": "str",
    "language": "str",
    "media_type": "str",
    "country": "str",
    "author_followers": "int",
    "likes": "int",
    "comments": "int",
    "shares": "int",
    "views": "int",
    "reach": "int",
    "engagement": "float",
    "sentiment": "sentiment",
    "published_at": "datetime",
}

_SENTIMENT_LABELS: dict[str, float] = {
    "positive": 1.0, "pos": 1.0, "positivo": 1.0,
    "neutral": 0.0, "neu": 0.0, "neutro": 0.0,
    "negative": -1.0, "neg": -1.0, "negativo": -1.0,
}


def _is_blank(value: object) -> bool:
    return value is None or (isinstance(value, str) and value.strip() == "")


def _coerce_str(value: object) -> str | None:
    if _is_blank(value):
        return None
    return str(value).strip()


def _coerce_int(value: object) -> int | None:
    if _is_blank(value):
        return None
    try:
        return int(float(str(value).replace(",", "").strip()))
    except (ValueError, TypeError):
        return None


def _coerce_float(value: object) -> float | None:
    if _is_blank(value):
        return None
    try:
        return float(str(value).replace(",", "").strip())
    except (ValueError, TypeError):
        return None


def _coerce_datetime(value: object) -> datetime | None:
    if _is_blank(value):
        return None
    if isinstance(value, datetime):
        return value
    try:
        return dateparser.parse(str(value), dayfirst=True)
    except (ValueError, OverflowError, TypeError):
        return None


def _coerce_sentiment(value: object) -> float | None:
    if _is_blank(value):
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    label = str(value).strip().lower()
    if label in _SENTIMENT_LABELS:
        return _SENTIMENT_LABELS[label]
    return _coerce_float(value)


def coerce_value(field: str, value: object) -> object | None:
    tag = FIELD_TYPES.get(field, "str")
    if tag == "int":
        return _coerce_int(value)
    if tag == "float":
        return _coerce_float(value)
    if tag == "datetime":
        return _coerce_datetime(value)
    if tag == "sentiment":
        return _coerce_sentiment(value)
    return _coerce_str(value)


def normalize_dataframe(df: pl.DataFrame, mapping: dict[str, str]) -> list[dict]:
    """Map source columns to canonical mention fields, preserving the raw row.

    `mapping` is {source_column: canonical_field}. Output is one dict per row
    with mapped canonical fields plus a `raw` key holding the original row.
    """
    rows = df.to_dicts()
    result: list[dict] = []
    for row in rows:
        record: dict = {"raw": row}
        for source_col, canonical_field in mapping.items():
            if canonical_field not in FIELD_TYPES:
                continue
            record[canonical_field] = coerce_value(canonical_field, row.get(source_col))
        result.append(record)
    return result
```

- [ ] **Step 5: Run the test to verify it passes**

Run: `cd backend && pytest tests/test_normalize.py -v`
Expected: all four tests PASS.

- [ ] **Step 6: Commit**

```bash
git add backend/app/ingest/ backend/tests/test_normalize.py
git commit -m "feat: add pure Polars normalization core with type coercion"
```

---

## Task 4: Projects API

**Files:**
- Create: `backend/app/schemas/__init__.py` (empty), `backend/app/schemas/project.py`, `backend/app/api/__init__.py` (empty), `backend/app/api/projects.py`
- Modify: `backend/app/main.py` (include router)
- Test: `backend/tests/test_projects_api.py`

**Interfaces:**
- Consumes: `app.models:Project`, `app.db:get_db`.
- Produces:
  - Pydantic `ProjectCreate(name:str, description:str|None=None)`, `ProjectOut(id:int, name:str, description:str|None, created_at:datetime)`.
  - Router `app.api.projects:router` mounted at prefix `/projects`: `POST /projects` → `ProjectOut`; `GET /projects` → `list[ProjectOut]`.

- [ ] **Step 1: Write the failing test — `backend/tests/test_projects_api.py`**

```python
def test_create_and_list_projects(client):
    resp = client.post("/projects", json={"name": "Brand X", "description": "Q2 launch"})
    assert resp.status_code == 201
    body = resp.json()
    assert body["id"] > 0
    assert body["name"] == "Brand X"
    assert body["description"] == "Q2 launch"

    listing = client.get("/projects")
    assert listing.status_code == 200
    names = [p["name"] for p in listing.json()]
    assert "Brand X" in names
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `cd backend && pytest tests/test_projects_api.py -v`
Expected: FAIL with 404 (route not found).

- [ ] **Step 3: Create `backend/app/schemas/__init__.py` (empty) and `backend/app/api/__init__.py` (empty)**

Both empty.

- [ ] **Step 4: Create `backend/app/schemas/project.py`**

```python
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ProjectCreate(BaseModel):
    name: str
    description: str | None = None


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None
    created_at: datetime
```

- [ ] **Step 5: Create `backend/app/api/projects.py`**

```python
from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Project
from app.schemas.project import ProjectCreate, ProjectOut

router = APIRouter(prefix="/projects", tags=["projects"])


@router.post("", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
def create_project(payload: ProjectCreate, db: Session = Depends(get_db)) -> Project:
    project = Project(name=payload.name, description=payload.description)
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


@router.get("", response_model=list[ProjectOut])
def list_projects(db: Session = Depends(get_db)) -> list[Project]:
    return list(db.scalars(select(Project).order_by(Project.id.desc())))
```

- [ ] **Step 6: Modify `backend/app/main.py` to include the router**

Add the import and `include_router` call:

```python
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.api import projects

app = FastAPI(title="Research.Insight API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(projects.router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
```

- [ ] **Step 7: Run the test to verify it passes**

Run: `cd backend && pytest tests/test_projects_api.py -v`
Expected: `test_create_and_list_projects PASSED`.

- [ ] **Step 8: Commit**

```bash
git add backend/app/schemas/ backend/app/api/ backend/app/main.py backend/tests/test_projects_api.py
git commit -m "feat: add projects create/list API"
```

---

## Task 5: CSV ingest API

**Files:**
- Create: `backend/app/schemas/dataset.py`, `backend/app/api/ingest.py`
- Modify: `backend/app/main.py` (include router)
- Test: `backend/tests/test_ingest_api.py`

**Interfaces:**
- Consumes: `app.ingest.normalize:normalize_dataframe`, `app.models:Dataset`, `app.models:Mention`, `app.db:get_db`, `polars`.
- Produces:
  - Pydantic `IngestResult(dataset_id:int, rows_total:int, rows_ok:int, rows_skipped:int)`.
  - Router `app.api.ingest:router`: `POST /projects/{project_id}/ingest/csv` accepting multipart form fields `file` (UploadFile) and `mapping` (JSON string of `{source_column: canonical_field}`). Reads CSV via `polars.read_csv`, normalizes, inserts mentions (rows with all-`None` canonical fields are counted as skipped), records a `Dataset`, returns `IngestResult`.

- [ ] **Step 1: Write the failing test — `backend/tests/test_ingest_api.py`**

```python
import io
import json


def test_ingest_csv_creates_mentions(client):
    project = client.post("/projects", json={"name": "Brand X"}).json()

    csv_bytes = (
        "Author,Message,Sentiment,Likes,Date\n"
        "@joe,love it,positive,5,2026-05-01\n"
        "@ann,hate it,negative,0,2026-05-02\n"
    ).encode("utf-8")

    mapping = {
        "Author": "author_handle",
        "Message": "text",
        "Sentiment": "sentiment",
        "Likes": "likes",
        "Date": "published_at",
    }

    resp = client.post(
        f"/projects/{project['id']}/ingest/csv",
        files={"file": ("export.csv", io.BytesIO(csv_bytes), "text/csv")},
        data={"mapping": json.dumps(mapping)},
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["rows_total"] == 2
    assert body["rows_ok"] == 2
    assert body["rows_skipped"] == 0
    assert body["dataset_id"] > 0

    mentions = client.get(f"/projects/{project['id']}/mentions").json()
    assert len(mentions) == 2
    assert {m["author_handle"] for m in mentions} == {"@joe", "@ann"}
```

> Note: the final assertion uses the mentions endpoint from Task 6. Run this test only after Task 6 if executing strictly in order, or split the last three lines into Task 6. The ingest assertions (status, counts) pass independently.

- [ ] **Step 2: Run the test to verify it fails**

Run: `cd backend && pytest tests/test_ingest_api.py -v`
Expected: FAIL with 404 (route not found).

- [ ] **Step 3: Create `backend/app/schemas/dataset.py`**

```python
from pydantic import BaseModel


class IngestResult(BaseModel):
    dataset_id: int
    rows_total: int
    rows_ok: int
    rows_skipped: int
```

- [ ] **Step 4: Create `backend/app/api/ingest.py`**

```python
import json

import polars as pl
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.ingest.normalize import FIELD_TYPES, normalize_dataframe
from app.models import Dataset, Mention, Project
from app.schemas.dataset import IngestResult

router = APIRouter(tags=["ingest"])


@router.post(
    "/projects/{project_id}/ingest/csv",
    response_model=IngestResult,
    status_code=status.HTTP_201_CREATED,
)
def ingest_csv(
    project_id: int,
    file: UploadFile = File(...),
    mapping: str = Form(...),
    db: Session = Depends(get_db),
) -> IngestResult:
    if db.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")

    try:
        mapping_dict: dict[str, str] = json.loads(mapping)
    except json.JSONDecodeError:
        raise HTTPException(status_code=422, detail="mapping must be valid JSON")

    raw_bytes = file.file.read()
    try:
        df = pl.read_csv(raw_bytes, infer_schema_length=0)  # read everything as str
    except Exception as exc:  # noqa: BLE001 - surface parse errors to the client
        raise HTTPException(status_code=422, detail=f"Could not parse CSV: {exc}")

    records = normalize_dataframe(df, mapping_dict)

    dataset = Dataset(project_id=project_id, filename=file.filename or "upload.csv")
    db.add(dataset)
    db.flush()

    canonical_keys = set(FIELD_TYPES.keys())
    rows_ok = 0
    rows_skipped = 0
    for record in records:
        has_value = any(record.get(k) is not None for k in canonical_keys)
        if not has_value:
            rows_skipped += 1
            continue
        fields = {k: v for k, v in record.items() if k in canonical_keys}
        db.add(Mention(project_id=project_id, dataset_id=dataset.id, raw=record["raw"], **fields))
        rows_ok += 1

    dataset.rows_total = len(records)
    dataset.rows_ok = rows_ok
    dataset.rows_skipped = rows_skipped
    db.commit()
    db.refresh(dataset)

    return IngestResult(
        dataset_id=dataset.id,
        rows_total=dataset.rows_total,
        rows_ok=dataset.rows_ok,
        rows_skipped=dataset.rows_skipped,
    )
```

- [ ] **Step 5: Modify `backend/app/main.py` to include the ingest router**

Add `from app.api import ingest` to the imports and `app.include_router(ingest.router)` after the projects include:

```python
from app.api import projects, ingest
...
app.include_router(projects.router)
app.include_router(ingest.router)
```

- [ ] **Step 6: Run the test (ingest portion) to verify counts pass**

Run: `cd backend && pytest tests/test_ingest_api.py -v`
Expected: PASS once Task 6 (mentions endpoint) is also implemented. If running before Task 6, temporarily comment the last three lines and expect the count assertions to PASS.

- [ ] **Step 7: Commit**

```bash
git add backend/app/schemas/dataset.py backend/app/api/ingest.py backend/app/main.py backend/tests/test_ingest_api.py
git commit -m "feat: add CSV ingest endpoint that normalizes into mentions"
```

---

## Task 6: Mentions API

**Files:**
- Create: `backend/app/schemas/mention.py`, `backend/app/api/mentions.py`
- Modify: `backend/app/main.py` (include router)
- Test: `backend/tests/test_mentions_api.py`

**Interfaces:**
- Consumes: `app.models:Mention`, `app.db:get_db`.
- Produces:
  - Pydantic `MentionOut` (id, project_id, channel, source_tool, author_handle, author_name, text, url, language, published_at, media_type, likes, comments, shares, views, reach, engagement, sentiment, country).
  - Router `app.api.mentions:router`: `GET /projects/{project_id}/mentions?limit=50&offset=0` → `list[MentionOut]`, ordered by `published_at DESC NULLS LAST` then `id DESC`.

- [ ] **Step 1: Write the failing test — `backend/tests/test_mentions_api.py`**

```python
import io
import json


def _ingest_two(client):
    project = client.post("/projects", json={"name": "Brand X"}).json()
    csv_bytes = (
        "Author,Message,Likes\n@joe,love it,5\n@ann,hate it,0\n"
    ).encode("utf-8")
    mapping = {"Author": "author_handle", "Message": "text", "Likes": "likes"}
    client.post(
        f"/projects/{project['id']}/ingest/csv",
        files={"file": ("e.csv", io.BytesIO(csv_bytes), "text/csv")},
        data={"mapping": json.dumps(mapping)},
    )
    return project["id"]


def test_list_mentions_with_pagination(client):
    project_id = _ingest_two(client)

    all_rows = client.get(f"/projects/{project_id}/mentions")
    assert all_rows.status_code == 200
    assert len(all_rows.json()) == 2

    first = client.get(f"/projects/{project_id}/mentions?limit=1&offset=0")
    second = client.get(f"/projects/{project_id}/mentions?limit=1&offset=1")
    assert len(first.json()) == 1
    assert len(second.json()) == 1
    assert first.json()[0]["id"] != second.json()[0]["id"]
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `cd backend && pytest tests/test_mentions_api.py -v`
Expected: FAIL with 404 (route not found).

- [ ] **Step 3: Create `backend/app/schemas/mention.py`**

```python
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class MentionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: int
    channel: str | None
    source_tool: str | None
    author_handle: str | None
    author_name: str | None
    text: str | None
    url: str | None
    language: str | None
    published_at: datetime | None
    media_type: str | None
    likes: int | None
    comments: int | None
    shares: int | None
    views: int | None
    reach: int | None
    engagement: float | None
    sentiment: float | None
    country: str | None
```

- [ ] **Step 4: Create `backend/app/api/mentions.py`**

```python
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Mention
from app.schemas.mention import MentionOut

router = APIRouter(tags=["mentions"])


@router.get("/projects/{project_id}/mentions", response_model=list[MentionOut])
def list_mentions(
    project_id: int,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
) -> list[Mention]:
    stmt = (
        select(Mention)
        .where(Mention.project_id == project_id)
        .order_by(Mention.published_at.desc().nullslast(), Mention.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(db.scalars(stmt))
```

- [ ] **Step 5: Modify `backend/app/main.py` to include the mentions router**

```python
from app.api import projects, ingest, mentions
...
app.include_router(projects.router)
app.include_router(ingest.router)
app.include_router(mentions.router)
```

- [ ] **Step 6: Run the full backend test suite to verify everything passes**

Run: `cd backend && pytest -v`
Expected: all tests PASS (`test_health`, `test_models`, `test_normalize`, `test_projects_api`, `test_ingest_api`, `test_mentions_api`).

- [ ] **Step 7: Commit**

```bash
git add backend/app/schemas/mention.py backend/app/api/mentions.py backend/app/main.py backend/tests/test_mentions_api.py
git commit -m "feat: add mentions list API with pagination"
```

---

## Task 7: Alembic migration for the initial schema

**Files:**
- Create: `backend/alembic.ini`, `backend/alembic/env.py`, `backend/alembic/versions/0001_initial.py`
- Test: `backend/tests/test_migration.py`

**Interfaces:**
- Consumes: `app.db:Base`, `app.config:settings`, all models.
- Produces: a runnable Alembic migration creating `projects`, `datasets`, `mentions`.

- [ ] **Step 1: Write the failing test — `backend/tests/test_migration.py`**

```python
from alembic.config import Config
from alembic.script import ScriptDirectory


def test_single_head_revision():
    cfg = Config("alembic.ini")
    script = ScriptDirectory.from_config(cfg)
    heads = script.get_heads()
    assert len(heads) == 1, f"Expected exactly one migration head, got {heads}"
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `cd backend && pytest tests/test_migration.py -v`
Expected: FAIL — `alembic.ini` / versions do not exist yet.

- [ ] **Step 3: Create `backend/alembic.ini`**

```ini
[alembic]
script_location = alembic
sqlalchemy.url =

[loggers]
keys = root,sqlalchemy,alembic

[handlers]
keys = console

[formatters]
keys = generic

[logger_root]
level = WARN
handlers = console
qualname =

[logger_sqlalchemy]
level = WARN
handlers =
qualname = sqlalchemy.engine

[logger_alembic]
level = INFO
handlers =
qualname = alembic

[handler_console]
class = StreamHandler
args = (sys.stderr,)
level = NOTSET
formatter = generic

[formatter_generic]
format = %(levelname)-5.5s [%(name)s] %(message)s
```

- [ ] **Step 4: Create `backend/alembic/env.py`**

```python
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.config import settings
from app.db import Base
from app import models  # noqa: F401  (register all tables)

config = context.config
config.set_main_option("sqlalchemy.url", settings.database_url)

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=settings.database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
```

- [ ] **Step 5: Generate the initial migration autogenerate (requires Postgres running)**

```bash
cd backend
# Ensure Postgres is up (see Task 9 docker-compose) and DATABASE_URL points to it.
alembic revision --autogenerate -m "initial schema"
```

If working without Postgres, hand-write `backend/alembic/versions/0001_initial.py` using `op.create_table` for `projects`, `datasets`, `mentions` mirroring the model columns in Task 2 (id PK; FKs project_id, dataset_id; the mention columns with the same names/types). Set `revision = "0001_initial"`, `down_revision = None`.

- [ ] **Step 6: Run the test to verify it passes**

Run: `cd backend && pytest tests/test_migration.py -v`
Expected: `test_single_head_revision PASSED`.

- [ ] **Step 7: Commit**

```bash
git add backend/alembic.ini backend/alembic/ backend/tests/test_migration.py
git commit -m "feat: add alembic initial migration for core schema"
```

---

## Task 8: Frontend (projects, upload, mentions)

**Files:**
- Create: `frontend/package.json`, `frontend/tsconfig.json`, `frontend/vite.config.ts`, `frontend/tailwind.config.js`, `frontend/postcss.config.js`, `frontend/index.html`
- Create: `frontend/src/main.tsx`, `frontend/src/index.css`, `frontend/src/api.ts`, `frontend/src/App.tsx`
- Create: `frontend/src/components/ProjectsPanel.tsx`, `frontend/src/components/UploadPanel.tsx`, `frontend/src/components/MentionsTable.tsx`
- Test: `frontend/src/api.test.ts`

**Interfaces:**
- Consumes: backend endpoints `/projects`, `/projects/{id}/ingest/csv`, `/projects/{id}/mentions`.
- Produces: `api.ts` exports `listProjects()`, `createProject(name, description?)`, `ingestCsv(projectId, file, mapping)`, `listMentions(projectId)`; types `Project`, `Mention`, `IngestResult`.

- [ ] **Step 1: Create `frontend/package.json`**

```json
{
  "name": "research-insight-frontend",
  "version": "0.1.0",
  "private": true,
  "type": "module",
  "scripts": {
    "dev": "vite --host 0.0.0.0",
    "build": "tsc -b && vite build",
    "preview": "vite preview --host 0.0.0.0",
    "test": "vitest run"
  },
  "dependencies": {
    "react": "^18.3.1",
    "react-dom": "^18.3.1"
  },
  "devDependencies": {
    "@types/react": "^18.3.3",
    "@types/react-dom": "^18.3.0",
    "@vitejs/plugin-react": "^4.3.1",
    "autoprefixer": "^10.4.19",
    "postcss": "^8.4.38",
    "tailwindcss": "^3.4.4",
    "typescript": "^5.5.4",
    "vite": "^5.3.0",
    "vitest": "^2.0.0"
  }
}
```

- [ ] **Step 2: Create `frontend/tsconfig.json`**

```json
{
  "compilerOptions": {
    "target": "ES2020",
    "useDefineForClassFields": true,
    "lib": ["ES2020", "DOM", "DOM.Iterable"],
    "module": "ESNext",
    "skipLibCheck": true,
    "moduleResolution": "bundler",
    "resolveJsonModule": true,
    "isolatedModules": true,
    "noEmit": true,
    "jsx": "react-jsx",
    "strict": true,
    "noUnusedLocals": true,
    "noUnusedParameters": true
  },
  "include": ["src"]
}
```

- [ ] **Step 3: Create `frontend/vite.config.ts`**

```typescript
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    host: "0.0.0.0",
    port: 5173,
    proxy: {
      "/api": { target: "http://localhost:8000", changeOrigin: true, rewrite: (p) => p.replace(/^\/api/, "") },
    },
  },
});
```

- [ ] **Step 4: Create `frontend/tailwind.config.js` and `frontend/postcss.config.js`**

`tailwind.config.js`:
```javascript
/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: { extend: {} },
  plugins: [],
};
```

`postcss.config.js`:
```javascript
export default { plugins: { tailwindcss: {}, autoprefixer: {} } };
```

- [ ] **Step 5: Create `frontend/index.html` and `frontend/src/index.css`**

`index.html`:
```html
<!doctype html>
<html lang="it">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>Research.Insight</title>
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/src/main.tsx"></script>
  </body>
</html>
```

`src/index.css`:
```css
@tailwind base;
@tailwind components;
@tailwind utilities;
```

- [ ] **Step 6: Create `frontend/src/api.ts`**

```typescript
const BASE = "/api";

export interface Project {
  id: number;
  name: string;
  description: string | null;
  created_at: string;
}

export interface Mention {
  id: number;
  project_id: number;
  channel: string | null;
  author_handle: string | null;
  text: string | null;
  sentiment: number | null;
  likes: number | null;
  published_at: string | null;
}

export interface IngestResult {
  dataset_id: number;
  rows_total: number;
  rows_ok: number;
  rows_skipped: number;
}

export async function listProjects(): Promise<Project[]> {
  const r = await fetch(`${BASE}/projects`);
  if (!r.ok) throw new Error(`listProjects failed: ${r.status}`);
  return r.json();
}

export async function createProject(name: string, description?: string): Promise<Project> {
  const r = await fetch(`${BASE}/projects`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name, description: description ?? null }),
  });
  if (!r.ok) throw new Error(`createProject failed: ${r.status}`);
  return r.json();
}

export async function ingestCsv(
  projectId: number,
  file: File,
  mapping: Record<string, string>,
): Promise<IngestResult> {
  const form = new FormData();
  form.append("file", file);
  form.append("mapping", JSON.stringify(mapping));
  const r = await fetch(`${BASE}/projects/${projectId}/ingest/csv`, { method: "POST", body: form });
  if (!r.ok) throw new Error(`ingestCsv failed: ${r.status}`);
  return r.json();
}

export async function listMentions(projectId: number): Promise<Mention[]> {
  const r = await fetch(`${BASE}/projects/${projectId}/mentions`);
  if (!r.ok) throw new Error(`listMentions failed: ${r.status}`);
  return r.json();
}
```

- [ ] **Step 7: Write the failing test — `frontend/src/api.test.ts`**

```typescript
import { afterEach, expect, test, vi } from "vitest";
import { createProject } from "./api";

afterEach(() => vi.restoreAllMocks());

test("createProject posts name and returns the project", async () => {
  const fake: Project = { id: 1, name: "Brand X", description: null, created_at: "2026-06-21T00:00:00Z" };
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(fake), { status: 201, headers: { "Content-Type": "application/json" } }),
  );
  const result = await createProject("Brand X");
  expect(result.name).toBe("Brand X");
  expect(spy).toHaveBeenCalledWith("/api/projects", expect.objectContaining({ method: "POST" }));
});

import type { Project } from "./api";
```

- [ ] **Step 8: Install deps and run the test to verify it passes**

```bash
cd frontend
npm install
npm run test
```
Expected: `api.test.ts` passes (1 test).

- [ ] **Step 9: Create `frontend/src/main.tsx`**

```typescript
import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import "./index.css";

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
```

- [ ] **Step 10: Create `frontend/src/components/ProjectsPanel.tsx`**

```typescript
import { useEffect, useState } from "react";
import { Project, createProject, listProjects } from "../api";

export function ProjectsPanel({
  selectedId,
  onSelect,
}: {
  selectedId: number | null;
  onSelect: (id: number) => void;
}) {
  const [projects, setProjects] = useState<Project[]>([]);
  const [name, setName] = useState("");

  async function refresh() {
    setProjects(await listProjects());
  }

  useEffect(() => {
    refresh();
  }, []);

  async function handleCreate() {
    if (!name.trim()) return;
    const p = await createProject(name.trim());
    setName("");
    await refresh();
    onSelect(p.id);
  }

  return (
    <div className="p-4 border rounded-lg">
      <h2 className="font-semibold mb-2">Progetti</h2>
      <div className="flex gap-2 mb-3">
        <input
          className="border px-2 py-1 rounded flex-1"
          placeholder="Nuovo progetto"
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <button className="bg-black text-white px-3 py-1 rounded" onClick={handleCreate}>
          Crea
        </button>
      </div>
      <ul className="space-y-1">
        {projects.map((p) => (
          <li key={p.id}>
            <button
              className={`w-full text-left px-2 py-1 rounded ${selectedId === p.id ? "bg-blue-100" : "hover:bg-gray-100"}`}
              onClick={() => onSelect(p.id)}
            >
              {p.name}
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
```

- [ ] **Step 11: Create `frontend/src/components/UploadPanel.tsx`**

```typescript
import { useState } from "react";
import { IngestResult, ingestCsv } from "../api";

export function UploadPanel({ projectId, onIngested }: { projectId: number; onIngested: () => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [mapping, setMapping] = useState(
    '{\n  "Author": "author_handle",\n  "Message": "text",\n  "Sentiment": "sentiment",\n  "Likes": "likes",\n  "Date": "published_at"\n}',
  );
  const [result, setResult] = useState<IngestResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function handleUpload() {
    setError(null);
    if (!file) {
      setError("Seleziona un file CSV");
      return;
    }
    let parsed: Record<string, string>;
    try {
      parsed = JSON.parse(mapping);
    } catch {
      setError("Il mapping non è JSON valido");
      return;
    }
    try {
      const r = await ingestCsv(projectId, file, parsed);
      setResult(r);
      onIngested();
    } catch (e) {
      setError(String(e));
    }
  }

  return (
    <div className="p-4 border rounded-lg">
      <h2 className="font-semibold mb-2">Carica CSV</h2>
      <input type="file" accept=".csv" onChange={(e) => setFile(e.target.files?.[0] ?? null)} className="mb-2" />
      <textarea
        className="border rounded w-full h-40 font-mono text-sm p-2 mb-2"
        value={mapping}
        onChange={(e) => setMapping(e.target.value)}
      />
      <button className="bg-black text-white px-3 py-1 rounded" onClick={handleUpload}>
        Importa
      </button>
      {error && <p className="text-red-600 mt-2">{error}</p>}
      {result && (
        <p className="text-green-700 mt-2">
          OK: {result.rows_ok}/{result.rows_total} righe (scartate {result.rows_skipped})
        </p>
      )}
    </div>
  );
}
```

- [ ] **Step 12: Create `frontend/src/components/MentionsTable.tsx`**

```typescript
import { useEffect, useState } from "react";
import { Mention, listMentions } from "../api";

export function MentionsTable({ projectId, reloadKey }: { projectId: number; reloadKey: number }) {
  const [mentions, setMentions] = useState<Mention[]>([]);

  useEffect(() => {
    listMentions(projectId).then(setMentions);
  }, [projectId, reloadKey]);

  return (
    <div className="p-4 border rounded-lg overflow-x-auto">
      <h2 className="font-semibold mb-2">Mentions ({mentions.length})</h2>
      <table className="w-full text-sm">
        <thead>
          <tr className="text-left border-b">
            <th className="py-1 pr-3">Autore</th>
            <th className="py-1 pr-3">Testo</th>
            <th className="py-1 pr-3">Sentiment</th>
            <th className="py-1 pr-3">Like</th>
            <th className="py-1 pr-3">Data</th>
          </tr>
        </thead>
        <tbody>
          {mentions.map((m) => (
            <tr key={m.id} className="border-b">
              <td className="py-1 pr-3">{m.author_handle}</td>
              <td className="py-1 pr-3">{m.text}</td>
              <td className="py-1 pr-3">{m.sentiment ?? ""}</td>
              <td className="py-1 pr-3">{m.likes ?? ""}</td>
              <td className="py-1 pr-3">{m.published_at?.slice(0, 10) ?? ""}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
```

- [ ] **Step 13: Create `frontend/src/App.tsx`**

```typescript
import { useState } from "react";
import { ProjectsPanel } from "./components/ProjectsPanel";
import { UploadPanel } from "./components/UploadPanel";
import { MentionsTable } from "./components/MentionsTable";

export default function App() {
  const [projectId, setProjectId] = useState<number | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  return (
    <div className="max-w-5xl mx-auto p-6 space-y-4">
      <h1 className="text-2xl font-bold">Research.Insight</h1>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <ProjectsPanel selectedId={projectId} onSelect={setProjectId} />
        <div className="md:col-span-2 space-y-4">
          {projectId === null ? (
            <p className="text-gray-500">Seleziona o crea un progetto per iniziare.</p>
          ) : (
            <>
              <UploadPanel projectId={projectId} onIngested={() => setReloadKey((k) => k + 1)} />
              <MentionsTable projectId={projectId} reloadKey={reloadKey} />
            </>
          )}
        </div>
      </div>
    </div>
  );
}
```

- [ ] **Step 14: Create `frontend/Dockerfile.dev`**

```dockerfile
FROM node:20-slim
WORKDIR /app
COPY package.json package-lock.json* ./
RUN npm install
COPY . .
EXPOSE 5173
CMD ["npm", "run", "dev"]
```

- [ ] **Step 15: Verify the frontend builds**

```bash
cd frontend
npm run build
```
Expected: build completes with no TypeScript errors and emits `dist/`.

- [ ] **Step 16: Commit**

```bash
cd ..
git add frontend/
git commit -m "feat: minimal React UI for projects, CSV upload, and mentions table"
```

---

## Task 9: docker-compose, docs, and end-to-end verification

**Files:**
- Create: `docker-compose.yml`, `README.md`, `CLAUDE.md`

**Interfaces:**
- Consumes: backend (`backend/Dockerfile`), frontend (`frontend/Dockerfile.dev`).
- Produces: a one-command local stack (`db`, `backend`, `frontend`).

- [ ] **Step 1: Create `docker-compose.yml`**

```yaml
services:
  db:
    image: postgres:16
    environment:
      POSTGRES_USER: postgres
      POSTGRES_PASSWORD: postgres
      POSTGRES_DB: research_insight
    ports:
      - "5432:5432"
    volumes:
      - pgdata:/var/lib/postgresql/data

  backend:
    build: ./backend
    depends_on:
      - db
    environment:
      DATABASE_URL: postgresql+psycopg2://postgres:postgres@db:5432/research_insight
      CORS_ORIGINS: http://localhost:5173
    command: sh -c "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"
    ports:
      - "8000:8000"

  frontend:
    build:
      context: ./frontend
      dockerfile: Dockerfile.dev
    depends_on:
      - backend
    ports:
      - "5173:5173"

volumes:
  pgdata:
```

> The Vite dev proxy targets `http://localhost:8000`. For container-to-container calls update the proxy target to `http://backend:8000`, or run the frontend on the host with `npm run dev` while only `db` + `backend` run in compose. Document the chosen path in README.

- [ ] **Step 2: Create `README.md`**

````markdown
# Research.Insight

Tool per velocizzare le analisi di web & social listening. M1 = walking skeleton:
crea progetto → carica un CSV con mapping → vedi le mentions normalizzate.

## Avvio (locale)

Backend + DB:
```bash
docker compose up db backend
```

Frontend (host):
```bash
cd frontend && npm install && npm run dev
```

App su http://localhost:5173 — API su http://localhost:8000 (`/health`, `/docs`).

## Test
```bash
cd backend && pytest          # backend
cd frontend && npm run test   # frontend
```
````

- [ ] **Step 3: Create `CLAUDE.md`**

```markdown
# Research.Insight — note per Claude

- **Stack:** FastAPI + SQLAlchemy 2.0 + Postgres (backend), React + TS + Vite + Tailwind (frontend), Polars per la normalizzazione.
- **Schema canonico:** vedi `backend/app/ingest/normalize.py` (`FIELD_TYPES`) e `backend/app/models/mention.py`.
- **Test:** backend con `pytest` (SQLite in-memory via `tests/conftest.py`); frontend con `vitest`.
- **Verifica e2e:** usare la skill Playwright (non è una dipendenza dell'app).
- **Roadmap:** M2 motore auto-adattivo (sniffing/fingerprint/mapping AI/zip), M3 analytics+indici, M4 output. Vedi `docs/superpowers/specs/2026-06-21-research-insight-design.md`.
```

- [ ] **Step 4: Bring up the full stack**

```bash
docker compose up --build db backend
# in a second terminal:
cd frontend && npm install && npm run dev
```
Expected: backend logs show Alembic `upgrade head` then Uvicorn running; `curl http://localhost:8000/health` returns `{"status":"ok"}`.

- [ ] **Step 5: End-to-end verification with the Playwright skill**

Use the Playwright skill to drive the browser at `http://localhost:5173`:
1. Create a project "Brand X".
2. Upload a small CSV (`Author,Message,Sentiment,Likes,Date`) with the default mapping.
3. Confirm the success line shows `OK: 2/2 righe` and the mentions table renders two rows with the correct authors and sentiment values.

Capture a screenshot as evidence.

- [ ] **Step 6: Commit**

```bash
git add docker-compose.yml README.md CLAUDE.md
git commit -m "chore: docker-compose stack, README, and CLAUDE notes for M1"
```

---

## Self-Review (completed during planning)

- **Spec coverage (M1 scope):** project creation ✅ (Task 4); heterogeneous-export ingestion — M1 covers a single CSV with explicit mapping ✅ (Tasks 3, 5), with auto-detection/fingerprint/AI-mapping/zip deferred to M2 by design; canonical mention schema ✅ (Task 2); Polars normalization ✅ (Task 3); mentions viewing ✅ (Tasks 6, 8); Postgres + alembic ✅ (Tasks 1, 7); docker-compose ✅ (Task 9); pytest + Vitest + Playwright verification ✅ (Tasks 1–9). Indices, dashboard, exports, ask-your-data, benchmarking are intentionally **M3/M4** and not in this plan.
- **Placeholder scan:** no TBD/TODO; every code step contains complete code. Task 7 Step 5 gives an explicit hand-written fallback if autogenerate cannot run without Postgres.
- **Type consistency:** `normalize_dataframe`/`coerce_value`/`FIELD_TYPES` names match across Tasks 3 and 5; `IngestResult` fields match between Task 5 schema, API, and Task 8 `api.ts`; `MentionOut` fields are a superset of the frontend `Mention` type (frontend reads a subset — consistent).

## Notes for execution
- Task 5's test references the mentions endpoint built in Task 6; execute Task 6 immediately after Task 5 (or temporarily trim the last three lines of the Task 5 test) so the suite is green at each commit.
- Backend tests run on SQLite for speed; the real runtime is Postgres. Keep M1 columns portable (already satisfied — `JSON` not `JSONB`, no `ARRAY`).
