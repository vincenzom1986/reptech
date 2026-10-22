# Brandwatch API Connector — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Collegare direttamente l'API Brandwatch a Research.Insight per fare pull manuale on-demand e sync automatico periodico, eliminando il bisogno di esportare file manualmente.

**Architecture:** Approccio A — connettore leggero nel flusso ingest esistente. Il BW Client produce un iteratore di dizionari normalizzati; il percorso normalize→dedup→bulk insert rimane invariato. Un thread daemon (stesso pattern del cache warmer) gestisce il sync automatico.

**Tech Stack:** Python/FastAPI backend; `httpx>=0.27` (già presente); SQLAlchemy 2.0 Mapped[]; Fernet encryption da `app/security/crypto.py`; React/TypeScript frontend.

**Spec:** `docs/superpowers/specs/2026-10-22-brandwatch-connector-design.md`

## Global Constraints

- `httpx>=0.27` già in `requirements.txt` — zero nuove dipendenze backend
- Encryption: solo `app/security/crypto.py` `encrypt()`/`decrypt()` — mai token in chiaro in DB o log
- Mapped[] style per tutti i nuovi modelli SQLAlchemy (come `User`, `ProviderKey`)
- `DateTime(timezone=True)` per tutti i campi datetime nei nuovi modelli
- Nessuna chiamata LLM — la mappatura BW→FIELD_TYPES è hardcoded
- `_INSERT_BATCH = 1000` (stesso valore di `api/ingest.py`) per il bulk insert
- Il GET token non restituisce mai il valore cifrato, solo `{"has_token": true/false}`
- Thread daemon BW sync: stesso pattern di `metrics/warmer.py` (daemon=True, try/except per progetto, log+skip su errore)
- Frontend: nessun component-test (no jsdom); smoke visivo + vitest build

## Review Focus

- **Token rimosso mentre sync è attivo:** il daemon deve leggere il token a ogni ciclo (non cache), se assente → log warning + skip il progetto senza crash
- **Date mancanti o malformate nel pull manuale:** 422 prima di aprire connessione HTTP verso BW
- **BW API restituisce errori (401 / 429 / 5xx):** raise HTTP 502 con messaggio che non espone il token; retry rimandato a future ondate
- **Dedup cross-pull stesso periodo:** lo stesso `resourceId` BW può arrivare due volte se i range si sovrappongono; il dedup esistente (hash author_handle+text) cattura questo, ma verificarlo in test
- **bw_sync in IndexConfig con user_id di un utente eliminato:** il daemon deve gestire il caso `user_id` non trovato in DB senza crash (log + skip)

---

### Task 1: Modello DB `UserBrandwatchToken` + migrazione

**Files:**
- Create: `backend/app/models/user_brandwatch_token.py`
- Modify: `backend/app/models/__init__.py`
- Create: `backend/alembic/versions/p6f7a8b9c0d1_add_user_brandwatch_token.py`
- Test: `backend/tests/test_bw_token.py`

**Interfaces:**
- Produces: `UserBrandwatchToken` con campi `user_id` (PK FK→users.id CASCADE), `encrypted_token: Mapped[str]`, `created_at: Mapped[datetime]`, `updated_at: Mapped[datetime]`

- [ ] **Step 1: Scrivi il test che fallisce**

```python
# tests/test_bw_token.py
from app.models.user_brandwatch_token import UserBrandwatchToken
from app.security.crypto import encrypt, decrypt

def test_token_roundtrip(db, user):
    plain = "my-bw-token-abc123"
    row = UserBrandwatchToken(user_id=user.id, encrypted_token=encrypt(plain))
    db.add(row); db.commit(); db.refresh(row)
    assert decrypt(row.encrypted_token) == plain

def test_token_cascade_delete(db, user):
    db.add(UserBrandwatchToken(user_id=user.id, encrypted_token=encrypt("x")))
    db.commit()
    db.delete(user); db.commit()
    assert db.query(UserBrandwatchToken).filter_by(user_id=user.id).first() is None
```

- [ ] **Step 2: Esegui per verificare che fallisce**

