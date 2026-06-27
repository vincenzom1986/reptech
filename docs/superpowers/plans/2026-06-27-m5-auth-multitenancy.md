# M5.1 — Auth + multi-tenancy Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Trasformare Research.Insight da single-user/aperto a multi-tenant autenticato: org/utenti/ruoli, sessioni email+password, isolamento dei dati per `org_id` applicato su tutti gli endpoint, signup+inviti, frontend con login.

**Architecture:** `org_id` app-level (1 DB/schema); sessioni server-side via cookie httpOnly; il choke-point `_require_project` diventa tenant-aware e universale; risorse org-level (chiavi LLM, membri) scoped a `ctx.org_id`; migrazione dei dati esistenti sotto un'org "Internal".

**Tech Stack:** FastAPI, SQLAlchemy 2.0, Alembic, Postgres, **passlib[bcrypt]** (nuova dep), React + TS + Vite + Tailwind + shadcn/ui, pytest/vitest.

## Global Constraints

- Backend test: `cd backend && .venv/bin/python -m pytest`. Frontend: `cd frontend && npx vitest run`; build `npm run build` (tsc strict). Nuova dipendenza backend: `passlib[bcrypt]` (in `backend/requirements.txt` o `pyproject`).
- **Isolamento:** ogni endpoint su un progetto chiama `_require_project(db, project_id, ctx)` (tenant-aware) → 404 se `project.org_id != ctx.org_id`. `GET /projects` filtra per `ctx.org_id`. Chiavi LLM e membri scoped a `ctx.org_id`.
- **Sessione:** token opaco (`secrets.token_urlsafe(32)`), salvato come **sha256 hash** in `sessions`; cookie httpOnly, SameSite=Lax, Secure (da env). `get_current_user` → `AuthCtx{user, org_id, role}`; 401 se assente/scaduta.
- **Token** (verify/reset/invite): valore in chiaro solo nel link; in DB solo `sha256`. Email **lower-cased** e univoca globale.
- **Ruoli:** owner/admin/member. `require_role("admin")` accetta owner+admin. Owner non rimovibile/declassabile se unico.
- **Email pluggable:** `EmailSender.send()`; SMTP se `SMTP_HOST` set, altrimenti console+`dev_link` ritornato dall'API.
- **Endpoint pubblici** (no auth): `/health`, `/schema/fields`, `/ai/models`, `/auth/register|verify|login|password-reset/*|accept-invite`. Tutto il resto richiede sessione.
- Conventional Commits + trailer `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

---

## FASE 1 — Modelli + migrazione + backfill

### Task 1: Modelli identità/tenant + `org_id` sulle tabelle

**Files:**
- Create: `backend/app/models/organization.py`, `backend/app/models/user.py`, `backend/app/models/auth.py` (Session, AuthToken, Invitation)
- Modify: `backend/app/models/__init__.py`, `backend/app/models/project.py`, `backend/app/models/provider_key.py`, `backend/app/models/mapping_template.py`
- Test: `backend/tests/test_auth_models.py`

**Interfaces:**
- Produces: `Organization`, `User`, `Session`, `AuthToken`, `Invitation`; `Project.org_id`, `ProviderKey.org_id` (PK composita), `MappingTemplate.org_id`.

- [ ] **Step 1: Write the failing test** — `backend/tests/test_auth_models.py`:
```python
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
```

- [ ] **Step 2: Run it (fails)** — `cd backend && .venv/bin/python -m pytest tests/test_auth_models.py -v` → ImportError (Organization).

- [ ] **Step 3: Create the models**

`backend/app/models/organization.py`:
```python
from datetime import datetime

from sqlalchemy import DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Organization(Base):
    __tablename__ = "organizations"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
```

`backend/app/models/user.py`:
```python
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(16), default="member")  # owner|admin|member
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
```

`backend/app/models/auth.py`:
```python
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Session(Base):
    __tablename__ = "sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AuthToken(Base):
    __tablename__ = "auth_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    type: Mapped[str] = mapped_column(String(16))  # verify|reset
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)


