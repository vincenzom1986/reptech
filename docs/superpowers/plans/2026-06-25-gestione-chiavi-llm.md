# Gestione chiavi LLM in-app — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Configurare le chiavi LLM dalla UI (non più solo `.env`), cifrate a riposo nel DB, con test di validità; aggiungere il provider Gemini e modelli economici.

**Architecture:** Cifratura Fernet (master key da env o file gitignorato) → tabella `provider_keys` cifrata → resolver `resolve_api_key` (DB>env) iniettato in `complete()` → router `/settings/llm-keys` (list/set/delete/test) → sezione UI "Impostazioni" globale. `available_models(db)` considera DB ∪ env.

**Tech Stack:** FastAPI, SQLAlchemy 2.0, Alembic, `cryptography` (Fernet), LiteLLM, React + TS + Vite + Tailwind + shadcn/ui, vitest.

## Global Constraints

- Test backend: `cd backend && .venv/bin/python -m pytest` (bare `python` NON in PATH, usare sempre `.venv/bin/python`). Frontend: `cd frontend && npx vitest run <file>`; build `cd frontend && npm run build` (tsc -b strict + vite, deve essere pulita).
- Nuova dep `cryptography>=42` in `requirements.txt` + installata nel venv. Nessuna nuova dipendenza frontend.
- **Il plaintext della chiave non lascia mai il backend**: nessuna API ritorna la chiave intera (solo `hint` = ultimi ~4 caratteri).
- **Precedenza chiave: DB > env.** Le installazioni con `.env` continuano a funzionare; l'in-app sovrascrive.
- Provider gestiti = prefisso litellm del model-id: `anthropic`, `openai`, `openrouter`, `gemini` (env `GEMINI_API_KEY`). Label UI "Google Gemini".
- Solo modelli **capaci/coerenti** nella lista curata (no modelli minuscoli/free instabili come default per l'analisi). Default resta `settings.llm_model` (Sonnet). Tier free solo per il ping di "Testa".
- Migrazione Alembic per la nuova tabella (down_revision = `f6a7b8c9d0e1`). `backend/.app_key` in `.gitignore`.
- Conventional Commits + trailer finale `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

---

### Task 1: Cifratura (Fernet) + dipendenza + config

**Files:**
- Modify: `backend/requirements.txt`, `backend/app/config.py`, `.gitignore`
- Create: `backend/app/security/__init__.py`, `backend/app/security/crypto.py`
- Test: `backend/tests/test_crypto.py`

**Interfaces:**
- Consumes: `cryptography.fernet.Fernet`; `app.config.settings`.
- Produces: `app.security.crypto.encrypt(plaintext: str) -> str`, `decrypt(token: str) -> str`.

- [ ] **Step 1: Aggiungi la dipendenza e installala**

In `backend/requirements.txt`, dopo la riga `openpyxl>=3.1` (o in coda al blocco deps), aggiungi:
```
cryptography>=42
```
Installa: `cd backend && .venv/bin/pip install "cryptography>=42"`. Verifica: `.venv/bin/python -c "from cryptography.fernet import Fernet; print('ok')"` stampa `ok`.

- [ ] **Step 2: Aggiungi `app_encryption_key` alla config**

In `backend/app/config.py`, dentro `class Settings`, aggiungi un campo (dopo `staging_dir`):
```python
    app_encryption_key: str | None = None
```
(pydantic-settings lo legge da env `APP_ENCRYPTION_KEY`; default `None`.)

- [ ] **Step 3: Aggiungi `.app_key` al `.gitignore`**

In `.gitignore`, nel blocco "Env / secrets" (dopo `.env`), aggiungi:
```
.app_key
backend/.app_key
```

- [ ] **Step 4: Scrivi i test (falliranno)**

`backend/tests/test_crypto.py`:
```python
from app.security.crypto import decrypt, encrypt


def test_encrypt_decrypt_roundtrip():
    secret = "sk-ant-abc123XYZ"
    token = encrypt(secret)
    assert token != secret  # cifrato, non in chiaro
    assert decrypt(token) == secret


def test_two_encryptions_differ_but_decrypt_equal():
    a, b = encrypt("same"), encrypt("same")
    assert a != b  # Fernet include nonce/timestamp
    assert decrypt(a) == decrypt(b) == "same"
```

- [ ] **Step 5: Esegui i test per vederli fallire**

Run: `cd backend && .venv/bin/python -m pytest tests/test_crypto.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.security.crypto'`.

- [ ] **Step 6: Implementa `app/security/`**

`backend/app/security/__init__.py`: file vuoto.

`backend/app/security/crypto.py`:
```python
from __future__ import annotations

import logging
from functools import lru_cache
from pathlib import Path

from cryptography.fernet import Fernet

from app.config import settings

# backend/.app_key  (crypto.py → security → app → backend)
_KEY_FILE = Path(__file__).resolve().parents[2] / ".app_key"


def _load_or_create_key() -> bytes:
    if settings.app_encryption_key:
        return settings.app_encryption_key.encode()
    if _KEY_FILE.exists():
        return _KEY_FILE.read_bytes().strip()
    key = Fernet.generate_key()
    _KEY_FILE.write_bytes(key)
    logging.getLogger("app.security").warning(
        "APP_ENCRYPTION_KEY non impostata: generata una master key in %s. "
        "Impostala via env in produzione; se il file va perso, le chiavi salvate vanno re-inserite.",
        _KEY_FILE,
    )
    return key


@lru_cache(maxsize=1)
def _fernet() -> Fernet:
    return Fernet(_load_or_create_key())


def encrypt(plaintext: str) -> str:
    return _fernet().encrypt(plaintext.encode()).decode()


def decrypt(token: str) -> str:
    return _fernet().decrypt(token.encode()).decode()
```

- [ ] **Step 7: Esegui i test (devono passare)**

Run: `cd backend && .venv/bin/python -m pytest tests/test_crypto.py -v`
Expected: PASS (2 test). NB: il primo run può creare `backend/.app_key` (gitignorato) — è atteso.

- [ ] **Step 8: Commit**

```bash
git add backend/requirements.txt backend/app/config.py .gitignore backend/app/security/ backend/tests/test_crypto.py
git commit -m "feat(security): cifratura Fernet per i segreti (master key da env o .app_key)"
```

---

### Task 2: Modello `ProviderKey` + migrazione

**Files:**
- Create: `backend/app/models/provider_key.py`, `backend/alembic/versions/g7b8c9d0e1f2_provider_keys.py`
- Modify: `backend/app/models/__init__.py`
- Test: `backend/tests/test_provider_key_model.py`

**Interfaces:**
- Consumes: `app.db.Base`.
- Produces: `app.models.ProviderKey` (colonne: `provider` PK str, `encrypted_key` str, `created_at`, `updated_at`).

- [ ] **Step 1: Scrivi il test (fallirà)**

`backend/tests/test_provider_key_model.py`:
```python
from app.models import ProviderKey


def test_provider_key_persists(db_engine):
    from sqlalchemy.orm import sessionmaker
    Session = sessionmaker(bind=db_engine)
    db = Session()
    db.add(ProviderKey(provider="anthropic", encrypted_key="gAAAtoken"))
    db.commit()
    row = db.get(ProviderKey, "anthropic")
    assert row is not None
    assert row.encrypted_key == "gAAAtoken"
    db.close()
```

- [ ] **Step 2: Esegui il test per vederlo fallire**

Run: `cd backend && .venv/bin/python -m pytest tests/test_provider_key_model.py -v`
Expected: FAIL — `ImportError: cannot import name 'ProviderKey'`.

- [ ] **Step 3: Crea il modello**

`backend/app/models/provider_key.py`:
```python
from datetime import datetime

from sqlalchemy import DateTime, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class ProviderKey(Base):
    __tablename__ = "provider_keys"

    provider: Mapped[str] = mapped_column(Text, primary_key=True)
    encrypted_key: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
```

- [ ] **Step 4: Registra il modello**

In `backend/app/models/__init__.py`, aggiungi l'import (dopo `ProjectThemes`) e l'`__all__`:
```python
from app.models.provider_key import ProviderKey
```
e aggiorna `__all__` aggiungendo `"ProviderKey"`:
```python
__all__ = ["Project", "Dataset", "Mention", "MappingTemplate", "IndexConfig", "AiInsight", "ProjectThemes", "ProviderKey"]
```

- [ ] **Step 5: Crea la migrazione Alembic**

`backend/alembic/versions/g7b8c9d0e1f2_provider_keys.py`:
```python
"""provider_keys table

Revision ID: g7b8c9d0e1f2
Revises: f6a7b8c9d0e1
"""
from alembic import op
import sqlalchemy as sa

revision = "g7b8c9d0e1f2"
down_revision = "f6a7b8c9d0e1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "provider_keys",
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("encrypted_key", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.PrimaryKeyConstraint("provider"),
    )


def downgrade() -> None:
    op.drop_table("provider_keys")
```

- [ ] **Step 6: Esegui il test (deve passare)**

Run: `cd backend && .venv/bin/python -m pytest tests/test_provider_key_model.py -v`
Expected: PASS (il modello è su `Base.metadata`, creato dalla fixture `db_engine`).

- [ ] **Step 7: Commit**

```bash
git add backend/app/models/provider_key.py backend/app/models/__init__.py backend/alembic/versions/g7b8c9d0e1f2_provider_keys.py backend/tests/test_provider_key_model.py
git commit -m "feat(models): tabella provider_keys (chiavi LLM cifrate) + migrazione"
```

---

### Task 3: Resolver chiavi + provider Gemini + modelli cheap + `available_models(db)`

**Files:**
- Modify: `backend/app/ai/models.py`, `backend/app/api/output.py`
- Create: `backend/app/security/keys.py`
- Test: `backend/tests/test_keys.py`

**Interfaces:**
- Consumes: `app.security.crypto.decrypt`; `app.models.ProviderKey`; `app.db.SessionLocal`; `PROVIDER_ENV`.
- Produces: `app.security.keys.resolve_api_key(provider: str, db: Session | None = None) -> str | None`; `app.security.keys.configured_providers(db: Session) -> set[str]`; `app.ai.models.available_models(db: Session) -> list[dict]`; `PROVIDER_ENV` con chiave `gemini`.

- [ ] **Step 1: Scrivi i test (falliranno)**

`backend/tests/test_keys.py`:
```python
from sqlalchemy.orm import sessionmaker

from app.ai.models import available_models
from app.models import ProviderKey
from app.security.crypto import encrypt
from app.security.keys import configured_providers, resolve_api_key


def _session(db_engine):
    return sessionmaker(bind=db_engine)()


def test_resolve_prefers_db_over_env(db_engine, monkeypatch):
    db = _session(db_engine)
    db.add(ProviderKey(provider="anthropic", encrypted_key=encrypt("db-key"))); db.commit()
    monkeypatch.setenv("ANTHROPIC_API_KEY", "env-key")
    assert resolve_api_key("anthropic", db) == "db-key"
    db.close()


def test_resolve_falls_back_to_env(db_engine, monkeypatch):
    db = _session(db_engine)
    monkeypatch.setenv("OPENAI_API_KEY", "env-openai")
    assert resolve_api_key("openai", db) == "env-openai"
    db.close()


def test_resolve_unknown_provider_is_none(db_engine):
    db = _session(db_engine)
    assert resolve_api_key("nope", db) is None
    db.close()


def test_configured_providers_union_db_and_env(db_engine, monkeypatch):
    db = _session(db_engine)
    db.add(ProviderKey(provider="gemini", encrypted_key=encrypt("g"))); db.commit()
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "x")
    assert configured_providers(db) == {"gemini", "openai"}
    db.close()


def test_available_models_includes_db_only_provider(db_engine, monkeypatch):
    for env in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "OPENROUTER_API_KEY", "GEMINI_API_KEY"):
        monkeypatch.delenv(env, raising=False)
    db = _session(db_engine)
    db.add(ProviderKey(provider="gemini", encrypted_key=encrypt("g"))); db.commit()
    ids = {m["id"] for m in available_models(db)}
    assert "gemini/gemini-2.5-flash" in ids  # provider gemini configurato solo via DB
    assert all(m["provider"] == "gemini" for m in available_models(db))
    db.close()
```

- [ ] **Step 2: Esegui i test per vederli fallire**

Run: `cd backend && .venv/bin/python -m pytest tests/test_keys.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.security.keys'` / `available_models()` non accetta `db`.

- [ ] **Step 3: Aggiungi Gemini + modelli cheap e cambia `available_models` in `app/ai/models.py`**

Sostituisci l'intero contenuto di `backend/app/ai/models.py`:
```python
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

CURATED_MODELS: list[dict] = [
    {"id": "anthropic/claude-opus-4-8", "label": "Opus 4.8 · risultati migliori", "tier": "top", "provider": "anthropic"},
    {"id": "openai/gpt-4o", "label": "GPT-4o · alta qualità", "tier": "top", "provider": "openai"},
    {"id": "anthropic/claude-sonnet-4-6", "label": "Sonnet 4.6 · bilanciato", "tier": "balanced", "provider": "anthropic"},
    {"id": "anthropic/claude-haiku-4-5-20251001", "label": "Haiku 4.5 · veloce/economico", "tier": "cheap", "provider": "anthropic"},
    {"id": "openai/gpt-4o-mini", "label": "GPT-4o mini · economico", "tier": "cheap", "provider": "openai"},
    {"id": "gemini/gemini-2.5-flash", "label": "Gemini 2.5 Flash · economico/veloce", "tier": "cheap", "provider": "gemini"},
    {"id": "openrouter/deepseek/deepseek-chat", "label": "DeepSeek V3 · ottimo qualità/prezzo", "tier": "cheap", "provider": "openrouter"},
    {"id": "openrouter/meta-llama/llama-3.3-70b-instruct", "label": "Llama 3.3 70B · open, economico", "tier": "cheap", "provider": "openrouter"},
    {"id": "openrouter/deepseek/deepseek-chat:free", "label": "DeepSeek (gratis) · OpenRouter", "tier": "free", "provider": "openrouter"},
]

PROVIDER_ENV = {
    "anthropic": "ANTHROPIC_API_KEY",
    "openai": "OPENAI_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
    "gemini": "GEMINI_API_KEY",
}


def available_models(db: "Session") -> list[dict]:
    # Un modello compare se il suo provider ha una chiave configurata (DB o env).
    # Import lazy per evitare il ciclo models <-> keys.
    from app.security.keys import configured_providers

    provs = configured_providers(db)
    return [m for m in CURATED_MODELS if m["provider"] in provs]
```

- [ ] **Step 4: Crea il resolver `app/security/keys.py`**

`backend/app/security/keys.py`:
```python
from __future__ import annotations

import os

from sqlalchemy.orm import Session

from app.ai.models import PROVIDER_ENV
from app.db import SessionLocal
from app.models import ProviderKey
from app.security.crypto import decrypt


def _db_key(db: Session, provider: str) -> str | None:
    row = db.get(ProviderKey, provider)
    return decrypt(row.encrypted_key) if row else None


def resolve_api_key(provider: str, db: Session | None = None) -> str | None:
    """Chiave per il provider: DB (cifrata) ha precedenza sull'env. None se assente/sconosciuto."""
    if provider not in PROVIDER_ENV:
        return None
    own = db is None
    if own:
        db = SessionLocal()
    try:
        key = _db_key(db, provider)
        if key:
            return key
    finally:
        if own:
            db.close()
    return os.environ.get(PROVIDER_ENV[provider])


def configured_providers(db: Session) -> set[str]:
    """Provider con una chiave disponibile (DB oppure env)."""
    return {
        prov for prov, env in PROVIDER_ENV.items()
        if db.get(ProviderKey, prov) is not None or os.environ.get(env)
    }
```

- [ ] **Step 5: Passa `db` a `available_models` nell'endpoint `GET /ai/models`**

In `backend/app/api/output.py`, l'endpoint dei modelli (riga ~22). Cambia da:
```python
@router.get("/ai/models")
def ai_models() -> dict:
    return {"default": settings.llm_model, "models": available_models()}
```
a:
```python
@router.get("/ai/models")
def ai_models(db: Session = Depends(get_db)) -> dict:
    return {"default": settings.llm_model, "models": available_models(db)}
```
Verifica che `Session`, `Depends`, `get_db` siano già importati in `output.py` (lo sono — usati da `export_xlsx`/`export_pptx`); se mancasse `get_db`/`Session`/`Depends`, aggiungili agli import esistenti.

- [ ] **Step 6: Esegui i test (devono passare)**

Run: `cd backend && .venv/bin/python -m pytest tests/test_keys.py -v`
Expected: PASS (5 test).

- [ ] **Step 7: Esegui la suite intera (no regressioni — `/ai/models` ora richiede `db`)**

Run: `cd backend && .venv/bin/python -m pytest -q`
Expected: tutto verde (eventuali test esistenti su `/ai/models` passano via TestClient con la sessione iniettata).

- [ ] **Step 8: Commit**

```bash
git add backend/app/ai/models.py backend/app/security/keys.py backend/app/api/output.py backend/tests/test_keys.py
git commit -m "feat(ai): resolver chiavi DB>env + provider Gemini + modelli cheap + available_models(db)"
```

---

### Task 4: Iniezione `api_key` in `complete()`

**Files:**
- Modify: `backend/app/ingest/ai/llm.py`
- Test: `backend/tests/test_llm_complete.py`

**Interfaces:**
- Consumes: `app.security.keys.resolve_api_key`; `app.config.settings`; `litellm`.
- Produces: `complete()` invariata nella firma, ma passa `api_key` risolto (DB>env) a `litellm.completion` quando disponibile.

- [ ] **Step 1: Scrivi i test (falliranno)**

`backend/tests/test_llm_complete.py`:
```python
import sys
import types


def _fake_litellm(captured):
    mod = types.ModuleType("litellm")

    def completion(**kwargs):
        captured.update(kwargs)
        return types.SimpleNamespace(
            choices=[types.SimpleNamespace(message=types.SimpleNamespace(content="ok"))]
        )

    mod.completion = completion
    return mod


def test_complete_injects_resolved_api_key(monkeypatch):
    captured: dict = {}
    monkeypatch.setitem(sys.modules, "litellm", _fake_litellm(captured))
    monkeypatch.setattr("app.security.keys.resolve_api_key", lambda provider, db=None: "sk-test")
    from app.ingest.ai.llm import complete

    out = complete([{"role": "user", "content": "hi"}], model="openai/gpt-4o")
    assert out == "ok"
    assert captured["model"] == "openai/gpt-4o"
    assert captured["api_key"] == "sk-test"


def test_complete_omits_api_key_when_unresolved(monkeypatch):
    captured: dict = {}
    monkeypatch.setitem(sys.modules, "litellm", _fake_litellm(captured))
    monkeypatch.setattr("app.security.keys.resolve_api_key", lambda provider, db=None: None)
    from app.ingest.ai.llm import complete

    complete([{"role": "user", "content": "hi"}], model="openai/gpt-4o")
    assert "api_key" not in captured  # litellm userà la sua risoluzione da env
```

- [ ] **Step 2: Esegui i test per vederli fallire**

Run: `cd backend && .venv/bin/python -m pytest tests/test_llm_complete.py -v`
Expected: FAIL — `complete()` non passa ancora `api_key` (KeyError su `captured["api_key"]`).

- [ ] **Step 3: Implementa l'iniezione in `complete()`**

Sostituisci l'intero contenuto di `backend/app/ingest/ai/llm.py`:
```python
from __future__ import annotations

from app.config import settings


def complete(messages: list[dict], *, model: str | None = None, response_format=None, timeout: float = 30.0) -> str:
    import litellm  # import lazy: i test non importano la rete

    from app.security.keys import resolve_api_key  # lazy: evita accoppiamento all'avvio

    chosen = model or settings.llm_model
    api_key = resolve_api_key(chosen.split("/")[0])
    extra = {"api_key": api_key} if api_key else {}
    response = litellm.completion(
        model=chosen,
        messages=messages,
        response_format=response_format,
        timeout=timeout,
        **extra,
    )
    return response.choices[0].message.content or ""
```

- [ ] **Step 4: Esegui i test (devono passare)**

Run: `cd backend && .venv/bin/python -m pytest tests/test_llm_complete.py -v`
Expected: PASS (2 test).

- [ ] **Step 5: Commit**

```bash
git add backend/app/ingest/ai/llm.py backend/tests/test_llm_complete.py
git commit -m "feat(ai): complete() inietta api_key risolto (DB>env) a litellm"
```

---

### Task 5: Router `/settings/llm-keys` (list/set/delete/test)

**Files:**
- Create: `backend/app/api/settings.py`
- Modify: `backend/app/main.py`
- Test: `backend/tests/test_settings_api.py`

**Interfaces:**
- Consumes: `app.db.get_db`; `app.ai.models.PROVIDER_ENV`; `app.security.crypto.encrypt`/`decrypt`; `app.security.keys.resolve_api_key`; `app.ingest.ai.llm.complete`; `app.models.ProviderKey`.
- Produces: router con `GET /settings/llm-keys`, `PUT /settings/llm-keys/{provider}`, `DELETE /settings/llm-keys/{provider}`, `POST /settings/llm-keys/{provider}/test`.

- [ ] **Step 1: Scrivi i test (falliranno)**

`backend/tests/test_settings_api.py`:
```python
from app.models import ProviderKey


def test_list_keys_unconfigured(client, monkeypatch):
    for env in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "OPENROUTER_API_KEY", "GEMINI_API_KEY"):
        monkeypatch.delenv(env, raising=False)
    r = client.get("/settings/llm-keys")
    assert r.status_code == 200
    body = r.json()
    provs = {x["provider"] for x in body}
    assert provs == {"anthropic", "openai", "openrouter", "gemini"}
    assert all(x["configured"] is False and x["source"] is None and x["hint"] is None for x in body)


def test_set_key_stores_encrypted_and_masks(client, db_engine):
    r = client.put("/settings/llm-keys/anthropic", json={"key": "sk-ant-SECRET7890"})
    assert r.status_code == 200
    st = r.json()
    assert st["configured"] is True and st["source"] == "db"
    assert st["hint"] == "…7890" and "SECRET" not in (st["hint"] or "")
    # la riga DB non contiene il plaintext
    from sqlalchemy.orm import sessionmaker
    db = sessionmaker(bind=db_engine)()
    row = db.get(ProviderKey, "anthropic")
    assert row is not None and "SECRET" not in row.encrypted_key
    db.close()


def test_set_key_rejects_empty(client):
    r = client.put("/settings/llm-keys/anthropic", json={"key": "  "})
    assert r.status_code == 422


def test_set_key_rejects_unknown_provider(client):
    r = client.put("/settings/llm-keys/nope", json={"key": "x"})
    assert r.status_code == 422


def test_delete_key(client):
    client.put("/settings/llm-keys/openai", json={"key": "sk-openai-1234"})
    r = client.delete("/settings/llm-keys/openai")
    assert r.status_code == 204
    r2 = client.delete("/settings/llm-keys/openai")
    assert r2.status_code == 404


def test_test_endpoint_without_key_is_422(client, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    r = client.post("/settings/llm-keys/gemini/test")
    assert r.status_code == 422


def test_test_endpoint_ok_with_mocked_complete(client, monkeypatch):
    client.put("/settings/llm-keys/gemini", json={"key": "g-key-1234"})
    monkeypatch.setattr("app.api.settings.complete", lambda *a, **k: "pong")
    r = client.post("/settings/llm-keys/gemini/test")
    assert r.status_code == 200 and r.json() == {"ok": True}


def test_test_endpoint_reports_error(client, monkeypatch):
    client.put("/settings/llm-keys/gemini", json={"key": "g-key-1234"})
    def boom(*a, **k):
        raise RuntimeError("401 unauthorized")
    monkeypatch.setattr("app.api.settings.complete", boom)
    r = client.post("/settings/llm-keys/gemini/test")
    assert r.status_code == 200
    assert r.json()["ok"] is False and "unauthorized" in r.json()["error"]
```

- [ ] **Step 2: Esegui i test per vederli fallire**

Run: `cd backend && .venv/bin/python -m pytest tests/test_settings_api.py -v`
Expected: FAIL (404 / no route).

- [ ] **Step 3: Crea il router `app/api/settings.py`**

`backend/app/api/settings.py`:
```python
import os

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.ai.models import PROVIDER_ENV
from app.db import get_db
from app.ingest.ai.llm import complete
from app.models import ProviderKey
from app.security.crypto import decrypt, encrypt
from app.security.keys import resolve_api_key

router = APIRouter(prefix="/settings", tags=["settings"])

_LABEL = {
    "anthropic": "Anthropic (Claude)",
    "openai": "OpenAI",
    "openrouter": "OpenRouter",
    "gemini": "Google Gemini",
}
_TEST_MODEL = {
    "anthropic": "anthropic/claude-haiku-4-5-20251001",
    "openai": "openai/gpt-4o-mini",
    "openrouter": "openrouter/deepseek/deepseek-chat:free",
    "gemini": "gemini/gemini-2.5-flash",
}


class KeyIn(BaseModel):
    key: str


def _require_known(provider: str) -> None:
    if provider not in PROVIDER_ENV:
        raise HTTPException(status_code=422, detail=f"Provider sconosciuto: {provider}")


def _status(db: Session, provider: str) -> dict:
    row = db.get(ProviderKey, provider)
    if row is not None:
        value, source = decrypt(row.encrypted_key), "db"
        updated = row.updated_at.isoformat() if row.updated_at else None
    elif os.environ.get(PROVIDER_ENV[provider]):
        value, source, updated = os.environ[PROVIDER_ENV[provider]], "env", None
    else:
        value, source, updated = None, None, None
    return {
        "provider": provider,
        "label": _LABEL[provider],
        "configured": value is not None,
        "source": source,
        "hint": ("…" + value[-4:]) if value else None,
        "updated_at": updated,
    }


@router.get("/llm-keys")
def list_llm_keys(db: Session = Depends(get_db)) -> list[dict]:
    return [_status(db, p) for p in PROVIDER_ENV]


@router.put("/llm-keys/{provider}")
def set_llm_key(provider: str, body: KeyIn, db: Session = Depends(get_db)) -> dict:
    _require_known(provider)
    key = body.key.strip()
    if not key:
        raise HTTPException(status_code=422, detail="Chiave vuota.")
    row = db.get(ProviderKey, provider)
    if row is not None:
        row.encrypted_key = encrypt(key)
    else:
        db.add(ProviderKey(provider=provider, encrypted_key=encrypt(key)))
    db.commit()
    return _status(db, provider)


@router.delete("/llm-keys/{provider}", status_code=204)
def delete_llm_key(provider: str, db: Session = Depends(get_db)) -> None:
    _require_known(provider)
    row = db.get(ProviderKey, provider)
    if row is None:
        raise HTTPException(status_code=404, detail="Nessuna chiave in-app per questo provider.")
    db.delete(row)
    db.commit()


@router.post("/llm-keys/{provider}/test")
def test_llm_key(provider: str, db: Session = Depends(get_db)) -> dict:
    _require_known(provider)
    if resolve_api_key(provider, db) is None:
        raise HTTPException(status_code=422, detail="Nessuna chiave configurata per questo provider.")
    try:
        complete([{"role": "user", "content": "ping"}], model=_TEST_MODEL[provider], timeout=15.0)
        return {"ok": True}
    except Exception as exc:  # noqa: BLE001 — riportiamo l'errore in modo leggibile
        return {"ok": False, "error": str(exc)[:200]}
```

- [ ] **Step 4: Registra il router in `main.py` (con alias per evitare il clash con `config.settings`)**

In `backend/app/main.py`, dopo la riga `from app.api import projects, ingest, mentions, schema, analytics, output, themes, ask`, aggiungi:
```python
from app.api import settings as settings_routes
```
e dopo `app.include_router(ask.router)` aggiungi:
```python
app.include_router(settings_routes.router)
```
(NB: NON toccare `from app.config import settings` — l'alias `settings_routes` evita la collisione di nome.)

- [ ] **Step 5: Esegui i test (devono passare)**

Run: `cd backend && .venv/bin/python -m pytest tests/test_settings_api.py -v`
Expected: PASS (8 test).

- [ ] **Step 6: Esegui la suite intera**

Run: `cd backend && .venv/bin/python -m pytest -q`
Expected: tutto verde.

- [ ] **Step 7: Commit**

```bash
git add backend/app/api/settings.py backend/app/main.py backend/tests/test_settings_api.py
git commit -m "feat(api): router /settings/llm-keys (list/set/delete/test) chiavi LLM in-app"
```

---

### Task 6: Frontend — API + sezione Impostazioni

**Files:**
- Modify: `frontend/src/api.ts` (+ `frontend/src/api.test.ts`), `frontend/src/components/layout/Sidebar.tsx`, `frontend/src/App.tsx`
- Create: `frontend/src/components/settings/SettingsPanel.tsx`, `frontend/src/components/settings/ProviderKeyRow.tsx`

**Interfaces:**
- Consumes: `Button`/`Card`/`Input`/`Badge` (esistenti); lucide `Settings`.
- Produces: `listLlmKeys()`, `setLlmKey(provider, key)`, `deleteLlmKey(provider)`, `testLlmKey(provider)`; tipo `LlmKeyStatus`; `Section` esteso con `"settings"`.

- [ ] **Step 1: Scrivi i test API (falliranno)**

Appendi a `frontend/src/api.test.ts`:
```typescript
import { listLlmKeys, setLlmKey, deleteLlmKey, testLlmKey } from "./api";

test("listLlmKeys GETs the settings endpoint", async () => {
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify([]), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  await listLlmKeys();
  expect(spy).toHaveBeenCalledWith("/api/settings/llm-keys");
});

test("setLlmKey PUTs the key", async () => {
  const fake = { provider: "anthropic", label: "Anthropic (Claude)", configured: true, source: "db", hint: "…7890", updated_at: null };
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(fake), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  const st = await setLlmKey("anthropic", "sk-ant-1234567890");
  expect(st.configured).toBe(true);
  expect(spy).toHaveBeenCalledWith("/api/settings/llm-keys/anthropic", expect.objectContaining({ method: "PUT" }));
});

test("deleteLlmKey DELETEs", async () => {
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(null, { status: 204 }));
  await deleteLlmKey("openai");
  expect(spy).toHaveBeenCalledWith("/api/settings/llm-keys/openai", expect.objectContaining({ method: "DELETE" }));
});

test("testLlmKey POSTs to the test endpoint", async () => {
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify({ ok: true }), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  const out = await testLlmKey("gemini");
  expect(out.ok).toBe(true);
  expect(spy).toHaveBeenCalledWith("/api/settings/llm-keys/gemini/test", expect.objectContaining({ method: "POST" }));
});
```

- [ ] **Step 2: Esegui i test per vederli fallire**

Run: `cd frontend && npx vitest run src/api.test.ts`
Expected: FAIL — TS: `listLlmKeys`/`setLlmKey`/`deleteLlmKey`/`testLlmKey` non esistono.

- [ ] **Step 3: Aggiungi tipo + funzioni in `api.ts`**

In coda a `frontend/src/api.ts`:
```typescript
export interface LlmKeyStatus {
  provider: string;
  label: string;
  configured: boolean;
  source: "db" | "env" | null;
  hint: string | null;
  updated_at: string | null;
}

export async function listLlmKeys(): Promise<LlmKeyStatus[]> {
  const r = await fetch(`${BASE}/settings/llm-keys`);
  if (!r.ok) throw new Error(`listLlmKeys failed: ${r.status}`);
  return r.json();
}

export async function setLlmKey(provider: string, key: string): Promise<LlmKeyStatus> {
  const r = await fetch(`${BASE}/settings/llm-keys/${provider}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ key }),
  });
  if (!r.ok) throw new Error(`setLlmKey failed: ${r.status}`);
  return r.json();
}