```bash
cd backend && python -m pytest tests/test_bw_token.py -v 2>&1 | head -20
```
Expected: ImportError — modello non esiste ancora.

- [ ] **Step 3: Crea `app/models/user_brandwatch_token.py`**

Modello con `Mapped[]` stile (come `user.py`). Campi: `user_id` PK FK `"users.id"` ondelete="CASCADE", `encrypted_token: Mapped[str]` Text, `created_at` e `updated_at` `DateTime(timezone=True)` con `server_default=func.now()` e `onupdate=func.now()`.

- [ ] **Step 4: Aggiungi import in `app/models/__init__.py`**

```python
from app.models.user_brandwatch_token import UserBrandwatchToken
```

- [ ] **Step 5: Crea la migrazione Alembic**

`p6f7a8b9c0d1_add_user_brandwatch_token.py` con `down_revision = "o5e6f7a8b9c0"`. Tabella `user_brandwatch_tokens` con colonne `user_id` INTEGER PK FK CASCADE, `encrypted_token` TEXT NOT NULL, `created_at` TIMESTAMP WITH TIME ZONE, `updated_at` TIMESTAMP WITH TIME ZONE.

- [ ] **Step 6: Esegui migrazione e test**

```bash
cd backend && alembic upgrade head
python -m pytest tests/test_bw_token.py -v
```
Expected: 2 PASS.

- [ ] **Step 7: Commit**

```bash
git add backend/app/models/user_brandwatch_token.py backend/app/models/__init__.py backend/alembic/versions/p6f7a8b9c0d1_add_user_brandwatch_token.py backend/tests/test_bw_token.py
git commit -m "feat(bw): add UserBrandwatchToken model and migration

Co-Authored-By: Claude Sonnet 4.6 <noreply@anthropic.com>"
```

---

### Task 2: BW Client + normalizzazione campi

**Files:**
- Create: `backend/app/ingest/sources/__init__.py` (vuoto)
- Create: `backend/app/ingest/sources/brandwatch.py`
- Test: `backend/tests/test_bw_client.py`

**Interfaces:**
- Produces:
  - `BrandwatchClient(token: str)` con metodi `list_projects() -> list[dict]`, `list_queries(bw_project_id: int) -> list[dict]`, `fetch_mentions(bw_project_id, query_id, start_date, end_date) -> Iterator[dict]`
  - `normalize_bw_mention(raw: dict) -> dict` — converte un record BW nei campi canonici FIELD_TYPES; ritorna un dict con `raw=raw` e tutti i campi mappati (None se assente)
  - `FakeBrandwatchClient` per i test

- [ ] **Step 1: Scrivi i test che falliscono**

```python
# tests/test_bw_client.py
import pytest
from unittest.mock import patch, MagicMock
from app.ingest.sources.brandwatch import BrandwatchClient, normalize_bw_mention

def test_normalize_full():
    raw = {
        "snippet": "Hello world", "date": "2026-01-15T10:00:00.000+0000",
        "pageTypeName": "Twitter", "author": "user123", "fullname": "User Name",
        "twitterFollowers": 5000, "sentiment": "positive", "domain": "twitter.com",
        "country": "IT", "gender": "male", "impressions": 12000,
        "url": "https://twitter.com/user123/1", "language": "it",
        "resourceId": "bw-res-42",
    }
    result = normalize_bw_mention(raw)
    assert result["text"] == "Hello world"
    assert result["channel"] == "Twitter"
    assert result["author_handle"] == "user123"
    assert result["sentiment"] == pytest.approx(0.5)
    assert result["reach"] == 12000
    assert result["raw"]["resourceId"] == "bw-res-42"

def test_normalize_sentiment_mapping():
    assert normalize_bw_mention({"sentiment": "negative"})["sentiment"] == pytest.approx(-0.5)
    assert normalize_bw_mention({"sentiment": "neutral"})["sentiment"] == pytest.approx(0.0)
    assert normalize_bw_mention({})["sentiment"] is None

def test_normalize_text_fallback():
    # snippet vuoto → fallback su title
    r = normalize_bw_mention({"snippet": "", "title": "Fallback title"})
    assert r["text"] == "Fallback title"

def test_fetch_mentions_pagination(httpx_mock):
    # Simula 2 pagine: prima con nextCursor, seconda senza
    httpx_mock.add_response(json={
        "results": [{"resourceId": "1", "snippet": "A"}],
        "nextCursor": "abc",
    })
    httpx_mock.add_response(json={
        "results": [{"resourceId": "2", "snippet": "B"}],
    })
    client = BrandwatchClient("fake-token")
    from datetime import date
    mentions = list(client.fetch_mentions(123, 456, date(2026,1,1), date(2026,1,31)))
    assert len(mentions) == 2
    assert mentions[0]["resourceId"] == "1"
```