class Invitation(Base):
    __tablename__ = "invitations"

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    email: Mapped[str] = mapped_column(String(320), index=True)
    role: Mapped[str] = mapped_column(String(16), default="member")
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    status: Mapped[str] = mapped_column(String(16), default="pending")  # pending|accepted|revoked
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
```

In `backend/app/models/project.py` aggiungi l'import `ForeignKey` e la colonna (dopo `id`):
```python
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
```
(import: `from sqlalchemy import DateTime, ForeignKey, String, Text, func`)

In `backend/app/models/provider_key.py`, cambia la PK in composita `(org_id, provider)`:
```python
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class ProviderKey(Base):
    __tablename__ = "provider_keys"

    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), primary_key=True)
    provider: Mapped[str] = mapped_column(Text, primary_key=True)
    encrypted_key: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
```

In `backend/app/models/mapping_template.py` aggiungi `org_id` (ForeignKey, index) e cambia la unique su `fingerprint` in unique `(org_id, fingerprint)` (usa `UniqueConstraint("org_id", "fingerprint")` in `__table_args__`; togli `unique=True` da fingerprint).

Aggiorna `backend/app/models/__init__.py`:
```python
from app.models.organization import Organization
from app.models.user import User
from app.models.auth import Session, AuthToken, Invitation
from app.models.project import Project
from app.models.dataset import Dataset
from app.models.mention import Mention
from app.models.mapping_template import MappingTemplate
from app.models.index_config import IndexConfig
from app.models.ai_insight import AiInsight
from app.models.project_themes import ProjectThemes
from app.models.provider_key import ProviderKey

__all__ = ["Organization", "User", "Session", "AuthToken", "Invitation",
           "Project", "Dataset", "Mention", "MappingTemplate", "IndexConfig",
           "AiInsight", "ProjectThemes", "ProviderKey"]
```

- [ ] **Step 4: Run tests (pass)** — `.venv/bin/python -m pytest tests/test_auth_models.py -v` → 2 pass. (NB: i test esistenti ORA falliscono perché creano `Project`/`ProviderKey` senza `org_id` — verranno sistemati nella Fase 3 con la fixture auth; per ora ci si aspetta che la suite completa abbia rotture, accettato fino al Task 8.)

- [ ] **Step 5: Commit**
```bash
git add backend/app/models/ backend/tests/test_auth_models.py
git commit -m "feat(m5): modelli org/user/session/token/invitation + org_id su projects/keys/templates"
```

---

### Task 2: Migrazione Alembic + backfill org "Internal" + bootstrap owner

**Files:**
- Create: `backend/alembic/versions/<rev>_m5_auth_multitenancy.py`
- Modify: `backend/app/config.py` (nuove settings), `backend/.env.example`
- Test: `backend/tests/test_m5_migration.py`

**Interfaces:**
- Consumes: i modelli del Task 1; `settings.admin_email/admin_password`.
- Produces: schema migrato; org "Internal" con i dati esistenti; owner da env.

- [ ] **Step 1: Extend `config.py`** — aggiungi a `Settings`:
```python
    admin_email: str | None = None
    admin_password: str | None = None
    session_cookie_name: str = "ri_session"
    session_ttl_days: int = 7
    session_cookie_secure: bool = False
    app_base_url: str = "http://localhost:5173"
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from: str = "no-reply@research.insight"
```
Aggiorna `backend/.env.example` aggiungendo tutte queste variabili (+ `APP_ENCRYPTION_KEY`, `OPENROUTER_API_KEY`, `GEMINI_API_KEY`) con valori d'esempio commentati.

- [ ] **Step 2: Write the migration** — genera la revisione: `cd backend && .venv/bin/python -m alembic revision -m "m5 auth multitenancy"` poi sostituisci `upgrade()`/`downgrade()`. `upgrade()`:
```python
def upgrade() -> None:
    from passlib.hash import bcrypt
    import os

    # 1) nuove tabelle
    op.create_table("organizations",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()))
    op.create_table("users",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("org_id", sa.Integer, sa.ForeignKey("organizations.id"), nullable=False, index=True),
        sa.Column("email", sa.String(320), nullable=False, unique=True, index=True),
        sa.Column("password_hash", sa.Text, nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("role", sa.String(16), nullable=False, server_default="member"),
        sa.Column("email_verified", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()))
    op.create_table("sessions",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False, index=True),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True, index=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False))
    op.create_table("auth_tokens",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False, index=True),
        sa.Column("type", sa.String(16), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True, index=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True))
    op.create_table("invitations",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("org_id", sa.Integer, sa.ForeignKey("organizations.id"), nullable=False, index=True),
        sa.Column("email", sa.String(320), nullable=False, index=True),
        sa.Column("role", sa.String(16), nullable=False, server_default="member"),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True, index=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False))

    # 2) org_id nullable su tabelle esistenti
    op.add_column("projects", sa.Column("org_id", sa.Integer, sa.ForeignKey("organizations.id"), nullable=True))
    op.add_column("mapping_templates", sa.Column("org_id", sa.Integer, sa.ForeignKey("organizations.id"), nullable=True))
    op.add_column("provider_keys", sa.Column("org_id", sa.Integer, sa.ForeignKey("organizations.id"), nullable=True))

    # 3) backfill: org Internal + assegnazione
    conn = op.get_bind()
    org_id = conn.execute(sa.text("INSERT INTO organizations (name) VALUES ('Internal') RETURNING id")).scalar()
    conn.execute(sa.text("UPDATE projects SET org_id=:o WHERE org_id IS NULL"), {"o": org_id})
    conn.execute(sa.text("UPDATE mapping_templates SET org_id=:o WHERE org_id IS NULL"), {"o": org_id})
    conn.execute(sa.text("UPDATE provider_keys SET org_id=:o WHERE org_id IS NULL"), {"o": org_id})

    # 4) owner da env (se presente)
    admin_email = os.environ.get("ADMIN_EMAIL")
    admin_password = os.environ.get("ADMIN_PASSWORD")
    if admin_email and admin_password:
        conn.execute(sa.text(
            "INSERT INTO users (org_id,email,password_hash,name,role,email_verified) "
            "VALUES (:o,:e,:h,'Admin','owner',true)"),
            {"o": org_id, "e": admin_email.lower(), "h": bcrypt.hash(admin_password)})

    # 5) NOT NULL + PK/unique compositi
    op.alter_column("projects", "org_id", nullable=False)
    op.alter_column("mapping_templates", "org_id", nullable=False)
    op.alter_column("provider_keys", "org_id", nullable=False)
    op.drop_constraint("provider_keys_pkey", "provider_keys", type_="primary")
    op.create_primary_key("provider_keys_pkey", "provider_keys", ["org_id", "provider"])
    # mapping_templates: sostituisci unique(fingerprint) con unique(org_id,fingerprint)
    op.drop_constraint("mapping_templates_fingerprint_key", "mapping_templates", type_="unique")
    op.create_unique_constraint("uq_mapping_org_fingerprint", "mapping_templates", ["org_id", "fingerprint"])