export async function deleteLlmKey(provider: string): Promise<void> {
  const r = await fetch(`${BASE}/settings/llm-keys/${provider}`, { method: "DELETE" });
  if (!r.ok) throw new Error(`deleteLlmKey failed: ${r.status}`);
}

export async function testLlmKey(provider: string): Promise<{ ok: boolean; error?: string }> {
  const r = await fetch(`${BASE}/settings/llm-keys/${provider}/test`, { method: "POST" });
  if (!r.ok) throw new Error(`testLlmKey failed: ${r.status}`);
  return r.json();
}
```

- [ ] **Step 4: Esegui i test API (devono passare)**

Run: `cd frontend && npx vitest run src/api.test.ts`
Expected: PASS.

- [ ] **Step 5: Crea `ProviderKeyRow`**

`frontend/src/components/settings/ProviderKeyRow.tsx`:
```tsx
import { useState } from "react";
import { LlmKeyStatus, deleteLlmKey, setLlmKey, testLlmKey } from "@/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

export function ProviderKeyRow({ status, onChanged }: { status: LlmKeyStatus; onChanged: () => void }) {
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState(false);
  const [test, setTest] = useState<{ ok: boolean; error?: string } | null>(null);

  async function save() {
    if (!value.trim()) return;
    setBusy(true);
    try { await setLlmKey(status.provider, value.trim()); setValue(""); setTest(null); onChanged(); }
    finally { setBusy(false); }
  }
  async function remove() {
    setBusy(true);
    try { await deleteLlmKey(status.provider); setTest(null); onChanged(); }
    finally { setBusy(false); }
  }
  async function check() {
    setBusy(true);
    try { setTest(await testLlmKey(status.provider)); }
    finally { setBusy(false); }
  }

  return (
    <div className="rounded-lg border border-border p-4">
      <div className="flex items-center justify-between">
        <div className="font-medium">{status.label}</div>
        <div className="text-xs">
          {status.configured ? (
            <span className="text-emerald-600">
              ✓ configurato{status.source === "env" ? " · da .env" : " · in-app"}{status.hint ? ` (${status.hint})` : ""}
            </span>
          ) : (
            <span className="text-muted-foreground">non configurato</span>
          )}
        </div>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <Input
          type="password"
          placeholder="incolla la chiave API"
          className="max-w-xs"
          value={value}
          onChange={(e) => setValue(e.target.value)}
        />
        <Button onClick={save} disabled={busy || !value.trim()}>Salva</Button>
        <Button variant="outline" onClick={check} disabled={busy || !status.configured}>Testa</Button>
        {status.source === "db" && (
          <Button variant="outline" onClick={remove} disabled={busy}>Rimuovi</Button>
        )}
      </div>
      {test && (
        <p className={`mt-2 text-xs ${test.ok ? "text-emerald-600" : "text-red-600"}`}>
          {test.ok ? "✓ Chiave valida" : `✗ ${test.error ?? "Test fallito"}`}
        </p>
      )}
    </div>
  );
}
```

- [ ] **Step 6: Crea `SettingsPanel`**

`frontend/src/components/settings/SettingsPanel.tsx`:
```tsx
import { useEffect, useState } from "react";
import { LlmKeyStatus, listLlmKeys } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ProviderKeyRow } from "./ProviderKeyRow";