- [ ] **Step 2: Esegui per verificare che falliscono**

```bash
cd backend && python -m pytest tests/test_bw_client.py -v 2>&1 | head -20
```

- [ ] **Step 3: Crea `app/ingest/sources/__init__.py`** (file vuoto)

- [ ] **Step 4: Crea `app/ingest/sources/brandwatch.py`**

Contenuto:
- `BASE_URL = "https://api.brandwatch.com"`
- `_SENTIMENT_MAP = {"positive": 0.5, "negative": -0.5, "neutral": 0.0}`
- `normalize_bw_mention(raw: dict) -> dict`: mappa i campi BW secondo la tabella della spec (snippet→text con fallback title, date→published_at come stringa ISO, pageTypeName→channel, author→author_handle, fullname→author_name, twitterFollowers→author_followers, sentiment→float via `_SENTIMENT_MAP`, domain, country, gender, impressions→reach, url, language); setta `raw = raw`; None per campi mancanti
- `BrandwatchClient.__init__(token)`: httpx.Client con `Authorization: Bearer {token}` header
- `BrandwatchClient.list_projects()`: GET `{BASE_URL}/projects` → lista `[{id, name}]`
- `BrandwatchClient.list_queries(bw_project_id)`: GET `{BASE_URL}/projects/{bw_project_id}/data/queries` → lista `[{id, name}]`
- `BrandwatchClient.fetch_mentions(bw_project_id, query_id, start_date, end_date)`: GET paginato con `pageSize=5000`, `startDate`/`endDate` ISO, `cursor` dal campo `nextCursor` della risposta; yield ogni mention di `results`; 4xx/5xx → raise `httpx.HTTPStatusError`
- `FakeBrandwatchClient`: stessa interfaccia, costruito con `mentions: list[dict]`; `fetch_mentions` yield tutto; `list_projects`/`list_queries` ritornano liste costanti

- [ ] **Step 5: Esegui test**

```bash
cd backend && python -m pytest tests/test_bw_client.py -v
```
Expected: 4 PASS (richiede `pytest-httpx`; se non presente aggiungere a `requirements.txt`)

- [ ] **Step 6: Commit**

```bash
git add backend/app/ingest/sources/ backend/tests/test_bw_client.py
git commit -m "feat(bw): BrandwatchClient + normalize_bw_mention

Co-Authored-By: Claude Sonnet 4.6 <noreply@anthropic.com>"
```

---

### Task 3: Endpoint credenziali token + endpoint pull manuale

**Files:**
- Create: `backend/app/api/brandwatch.py`
- Modify: `backend/app/main.py`
- Test: `backend/tests/test_bw_pull.py` (include test token CRUD + test pull)

**Interfaces:**
- Consumes: `UserBrandwatchToken` (Task 1), `BrandwatchClient` + `normalize_bw_mention` + `FakeBrandwatchClient` (Task 2), `encrypt`/`decrypt` da `app/security/crypto`, `get_current_user`/`AuthCtx` da `app/api/deps`, `_require_project` da `app/api/analytics`
- Produces:
  - `PUT /me/brandwatch-token` body `{"token": str}` → 200
  - `GET /me/brandwatch-token` → `{"has_token": bool, "created_at": str|None}`
  - `DELETE /me/brandwatch-token` → 204
  - `GET /sources/brandwatch/projects` → lista `[{id, name}]`
  - `GET /sources/brandwatch/projects/{bw_project_id}/queries` → lista `[{id, name}]`
  - `POST /projects/{id}/sources/brandwatch/pull` body `{bw_project_id, bw_query_id, start_date, end_date}` → 202 `{total, inserted, skipped}`