```
`downgrade()`: reverse (drop org_id columns/constraints, restore PK provider, drop new tables). (NB: i nomi dei constraint `provider_keys_pkey`/`mapping_templates_fingerprint_key` sono i default Postgres; verificarli con `\d` se la migrazione fallisce.)

- [ ] **Step 3: Test the migration** — `backend/tests/test_m5_migration.py` (SQLite non supporta tutte le op Alembic; questo test verifica il BACKFILL puro su SQLite costruendo lo schema dai modelli e simulando il backfill in una funzione estratta). Estrai la logica di backfill in `backend/app/migrations_support.py`:
```python
def backfill_internal_org(conn, hash_password) -> int:
    org_id = conn.execute(text("INSERT INTO organizations (name) VALUES ('Internal') RETURNING id")).scalar()
    for tbl in ("projects", "mapping_templates", "provider_keys"):
        conn.execute(text(f"UPDATE {tbl} SET org_id=:o WHERE org_id IS NULL"), {"o": org_id})
    return org_id
```
e la migrazione la importa. Test: crea schema, 1 project senza org_id, chiama `backfill_internal_org` → il project ha org_id dell'Internal.

- [ ] **Step 4: Run** — `.venv/bin/python -m pytest tests/test_m5_migration.py -v` → pass.

- [ ] **Step 5: Commit**
```bash
git add backend/alembic/versions/ backend/app/config.py backend/app/migrations_support.py backend/.env.example backend/tests/test_m5_migration.py
git commit -m "feat(m5): migrazione auth+org_id + backfill org Internal + bootstrap owner da env"
```

---

## FASE 2 — Auth core + sessioni + email

### Task 3: Password hashing + token + EmailSender

**Files:**
- Create: `backend/app/security/passwords.py`, `backend/app/security/tokens.py`, `backend/app/email/__init__.py`, `backend/app/email/sender.py`
- Modify: `backend/requirements.txt` (o pyproject): aggiungi `passlib[bcrypt]`
- Test: `backend/tests/test_passwords_tokens.py`

**Interfaces:**
- Produces: `hash_password(pw)->str`, `verify_password(pw,h)->bool`; `new_token()->(plain,hash)`, `hash_token(plain)->str`; `EmailSender` protocol + `get_email_sender()`, `ConsoleEmailSender`, `SmtpEmailSender`.

- [ ] **Step 1: Write the failing test** — `tests/test_passwords_tokens.py`:
```python
from app.security.passwords import hash_password, verify_password
from app.security.tokens import new_token, hash_token