export function SettingsPanel() {
  const [keys, setKeys] = useState<LlmKeyStatus[]>([]);
  const [reload, setReload] = useState(0);
  useEffect(() => { listLlmKeys().then(setKeys).catch(() => setKeys([])); }, [reload]);

  return (
    <Card>
      <CardHeader>
        <CardTitle>Chiavi LLM</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        <p className="text-sm text-muted-foreground">
          Le chiavi sono cifrate e valgono per tutta l'app. Una chiave salvata qui ha precedenza su quella in <code>.env</code>.
        </p>
        {keys.map((k) => (
          <ProviderKeyRow key={k.provider} status={k} onChanged={() => setReload((n) => n + 1)} />
        ))}
      </CardContent>
    </Card>
  );
}
```
(`Card`/`CardHeader`/`CardTitle`/`CardContent` sono gli stessi named export usati da `ExportPanel.tsx` — import e struttura identici.)

- [ ] **Step 7: Aggiungi la voce "Impostazioni" alla Sidebar (sempre abilitata)**

In `frontend/src/components/layout/Sidebar.tsx`:
1. Estendi il tipo: `export type Section = "dati" | "dashboard" | "temi" | "ask" | "report" | "settings";`
2. Aggiungi `Settings` all'import lucide: `import { BarChart3, Database, FileText, MessageCircleQuestion, Settings, Tags } from "lucide-react";`
3. Dopo il `<nav>...</nav>` (e prima del `<div className="mt-auto ...">`), inserisci un bottone separato **sempre abilitato**:
```tsx
      <button
        onClick={() => onSection("settings")}
        className={cn(
          "mt-auto flex items-center gap-2.5 rounded-md px-3 py-2 text-sm transition-colors",
          section === "settings"
            ? "bg-accent font-medium text-accent-foreground"
            : "text-muted-foreground hover:bg-muted hover:text-foreground",
        )}
      >
        <Settings className="h-4 w-4" /> Impostazioni
      </button>