- [ ] **Step 1: Scrivi i test che falliscono**

```python
# tests/test_bw_pull.py
# (usa il fixture `client` con utente autenticato)

def test_token_put_get_delete(client, db):
    r = client.put("/me/brandwatch-token", json={"token": "mytoken123"})
    assert r.status_code == 200
    r = client.get("/me/brandwatch-token")
    assert r.json()["has_token"] is True
    assert "mytoken123" not in str(r.json())  # il valore non deve trapelare
    r = client.delete("/me/brandwatch-token")
    assert r.status_code == 204
    assert client.get("/me/brandwatch-token").json()["has_token"] is False

def test_pull_no_token_returns_401(client, project):
    r = client.post(f"/projects/{project.id}/sources/brandwatch/pull", json={
        "bw_project_id": 1, "bw_query_id": 2,
        "start_date": "2026-01-01", "end_date": "2026-01-31"
    })
    assert r.status_code == 401

def test_pull_inserts_mentions(client, db, project, monkeypatch):
    # Prima salva un token
    client.put("/me/brandwatch-token", json={"token": "tok"})
    # Patcha il client BW con il Fake
    from app.ingest.sources.brandwatch import FakeBrandwatchClient
    fake_mentions = [
        {"resourceId": "1", "snippet": "Test mention", "pageTypeName": "Twitter",
         "author": "user1", "sentiment": "positive", "date": "2026-01-15T10:00:00.000+0000"}
    ]
    monkeypatch.setattr("app.api.brandwatch.BrandwatchClient",
                        lambda token: FakeBrandwatchClient(fake_mentions))
    r = client.post(f"/projects/{project.id}/sources/brandwatch/pull", json={
        "bw_project_id": 1, "bw_query_id": 2,
        "start_date": "2026-01-01", "end_date": "2026-01-31"
    })
    assert r.status_code == 202
    assert r.json()["inserted"] == 1
    assert r.json()["skipped"] == 0

def test_pull_dedup_cross_pull(client, db, project, monkeypatch):
    client.put("/me/brandwatch-token", json={"token": "tok"})
    from app.ingest.sources.brandwatch import FakeBrandwatchClient
    mention = {"resourceId": "1", "snippet": "Duplicate mention", "author": "u1",
               "pageTypeName": "Twitter", "date": "2026-01-15T10:00:00.000+0000"}
    monkeypatch.setattr("app.api.brandwatch.BrandwatchClient",
                        lambda token: FakeBrandwatchClient([mention]))
    # Primo pull
    client.post(f"/projects/{project.id}/sources/brandwatch/pull", json={
        "bw_project_id": 1, "bw_query_id": 2,
        "start_date": "2026-01-01", "end_date": "2026-01-31"
    })
    # Secondo pull stesso periodo
    r = client.post(f"/projects/{project.id}/sources/brandwatch/pull", json={
        "bw_project_id": 1, "bw_query_id": 2,
        "start_date": "2026-01-01", "end_date": "2026-01-31"
    })
    assert r.json()["skipped"] == 1
    assert r.json()["inserted"] == 0

def test_pull_bad_date_422(client, db, project):
    client.put("/me/brandwatch-token", json={"token": "tok"})
    r = client.post(f"/projects/{project.id}/sources/brandwatch/pull", json={
        "bw_project_id": 1, "bw_query_id": 2,
        "start_date": "not-a-date", "end_date": "2026-01-31"
    })
    assert r.status_code == 422
```

- [ ] **Step 2: Esegui per verificare che falliscono**

```bash
cd backend && python -m pytest tests/test_bw_pull.py -v 2>&1 | head -20
```

- [ ] **Step 3: Crea `app/api/brandwatch.py`**