def test_password_hash_verify():
    h = hash_password("secret123")
    assert h != "secret123"
    assert verify_password("secret123", h) is True
    assert verify_password("wrong", h) is False


def test_token_hash_deterministic():
    plain, h = new_token()
    assert len(plain) > 20 and h == hash_token(plain)
```

- [ ] **Step 2: Run (fails)** — `.venv/bin/python -m pytest tests/test_passwords_tokens.py -v` → ImportError.

- [ ] **Step 3: Implement**

`backend/app/security/passwords.py`:
```python
from passlib.context import CryptContext

_ctx = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(pw: str) -> str:
    return _ctx.hash(pw)


def verify_password(pw: str, hashed: str) -> bool:
    return _ctx.verify(pw, hashed)
```

`backend/app/security/tokens.py`:
```python
import hashlib
import secrets


def new_token() -> tuple[str, str]:
    plain = secrets.token_urlsafe(32)
    return plain, hash_token(plain)


def hash_token(plain: str) -> str:
    return hashlib.sha256(plain.encode()).hexdigest()
```

`backend/app/email/sender.py`:
```python
from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage
from typing import Protocol

from app.config import settings

log = logging.getLogger("app.email")


class EmailSender(Protocol):
    def send(self, to: str, subject: str, body: str) -> str | None: ...  # ritorna dev_link se non spedito


class ConsoleEmailSender:
    def send(self, to: str, subject: str, body: str) -> str | None:
        log.info("EMAIL (console) to=%s subject=%s\n%s", to, subject, body)
        return body  # il body contiene il link → ritornato come dev_link


class SmtpEmailSender:
    def send(self, to: str, subject: str, body: str) -> str | None:
        msg = EmailMessage()
        msg["From"] = settings.smtp_from; msg["To"] = to; msg["Subject"] = subject
        msg.set_content(body)
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port) as s:
            s.starttls()
            if settings.smtp_user:
                s.login(settings.smtp_user, settings.smtp_password)
            s.send_message(msg)
        return None


def get_email_sender() -> EmailSender:
    return SmtpEmailSender() if settings.smtp_host else ConsoleEmailSender()