```
e rimuovi `mt-auto` dal `<div>` finale "Research.Insight · interno" (ora il bottone Impostazioni porta il `mt-auto`), così:
```tsx
      <div className="px-2 text-[10px] text-muted-foreground">Research.Insight · interno</div>
```

- [ ] **Step 8: Renderizza Impostazioni in `App.tsx` (anche senza progetto)**

In `frontend/src/App.tsx`:
1. Import: `import { SettingsPanel } from "@/components/settings/SettingsPanel";`
2. Estendi `TITLES`: `const TITLES: Record<Section, string> = { dati: "Dati", dashboard: "Dashboard", temi: "Temi", ask: "Chiedi ai dati", report: "Report", settings: "Impostazioni" };`
3. Titolo Topbar: mostra il titolo Impostazioni anche senza progetto. Cambia:
```tsx
      <Topbar title={projectId === null ? "Research.Insight" : TITLES[section]} />
```
in:
```tsx
      <Topbar title={section === "settings" ? "Impostazioni" : projectId === null ? "Research.Insight" : TITLES[section]} />
```
4. Render: il blocco Impostazioni precede la guardia `projectId === null`. Cambia l'inizio della catena ternaria dentro `<div className="flex-1 overflow-y-auto p-6">` da:
```tsx
        {projectId === null ? (
```
in:
```tsx
        {section === "settings" ? (
          <SettingsPanel />
        ) : projectId === null ? (
```
(il resto della catena resta invariato.)

- [ ] **Step 9: Esegui test + build**

Run: `cd frontend && npx vitest run && npm run build`
Expected: test PASS (inclusi i 4 nuovi); build pulita (tsc strict).

- [ ] **Step 10: Commit**

```bash
git add frontend/src/api.ts frontend/src/api.test.ts frontend/src/components/settings/ frontend/src/components/layout/Sidebar.tsx frontend/src/App.tsx
git commit -m "feat(settings): sezione Impostazioni con gestione chiavi LLM (salva/testa/rimuovi)"
```

---

### Task 7 (verifica): full-suite + build

**Files:** nessuno.

- [ ] **Step 1: Backend full suite** — Run: `cd backend && .venv/bin/python -m pytest -q` → all green.
- [ ] **Step 2: Frontend tests + build** — Run: `cd frontend && npm test && npm run build` → all pass; build pulita.

---

### Task 8 (verifica e2e, manuale)

**Files:** nessuno.

- [ ] **Step 1: Ricostruisci il backend di verifica** (deve includere `cryptography` e applicare la migrazione `provider_keys`). NB porte: in questa sessione `8001`/`5433` possono essere occupate da un'altra app — se serve, usa porte alternative isolate (override compose nello scratchpad con `backend 8002` / `db 5434`) + dev frontend dedicato. Esegui inoltre `alembic upgrade head` nel container backend (o verifica che l'avvio lo faccia) per creare la tabella.
- [ ] **Step 2: API** — `curl -s -X PUT -H 'Content-Type: application/json' -d '{"key":"sk-test-0000"}' http://localhost:8002/settings/llm-keys/gemini` → 200 con `configured:true, source:"db", hint:"…0000"`; `curl -s http://localhost:8002/settings/llm-keys` mostra `gemini` configurato; `curl -s http://localhost:8002/ai/models` ora include i modelli `gemini`. Con una chiave **reale**, `POST .../gemini/test` → `{ok:true}`; con chiave finta → `{ok:false, error:...}` leggibile.
- [ ] **Step 3: Browser** (frontend) → **Impostazioni** (senza selezionare progetto) → salvo una chiave per un provider → diventa "✓ configurato · in-app (…cifre)"; **Testa** mostra ✓/✗; nel tab Report → selettore Insight ora elenca i modelli del provider configurato. Screenshot della sezione Impostazioni.

---

## Self-Review (compilata)

**Spec coverage:**
- §2 cifratura Fernet + master key (env/.app_key) + dep `cryptography` → Task 1. ✓
- §3 tabella `provider_keys` + migrazione → Task 2. ✓
- §4.1 `resolve_api_key` (DB>env) + `configured_providers` + iniezione in `complete()` → Task 3 (resolver) + Task 4 (complete). ✓
- §4.2 endpoint list/set/delete/test (mai chiave in chiaro; 422/404) → Task 5. ✓
- §4.3 `available_models(db)` (DB∪env) + Gemini in `PROVIDER_ENV` + modelli cheap → Task 3. ✓
- §4.4 qualità: solo modelli capaci nella lista curata; free solo per il ping `_TEST_MODEL`; default Sonnet invariato → Task 3 (curatela) + Task 5 (`_TEST_MODEL`). ✓
- §5 frontend: api.ts (4 fn) + sezione Impostazioni globale (senza progetto) + ProviderKeyRow → Task 6. ✓
- §6 testing (crypto/keys/endpoint/available_models/complete + api.test + e2e) → Task 1-6 + Task 7/8. ✓

**Placeholder scan:** nessun TBD/TODO; codice completo in ogni step. ✓

**Type consistency:** `resolve_api_key(provider, db=None)` (Task 3) usato in Task 4/5; `configured_providers(db)` (Task 3) usato da `available_models(db)` (Task 3) e nessun ciclo (import lazy in `available_models`); `PROVIDER_ENV` con `gemini` (Task 3) usato in keys/settings; `_status`/`KeyIn` interni a Task 5; `LlmKeyStatus` (Task 6) ↔ payload `_status` di Task 5 (provider/label/configured/source/hint/updated_at); `Section` esteso con `"settings"` (Task 6) usato in Sidebar/App. ✓

**Note import/naming:** `app/api/settings.py` importato in `main.py` come `settings_routes` per non collidere con `from app.config import settings`. `complete` importato in `app/api/settings.py` come simbolo modulo (monkeypatchabile in test via `app.api.settings.complete`). `available_models` ora richiede `db`: unica call-site è `GET /ai/models` (Task 3, aggiornata).