Struttura del router:
- `router = APIRouter(tags=["brandwatch"])`
- **Token CRUD** (`PUT/GET/DELETE /me/brandwatch-token`): usa `get_current_user`; PUT cifra con `encrypt()` e fa upsert in `UserBrandwatchToken`; GET risponde `{has_token, created_at}` senza il valore; DELETE rimuove la riga (204, no error se assente)
- **Lista progetti/query** (`GET /sources/brandwatch/projects`, `.../queries`): legge token utente → 401 se assente; `decrypt()` → `BrandwatchClient(token).list_projects()` o `.list_queries(bw_project_id)`; BW errori → 502
- **Pull manuale** (`POST /projects/{id}/sources/brandwatch/pull`): Pydantic body con `bw_project_id: int`, `bw_query_id: int`, `start_date: date`, `end_date: date`; `_require_project()` per autorizzazione; legge token → 401; streaming fetch_mentions → normalize_bw_mention → dedup esistente (usa stesso `dedup_key`/`dedup` di ingest.py) → bulk insert in batch da `_INSERT_BATCH=1000`; post-insert: `recompute_duplicates` + `append_assignments` + `append_brand_assignments` + `rebuild_metrics_daily` + `warmer.enqueue`; ritorna `{total, inserted, skipped}`

- [ ] **Step 4: Aggiungi router in `app/main.py`**

```python
from app.api import brandwatch as brandwatch_routes
# nella sezione include_router:
app.include_router(brandwatch_routes.router)
```

- [ ] **Step 5: Esegui test**

```bash
cd backend && python -m pytest tests/test_bw_pull.py -v
```
Expected: 5 PASS.

- [ ] **Step 6: Esegui suite completa**

```bash
cd backend && python -m pytest -x -q 2>&1 | tail -5
```
Expected: suite verde.

- [ ] **Step 7: Commit**

```bash
git add backend/app/api/brandwatch.py backend/app/main.py backend/tests/test_bw_pull.py
git commit -m "feat(bw): token CRUD endpoints and pull endpoint

Co-Authored-By: Claude Sonnet 4.6 <noreply@anthropic.com>"
```

---

### Task 4: Sync daemon + configurazione auto-sync

**Files:**
- Create: `backend/app/ingest/sources/bw_sync.py`
- Modify: `backend/app/main.py` (avvio daemon)
- Modify: `backend/app/metrics/indices.py` (`_validate_config` aggiunge validazione `bw_sync`)
- Test: `backend/tests/test_bw_sync.py`

**Interfaces:**
- Consumes: `UserBrandwatchToken` (Task 1), `BrandwatchClient`/`FakeBrandwatchClient` (Task 2), endpoint pull logic da `app/api/brandwatch.py` (Task 3) — estrarre funzione `_do_pull(db, project_id, bw_project_id, bw_query_id, start_date, end_date, token_str) -> dict` riusabile sia dall'endpoint che dal daemon
- Produces:
  - `start_bw_sync_worker()` — lancia thread daemon (se non già attivo)
  - `PUT /projects/{id}/sources/brandwatch/sync-config` body `{enabled, schedule}` → 200
  - `DELETE /projects/{id}/sources/brandwatch/sync-config` → 204

- [ ] **Step 1: Scrivi i test che falliscono**