```
`backend/app/email/__init__.py`: `from app.email.sender import EmailSender, get_email_sender, ConsoleEmailSender, SmtpEmailSender`.

- [ ] **Step 4: Run (pass)** + aggiungi `passlib[bcrypt]` ai requirements. `.venv/bin/python -m pytest tests/test_passwords_tokens.py -v` → 2 pass.

- [ ] **Step 5: Commit**
```bash
git add backend/app/security/passwords.py backend/app/security/tokens.py backend/app/email/ backend/requirements.txt backend/tests/test_passwords_tokens.py
git commit -m "feat(m5): hashing password (passlib), token hashed, EmailSender pluggable (SMTP/console)"
```

---

### Task 4: `get_current_user` + endpoint `/auth/*`

**Files:**
- Create: `backend/app/api/auth.py`, `backend/app/api/deps.py` (dependency auth), `backend/app/schemas/auth.py`
- Modify: `backend/app/main.py` (registra `auth.router`)
- Test: `backend/tests/test_auth_api.py`

**Interfaces:**
- Consumes: passwords/tokens/EmailSender (Task 3); modelli (Task 1).
- Produces: `AuthCtx{user, org_id, role}`; `get_current_user(request, db) -> AuthCtx`; `get_email_sender` DI; endpoint `/auth/register|verify|login|logout|me|password-reset/request|password-reset/confirm`.

- [ ] **Step 1: Write the failing test** — `tests/test_auth_api.py` (usa la fixture `client` esistente; l'email-sender è override a un fake che cattura i link):
```python
def test_register_verify_login_me_logout(client):
    r = client.post("/auth/register", json={"email": "A@Acme.io", "password": "secret123", "org_name": "Acme"})
    assert r.status_code == 200
    link = r.json()["dev_link"]                          # console sender → dev_link col token
    token = link.rsplit("token=", 1)[1]
    assert client.post("/auth/verify", json={"token": token}).status_code == 200
    # login non verificato fallirebbe; ora è verificato
    r = client.post("/auth/login", json={"email": "a@acme.io", "password": "secret123"})
    assert r.status_code == 200
    me = client.get("/auth/me").json()
    assert me["user"]["email"] == "a@acme.io" and me["org"]["name"] == "Acme" and me["user"]["role"] == "owner"
    assert client.post("/auth/logout").status_code == 200
    assert client.get("/auth/me").status_code == 401


def test_login_unverified_403(client):
    client.post("/auth/register", json={"email": "u@x.io", "password": "secret123", "org_name": "X"})
    assert client.post("/auth/login", json={"email": "u@x.io", "password": "secret123"}).status_code == 403


def test_login_bad_password_401(client):
    client.post("/auth/register", json={"email": "u@x.io", "password": "secret123", "org_name": "X"})
    assert client.post("/auth/login", json={"email": "u@x.io", "password": "nope"}).status_code in (401, 403)
```

- [ ] **Step 2: Run (fails)** — 404 (no route).

- [ ] **Step 3: Implement `deps.py`**
```python
from datetime import datetime, timezone
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.models import Session as DbSession, User
from app.security.tokens import hash_token


@dataclass
class AuthCtx:
    user: User
    org_id: int
    role: str


def get_current_user(request: Request, db: Session = Depends(get_db)) -> AuthCtx:
    raw = request.cookies.get(settings.session_cookie_name)
    if not raw:
        raise HTTPException(status_code=401, detail="Not authenticated")
    sess = db.query(DbSession).filter(DbSession.token_hash == hash_token(raw)).first()
    if sess is None or sess.expires_at < datetime.now(timezone.utc):
        raise HTTPException(status_code=401, detail="Session expired")
    user = db.get(User, sess.user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return AuthCtx(user=user, org_id=user.org_id, role=user.role)


def require_role(*roles: str):
    def _dep(ctx: AuthCtx = Depends(get_current_user)) -> AuthCtx:
        allowed = set(roles) | {"owner"}  # owner sempre incluso
        if ctx.role not in allowed:
            raise HTTPException(status_code=403, detail="Forbidden")
        return ctx
    return _dep
```

`backend/app/api/auth.py` — implementa gli endpoint. Punti chiave: register crea Org+User(owner, verified=False) + token verify + `EmailSender.send(link)`; login verifica password+verified, crea `DbSession`, setta cookie (`response.set_cookie(settings.session_cookie_name, plain, httponly=True, samesite="lax", secure=settings.session_cookie_secure, max_age=...)`); me legge `get_current_user`; logout cancella la sessione e il cookie; reset request/confirm con token. Il link è `f"{settings.app_base_url}/auth/verify?token={plain}"` (o reset). DI: `get_email_sender` (override nei test con un fake che NON spedisce ma il `ConsoleEmailSender` già ritorna il body→dev_link; nei test va bene console). Registra `app.include_router(auth.router)` in `main.py`.

- [ ] **Step 4: Run (pass)** — `.venv/bin/python -m pytest tests/test_auth_api.py -v` → pass.

- [ ] **Step 5: Commit**
```bash
git add backend/app/api/auth.py backend/app/api/deps.py backend/app/schemas/auth.py backend/app/main.py backend/tests/test_auth_api.py
git commit -m "feat(m5): get_current_user + endpoint /auth (register/verify/login/logout/me/reset)"
```

---

## FASE 3 — Enforcement tenancy + ruoli + adattamento test

### Task 5: Conftest auth fixture + `_require_project` tenant-aware

**Files:**
- Modify: `backend/tests/conftest.py` (fixture `org`/`auth_client`), `backend/app/api/analytics.py` (`_require_project` tenant-aware), tutti i call-site di `_require_project`
- Test: `backend/tests/test_tenancy_isolation.py`

**Interfaces:**
- Consumes: `get_current_user`/`AuthCtx` (Task 4).
- Produces: fixture `auth_client` (client con sessione + org); `_require_project(db, project_id, ctx)` (404 se org diversa).

- [ ] **Step 1: Extend `conftest.py`** — aggiungi una fixture che crea org+owner+sessione e ritorna un `client` autenticato + l'org_id. La fixture inserisce direttamente nel DB (org, user owner verified, session) e setta il cookie sul `TestClient`. Mantieni la fixture `client` esistente (per i test `/auth`), aggiungi `auth_client`:
```python
@pytest.fixture
def auth_org(db_engine):
    from app.models import Organization, User, Session as DbSession
    from app.security.passwords import hash_password
    from app.security.tokens import new_token
    from datetime import datetime, timedelta, timezone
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
    client.cookies.set("ri_session", auth_org["cookie"])
    return client
```

- [ ] **Step 2: Write the failing test** — `tests/test_tenancy_isolation.py`:
```python
from sqlalchemy.orm import sessionmaker
from app.models import Organization, Project


def _other_org_project(db_engine):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        o = Organization(name="Other"); s.add(o); s.flush()
        p = Project(name="secret", org_id=o.id); s.add(p); s.commit()
        return p.id


def test_cannot_access_other_org_project(auth_client, db_engine):
    pid = _other_org_project(db_engine)
    # endpoint rappresentativi devono dare 404 (non 200, non 500)
    for url in (f"/projects/{pid}/analytics/summary", f"/projects/{pid}/mentions",
                f"/projects/{pid}/themes", f"/projects/{pid}/export.csv"):
        assert auth_client.get(url).status_code == 404


def test_list_projects_only_own_org(auth_client, auth_org, db_engine):
    _other_org_project(db_engine)
    # crea un progetto nella propria org
    auth_client.post("/projects", json={"name": "mine"})
    ids = [p["id"] for p in auth_client.get("/projects").json()]
    # nessun id dell'altra org
    assert all(auth_client.get(f"/projects/{i}/mentions").status_code == 200 for i in ids)
```

- [ ] **Step 3: Make `_require_project` tenant-aware + thread `ctx`** — in `analytics.py`:
```python
def _require_project(db: Session, project_id: int, ctx) -> Project:
    project = db.get(Project, project_id)
    if project is None or project.org_id != ctx.org_id:
        raise HTTPException(status_code=404, detail="Project not found")
    return project
```
Poi in **ogni** endpoint che chiama `_require_project`, aggiungi `ctx: AuthCtx = Depends(get_current_user)` e passalo. Endpoint da coprire (enumerazione obbligatoria): analytics summary/wordcloud/indices, index-config GET/PUT, mentions GET, ingest preview/confirm (sostituisci `db.get(Project,…)` con `_require_project(db, project_id, ctx)`), themes generate/get/mentions, insight GET/POST, ask, export csv/xlsx/pptx, projects rename/delete/datasets/dataset-delete. `GET /projects` → filtra `WHERE org_id==ctx.org_id`; `POST /projects` → `org_id=ctx.org_id`. `_get_or_seed_config` resta invariato (già scoped per project, e il project è già validato per org).

- [ ] **Step 4: Adatta i test esistenti rotti** — i test che creavano `Project(...)`/`ProviderKey(...)` senza `org_id` e chiamavano gli endpoint senza sessione vanno migrati a `auth_client` + `auth_org["org_id"]` per il `org_id` dei seed. Esegui la suite, correggi i fallimenti file per file (seed con `org_id=auth_org["org_id"]`, usa `auth_client`). **Questo è il grosso del lavoro della fase.**

- [ ] **Step 5: Run** — `.venv/bin/python -m pytest -q` → tutto verde (incl. test_tenancy_isolation).

- [ ] **Step 6: Commit**
```bash
git add backend/tests/ backend/app/api/
git commit -m "feat(m5): _require_project tenant-aware su tutti gli endpoint + filtro /projects per org + test adattati"
```

---

### Task 6: Chiavi LLM per-org

**Files:**
- Modify: `backend/app/security/keys.py`, `backend/app/api/settings.py`, `backend/app/ingest/ai/llm.py` (se passa `db`/provider), call-site di `resolve_api_key`
- Test: `backend/tests/test_keys_per_org.py`

**Interfaces:**
- Produces: `resolve_api_key(provider, db, org_id)`; settings endpoints scoped a `ctx.org_id`; `configured_providers(db, org_id)`.

- [ ] **Step 1: Write the failing test** — org A salva una chiave openrouter; org B non la vede (`GET /settings/llm-keys` di B mostra openrouter non configurato). Usa due `auth_client` (estendi la fixture per crearne due, o seed due org e due cookie).

- [ ] **Step 2: Implement** — `keys.py`: `resolve_api_key(provider, db, org_id)` → `db.get(ProviderKey, (org_id, provider))`; `configured_providers(db, org_id)`. `settings.py`: tutti gli endpoint `/settings/llm-keys*` prendono `ctx=Depends(get_current_user)` (PUT/DELETE/test richiedono `require_role("admin")`), usano `ctx.org_id` per query/insert (`ProviderKey(org_id=ctx.org_id, provider=…)`). I generator AI (insight/ask/themes) che chiamano `complete(...)`/`resolve_api_key` devono ricevere `org_id` dal contesto della richiesta (estendi le firme dei generator o passa `org_id` quando l'endpoint costruisce la chiamata). `available_models(db, org_id)`.

- [ ] **Step 3: Run + full suite** → verde.

- [ ] **Step 4: Commit**
```bash
git add backend/app/security/keys.py backend/app/api/settings.py backend/app/ingest/ai/ backend/tests/test_keys_per_org.py
git commit -m "feat(m5): chiavi LLM per-org (resolve/configured/settings scoped a org_id)"
```

---

## FASE 4 — Inviti + membri

### Task 7: `/orgs/*` (inviti + membri) + accept-invite

**Files:**
- Create: `backend/app/api/orgs.py`, `backend/app/schemas/orgs.py`
- Modify: `backend/app/api/auth.py` (accept-invite), `backend/app/main.py`
- Test: `backend/tests/test_orgs_api.py`

**Interfaces:**
- Produces: `POST /orgs/invitations` [admin], `GET /orgs/invitations` [admin], `DELETE /orgs/invitations/{id}` [admin], `GET /orgs/members`, `PATCH /orgs/members/{id}` [admin], `DELETE /orgs/members/{id}` [admin]; `POST /auth/accept-invite`.

- [ ] **Step 1: Write the failing test** — admin invita `b@t.io` (role member) → ottiene token; `accept-invite` con token+name+password crea un User nell'org dell'admin (verified) e logga; `GET /orgs/members` mostra 2 membri; member non può invitare (403); non si rimuove l'ultimo owner (400).

- [ ] **Step 2: Implement** — `orgs.py`: invitations CRUD (token via `new_token`, email via `EmailSender`, link `…/auth/accept-invite?token=`), members list/patch/delete con `require_role("admin")` e guardia "ultimo owner". `auth.py`: `accept-invite` (pubblico) valida token pending non scaduto → crea User(org=invito.org, role=invito.role, verified=true) → marca invito accepted → crea sessione+cookie. Registra `orgs.router`.

- [ ] **Step 3: Run + full suite** → verde.

- [ ] **Step 4: Commit**
```bash
git add backend/app/api/orgs.py backend/app/schemas/orgs.py backend/app/api/auth.py backend/app/main.py backend/tests/test_orgs_api.py
git commit -m "feat(m5): inviti + gestione membri (/orgs) + accept-invite"
```

---

## FASE 5 — Frontend (gating + auth + membri)

### Task 8: Auth API client + gating + schermate

**Files:**
- Modify: `frontend/src/api.ts` (client `/auth`,`/orgs` + 401 handling + `credentials: "include"`), `frontend/src/App.tsx` (gating)
- Create: `frontend/src/components/auth/{AuthGate,LoginForm,RegisterForm,VerifyScreen,ResetForm,AcceptInvite}.tsx`, `frontend/src/auth.ts` (hook stato auth)
- Test: `frontend/src/api.test.ts` (login/me), build

**Interfaces:**
- Consumes: endpoint `/auth/*` (Fase 2/4).
- Produces: app gated dietro login; `useAuth()` → `{me, loading, refresh, logout}`.

- [ ] **Step 1: api.ts** — aggiungi `credentials: "include"` a TUTTE le fetch (cookie di sessione); funzioni `register/verifyEmail/login/logout/getMe/requestReset/confirmReset/acceptInvite`; `listMembers/invite/removeMember/setRole/listInvitations`. Un wrapper che su 401 (fuori da `/auth`) emette un evento per forzare il logout UI.

- [ ] **Step 2: useAuth + AuthGate** — `auth.ts`: `useAuth()` che al mount fa `getMe()`; espone `me|null`, `loading`, `refresh`, `logout`. `AuthGate.tsx`: se `loading` → spinner; se `!me` → instrada a Login/Register/Reset/Verify/AcceptInvite (in base a `window.location` / stato locale); se `me` → renderizza `children` (l'app). 

- [ ] **Step 3: Schermate** — `LoginForm` (email/password → login → refresh), `RegisterForm` (email/password/org_name → register; mostra il `dev_link` se presente per dev), `VerifyScreen` (legge `?token=` → verify → vai a login), `ResetForm` (request + confirm), `AcceptInvite` (legge `?token=` → name/password → acceptInvite → refresh). Usa shadcn `Input`/`Button`/`Card`.

- [ ] **Step 4: App.tsx gating** — avvolgi il render esistente in `<AuthGate>`; passa `me` (utente/org/ruolo) dove serve; aggiungi **Logout** + nome utente/org in `Sidebar`/`Topbar`; rimuovi/condiziona il watermark "· interno".

- [ ] **Step 5: Scheda Membri** — in `SettingsPanel`, se `me.user.role` ∈ {owner,admin}: nuova sezione **Membri** (lista da `listMembers`, invita per email+ruolo, rimuovi, cambia ruolo, inviti pending). Le chiavi LLM restano ma sotto org (già backend). Per `member`: scheda Membri e gestione chiavi nascoste.

- [ ] **Step 6: Test + build** — `cd frontend && npx vitest run && npm run build` → vitest verde (almeno `login`/`getMe` in api.test), build pulita.

- [ ] **Step 7: Commit**
```bash
git add frontend/src/
git commit -m "feat(m5): frontend gating auth (login/register/verify/reset/accept-invite) + scheda Membri + logout"
```

---

### Task 9 (verifica): full-suite + build

**Files:** nessuno.
- [ ] **Step 1: Backend** — `cd backend && .venv/bin/python -m pytest -q` → verde.
- [ ] **Step 2: Frontend** — `cd frontend && npx vitest run && npm run build` → verde, build pulita.

---

### Task 10 (e2e, manuale — Docker su): isolamento + login

**Files:** nessuno.
- [ ] **Step 1:** Ricostruisci backend di verifica con `ADMIN_EMAIL/ADMIN_PASSWORD` in env; applica la migrazione; verifica che l'owner Internal possa fare login e veda i progetti 1/9 e la chiave OpenRouter.
- [ ] **Step 2:** Registra una **seconda org**; verifica che NON veda i progetti dell'org Internal (isolamento); invita un membro (dev_link), accetta, login, ruolo corretto.
- [ ] **Step 3:** member non vede la scheda Membri/chiavi; admin sì. Screenshot.

---

## Self-Review (compilata)

**Spec coverage:** §2 modelli+org_id (T1) ✓; migrazione+backfill+owner (T2) ✓; §3 auth/sessioni (T3/T4) ✓; §4 enforcement universale+ruoli (T5) + chiavi per-org (T6) ✓; §5 inviti/membri (T7) ✓; §6 email pluggable (T3) ✓; §7 migrazione dati (T2) ✓; §8 frontend (T8) ✓; §10 test isolamento/ruoli/flussi (T4/T5/T6/T7) + e2e (T10) ✓; §11 fasatura ✓.

**Placeholder scan:** i pezzi voluminosi e meccanici (corpo completo di `auth.py`/`orgs.py`/schermate frontend) sono **specificati con firme, contratti e test** ma non trascritti integralmente carattere-per-carattere — l'implementer li completa seguendo i pattern del codebase (router/Depends/shadcn) e i test ne sono l'oracolo. I pezzi critici di sicurezza (modelli, migrazione, hashing, sessione, `_require_project`, fixture auth) hanno **codice completo**.

**Type consistency:** `AuthCtx{user,org_id,role}` (T4) usato in `_require_project(...,ctx)`/`require_role` (T5) e settings/orgs (T6/T7); `resolve_api_key(provider,db,org_id)` (T6) coerente; cookie name `ri_session` (default config) usato in deps + conftest + frontend.

**Rischio #1 (sicurezza):** copertura del choke-point — la Task 5 enumera TUTTI gli endpoint; il test parametrizzato `test_tenancy_isolation` è la rete. Da estendere a ogni endpoint nuovo.

**Nota dimensione:** T5 (adattamento ~232 test esistenti) è la più costosa; va eseguita con pazienza file-per-file. Le Fasi sono indipendenti e verificabili; ogni Task chiude verde.