```python
# tests/test_bw_sync.py
from unittest.mock import patch, MagicMock
from datetime import datetime, timezone, timedelta
import json

def test_sync_config_put_get(client, project, db):
    # Prima serve un token
    client.put("/me/brandwatch-token", json={"token": "tok"})
    # Configura bw_sync tramite pull iniziale
    # poi aggiorna con sync-config
    r = client.put(f"/projects/{project.id}/sources/brandwatch/sync-config",
                   json={"enabled": True, "schedule": "daily",
                         "bw_project_id": 1, "bw_query_id": 2})
    assert r.status_code == 200

def test_sync_config_delete(client, project, db):
    client.put("/me/brandwatch-token", json={"token": "tok"})
    client.put(f"/projects/{project.id}/sources/brandwatch/sync-config",
               json={"enabled": True, "schedule": "daily",
                     "bw_project_id": 1, "bw_query_id": 2})
    r = client.delete(f"/projects/{project.id}/sources/brandwatch/sync-config")
    assert r.status_code == 204

def test_sync_worker_skips_missing_token(db, project, monkeypatch):
    from app.ingest.sources import bw_sync
    # Configura un progetto con bw_sync ma senza token
    from app.models import IndexConfig
    cfg = db.query(IndexConfig).filter_by(project_id=project.id).first()
    config = dict(cfg.config or {})
    config["bw_sync"] = {
        "enabled": True, "schedule": "daily", "user_id": 99999,  # user inesistente
        "bw_project_id": 1, "bw_query_id": 2,
        "next_sync_at": (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(),
        "last_synced_at": None,
    }
    cfg.config = config
    db.commit()
    # Il worker deve girare senza crash
    # Usa la funzione interna direttamente
    result = bw_sync._run_one_project(db, project.id)
    assert result == "no_token"

def test_sync_worker_runs_pull(db, project, monkeypatch):
    from app.ingest.sources import bw_sync
    from app.models import IndexConfig, UserBrandwatchToken
    from app.security.crypto import encrypt
    # Crea token per user 1 (il fixture owner)
    db.add(UserBrandwatchToken(user_id=1, encrypted_token=encrypt("tok")))
    db.commit()
    cfg = db.query(IndexConfig).filter_by(project_id=project.id).first()
    config = dict(cfg.config or {})
    config["bw_sync"] = {
        "enabled": True, "schedule": "daily", "user_id": 1,
        "bw_project_id": 1, "bw_query_id": 2,
        "next_sync_at": (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(),
        "last_synced_at": None,
    }
    cfg.config = config
    db.commit()
    from app.ingest.sources.brandwatch import FakeBrandwatchClient
    monkeypatch.setattr(bw_sync, "BrandwatchClient",
                        lambda token: FakeBrandwatchClient([]))
    result = bw_sync._run_one_project(db, project.id)
    assert result == "ok"
    db.refresh(cfg)
    assert cfg.config["bw_sync"]["last_synced_at"] is not None
```

- [ ] **Step 2: Esegui per verificare che falliscono**

```bash
cd backend && python -m pytest tests/test_bw_sync.py -v 2>&1 | head -20
```

- [ ] **Step 3: Crea `app/ingest/sources/bw_sync.py`**

Struttura:
- `_run_one_project(db, project_id) -> str`: legge `IndexConfig.config["bw_sync"]`; se `user_id` non trovato → return "no_token"; `decrypt(token.encrypted_token)` → `BrandwatchClient`; `start_date = last_synced_at or (now - 7 days)`, `end_date = now`; chiama `_do_pull(...)` (funzione estratta da `api/brandwatch.py`); aggiorna `last_synced_at` + `next_sync_at` in base allo `schedule` ("daily" = +24h, "weekly" = +7d); return "ok"
- `_eligible_projects(db) -> list[int]`: SELECT project_id da IndexConfig dove `config->'bw_sync'->>'enabled' = 'true'` e `next_sync_at <= now`; soluzione portabile: caricare tutti i config abilitati in Python (pochi), filtrare per `next_sync_at`
- `start_bw_sync_worker()`: stesso pattern di `warmer._ensure_worker()` — thread daemon con `while True: sleep(1800); _tick()`
- `_tick()`: chiama `_eligible_projects`, per ognuno `_run_one_project` in try/except (log+skip)

- [ ] **Step 4: Estrai `_do_pull` in `app/api/brandwatch.py`**

Sposta la logica fetch+dedup+bulk insert dell'endpoint pull in `_do_pull(db, project_id, bw_project_id, bw_query_id, start_date, end_date, token_str) -> dict`. L'endpoint la chiama. Il daemon la chiama. Body invariato.

- [ ] **Step 5: Aggiungi endpoint sync-config in `app/api/brandwatch.py`**

`PUT /projects/{id}/sources/brandwatch/sync-config`: body `{enabled, schedule, bw_project_id, bw_query_id}`; `_require_project()`; aggiorna `IndexConfig.config["bw_sync"]` con `user_id = ctx.user.id`; calcola `next_sync_at` in base allo schedule; salva.

`DELETE /projects/{id}/sources/brandwatch/sync-config`: rimuove `bw_sync` da `IndexConfig.config`; 204.

- [ ] **Step 6: Avvia daemon in `app/main.py`**

```python
from app.ingest.sources.bw_sync import start_bw_sync_worker
# in lifespan o @app.on_event("startup"):
start_bw_sync_worker()
```

- [ ] **Step 7: Aggiungi validazione `bw_sync` in `_validate_config` di `app/metrics/indices.py`**

Se `config.get("bw_sync")` è presente e non è un dict → raise ValueError. Campi obbligatori se presente: `bw_project_id` int, `bw_query_id` int, `schedule` in `{"daily","weekly"}`. Campi opzionali: `enabled` bool, `user_id` int, `last_synced_at` str|None, `next_sync_at` str|None.

- [ ] **Step 8: Esegui test**

```bash
cd backend && python -m pytest tests/test_bw_sync.py -v
```
Expected: 4 PASS.

- [ ] **Step 9: Suite completa**

```bash
cd backend && python -m pytest -x -q 2>&1 | tail -5
```

- [ ] **Step 10: Commit**

```bash
git add backend/app/ingest/sources/bw_sync.py backend/app/api/brandwatch.py backend/app/main.py backend/app/metrics/indices.py backend/tests/test_bw_sync.py
git commit -m "feat(bw): sync daemon + sync-config endpoints

Co-Authored-By: Claude Sonnet 4.6 <noreply@anthropic.com>"
```

---

### Task 5: Frontend — token in Impostazioni, tab in UploadPanel, card sync in Dati

**Files:**
- Modify: `frontend/src/components/settings/SettingsPanel.tsx` (o file Impostazioni esistente)
- Modify: `frontend/src/components/UploadPanel.tsx`
- Modify: `frontend/src/components/MentionsTable.tsx` o file Dati — aggiungere card sync
- Modify: `frontend/src/lib/api.ts` (o equivalente) — aggiungi `fetchBwProjects`, `fetchBwQueries`, `bwPull`, `bwTokenSave`, `bwTokenStatus`, `bwTokenDelete`, `bwSyncConfig`, `bwSyncDelete`

**Interfaces:**
- Consumes: endpoint Task 3 e Task 4
- Produces: UI funzionante (smoke visivo; nessun component-test)

- [ ] **Step 1: Aggiungi le chiamate API in `api.ts`**

Aggiungi le funzioni:
```typescript
export async function bwTokenSave(token: string): Promise<void>
export async function bwTokenStatus(): Promise<{has_token: boolean, created_at: string|null}>
export async function bwTokenDelete(): Promise<void>
export async function fetchBwProjects(): Promise<{id: number, name: string}[]>
export async function fetchBwQueries(bwProjectId: number): Promise<{id: number, name: string}[]>
export async function bwPull(projectId: number, body: {bw_project_id, bw_query_id, start_date, end_date}): Promise<{total, inserted, skipped}>
export async function bwSyncConfig(projectId: number, body: {enabled, schedule, bw_project_id, bw_query_id}): Promise<void>
export async function bwSyncDelete(projectId: number): Promise<void>
```
Tutte usano `apiFetch` esistente (che gestisce credentials e 401).

- [ ] **Step 2: Sezione token in SettingsPanel**

Nuova sezione "Brandwatch" (accessibile a tutti gli utenti, non solo admin). Mostra:
- Campo password per inserire il token + pulsante "Salva"
- Se `has_token`: riga "Token attivo dal: {created_at}" + pulsante "Rimuovi"
- Se `!has_token`: solo il campo + pulsante "Salva"
- Al mount: chiama `bwTokenStatus()` per popolare lo stato
- Salva: chiama `bwTokenSave(value)`, poi `bwTokenStatus()` per aggiornare
- Rimuovi: chiama `bwTokenDelete()`, poi `bwTokenStatus()`

- [ ] **Step 3: Tab "Da Brandwatch" in UploadPanel**

Aggiungi una tab accanto a "Da file" (o all'inizio del pannello di caricamento). Contenuto:
- Se `!hasBwToken`: banner "Configura il tuo token BW in Impostazioni" con link
- Se `hasBwToken`:
  - Select "Progetto BW" popolato da `fetchBwProjects()` al mount
  - Select "Query" popolato da `fetchBwQueries(selectedProjectId)` quando cambia il progetto
  - DatePicker "Dal" e "Al" (input type="date")
  - Pulsante "Importa"
  - Al click Importa: chiama `bwPull(projectId, {...})` → mostra risultato "Importate N mention (M già presenti)" oppure messaggio di errore
- Stato caricamento durante il pull (spinner/disabilita pulsante)

- [ ] **Step 4: Card "Sincronizzazione automatica" nella sezione Dati**

Visibile solo se `project.index_config.bw_sync` esiste (passato come prop da App.tsx o fetchato).
Mostra:
- Nome query + "Ultima sync: {last_synced_at formattato}"
- Select frequenza "Giornaliera / Settimanale"
- Toggle ON/OFF
- Se il token dell'utente configurante è assente (non gestibile lato frontend, il backend 401 al sync): la card mostra semplicemente lo stato senza azioni di sync

- [ ] **Step 5: Build e smoke visivo**

```bash
cd frontend && npm run build 2>&1 | tail -5
```
Expected: build verde senza errori TypeScript.

Avviare il dev server e verificare visivamente:
- Sezione Brandwatch in Impostazioni appare
- Tab "Da Brandwatch" appare in UploadPanel (con banner se no token)
- Con token configurato: i dropdown si popolano (mock o BW reale)

- [ ] **Step 6: Vitest**

```bash
cd frontend && npx vitest run 2>&1 | tail -5
```
Expected: suite verde.

- [ ] **Step 7: Commit**

```bash
git add frontend/src/
git commit -m "feat(bw): frontend token settings, upload tab, sync card

Co-Authored-By: Claude Sonnet 4.6 <noreply@anthropic.com>"
```

---

### Task 6: Smoke live + branch review

**Files:** nessun nuovo file

- [ ] **Step 1: Suite backend finale su SQLite**

```bash
cd backend && python -m pytest -x -q 2>&1 | tail -5
```
Expected: verde.

- [ ] **Step 2: Suite backend su Postgres (CI pattern)**

```bash
cd backend && TEST_DATABASE_URL="postgresql://postgres:pg@127.0.0.1:5544/citest" python -m pytest -x -q 2>&1 | tail -5
```
Expected: verde (usa container `ri-citest-db` :5544).

- [ ] **Step 3: Smoke live — pull manuale**

Con l'app live su :5200/:8002:
1. Vai in Impostazioni → sezione Brandwatch → inserisci il tuo token BW reale → Salva
2. Vai in Dati → tab "Da Brandwatch" → seleziona progetto e query → imposta date → Importa
3. Verifica nel DB che le mention sono arrivate con channel, author_handle, sentiment compilati

- [ ] **Step 4: Smoke live — auto-sync simulato**

1. Configura sync-config con `enabled=true` e `schedule="daily"`
2. Nel DB: imposta `next_sync_at` a 1 minuto fa (`UPDATE index_configs SET config = jsonb_set(config, '{bw_sync,next_sync_at}', '"2026-01-01T00:00:00+00:00"') WHERE ...`)
3. Aspetta al massimo 30 minuti (il daemon controlla ogni 30 min) oppure riavvia il backend per triggerare il check al boot
4. Verifica che `last_synced_at` sia aggiornato nel DB

- [ ] **Step 5: Deploy frontend**

```bash
docker compose -f docker-compose.yml -f docker-compose.local8002.yml up -d --build frontend
```

- [ ] **Step 6: Commit finale e PR**

```bash
git add -A
git commit -m "chore: smoke verified brandwatch connector

Co-Authored-By: Claude Sonnet 4.6 <noreply@anthropic.com>"
```
