# M5.2c — Observability (core in-app) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Logging strutturato + request-id + request logging + global exception handler + `/ready`, senza dipendenze esterne, con dev invariato.

**Architecture:** Un modulo `app/observability.py` (JsonFormatter, configure_logging, RequestContextMiddleware, install_exception_handlers) agganciato in `main.py` a import-time + endpoint `/ready`. Solo stdlib (`logging`+`json`) + starlette.

**Tech Stack:** FastAPI/Starlette, stdlib logging, SQLAlchemy (`SELECT 1` per /ready).

## Global Constraints
- **Locale dev INVARIATO**: default `dev` → formato log leggibile (no JSON), nessun fail-fast, comportamento funzionale identico; si aggiunge solo logging + header `X-Request-ID` + `/ready`.
- **Niente segreti nei log**: la riga-richiesta logga SOLO `method · path(senza query) · status · durata_ms`; il request_id va nei log via filter; il traceback va SOLO al server (mai al client); il 500 al client è `{"detail":"Errore interno del server","request_id":…}`.
- **Nessuna nuova dipendenza** (no sentry/structlog/otel): solo stdlib `logging`+`json` + starlette `BaseHTTPMiddleware`.
- **Nessuna chiamata esterna nei test.**
- **Smoke Postgres OBBLIGATORIO** per `/ready` (Task 2): throwaway `ri-citest-db` :5544, MAI il DB reale `researchinsight-db-1`; no `timeout` su macOS → `perl -e 'alarm 240; exec @ARGV' <cmd>`.
- Backend test: `cd backend && .venv/bin/python -m pytest`. `.venv/bin/python` (bare `python` non in PATH).
- Trailer ESATTO: `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

## File Structure
- `backend/app/config.py` — `log_level`.
- `backend/app/observability.py` (NUOVO) — formatter, logging config, middleware, exception handler.
- `backend/app/main.py` — aggancio + `/ready`.
- `backend/tests/test_observability.py` (NUOVO).

---

### Task 1: Config `log_level` + modulo `observability.py`

**Files:**
- Modify: `backend/app/config.py` (aggiungi `log_level`)
- Create: `backend/app/observability.py`
- Test: `backend/tests/test_observability.py` (unit: JsonFormatter + exception handler isolato)

**Interfaces:**
- Produces: `request_id_var: ContextVar[str|None]`; `JsonFormatter`; `RequestIdFilter`; `configure_logging(settings) -> None`; `RequestContextMiddleware`; `install_exception_handlers(app) -> None`.

- [ ] **Step 1: aggiungi `log_level` a config** — in `backend/app/config.py`, nella classe `Settings` (vicino a `app_env`), aggiungi:
```python
    log_level: str = "INFO"  # env LOG_LEVEL
```

- [ ] **Step 2: test unit (JsonFormatter + exception handler isolato)** — crea `backend/tests/test_observability.py`:
```python
import json
import logging

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.observability import (
    JsonFormatter, RequestContextMiddleware, install_exception_handlers,
    request_id_var,
)


def test_json_formatter_emits_valid_json_with_fields():
    rec = logging.LogRecord("app.x", logging.INFO, __file__, 1, "ciao", None, None)
    token = request_id_var.set("rid-123")
    try:
        out = json.loads(JsonFormatter().format(rec))
    finally:
        request_id_var.reset(token)
    assert out["level"] == "INFO" and out["logger"] == "app.x"
    assert out["msg"] == "ciao" and out["request_id"] == "rid-123"
    assert "ts" in out


def test_json_formatter_includes_exception():
    try:
        raise RuntimeError("boom")
    except RuntimeError:
        import sys
        rec = logging.LogRecord("app.x", logging.ERROR, __file__, 1, "err", None, sys.exc_info())
    out = json.loads(JsonFormatter().format(rec))
    assert "boom" in out["exc"]


def _boom_app() -> FastAPI:
    app = FastAPI()
    app.add_middleware(RequestContextMiddleware)
    install_exception_handlers(app)

    @app.get("/_boom")
    def boom():
        raise RuntimeError("kaboom")

    return app


def test_exception_handler_returns_clean_500_with_request_id():
    client = TestClient(_boom_app(), raise_server_exceptions=False)
    r = client.get("/_boom")
    assert r.status_code == 500
    body = r.json()
    assert body["detail"] == "Errore interno del server"
    assert body.get("request_id")  # non vuoto
    assert "kaboom" not in r.text and "Traceback" not in r.text  # niente stack al client
    assert r.headers.get("X-Request-ID")
```

- [ ] **Step 3: esegui → falliscono (modulo assente)**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest tests/test_observability.py -q`
Expected: FAIL (ImportError `app.observability`).

- [ ] **Step 4: crea `backend/app/observability.py`**:
```python
import json
import logging
import time
from contextvars import ContextVar
from datetime import datetime, timezone
from uuid import uuid4

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

logger = logging.getLogger("app.request")

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)


class RequestIdFilter(logging.Filter):
    """Inietta request_id su ogni record (per il formato leggibile e come fallback)."""
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get() or "-"
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
            "request_id": getattr(record, "request_id", None) or request_id_var.get(),
        }
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(settings) -> None:
    """Idempotente: configura il root logger. JSON in prod, leggibile in dev."""
    handler = logging.StreamHandler()
    handler.addFilter(RequestIdFilter())
    if settings.is_prod:
        handler.setFormatter(JsonFormatter())
    else:
        handler.setFormatter(logging.Formatter(
            "%(asctime)s %(levelname)s %(name)s [%(request_id)s] %(message)s"))
    root = logging.getLogger()
    root.handlers = [handler]  # rimpiazza (idempotente)
    level = getattr(logging, settings.log_level.strip().upper(), logging.INFO)
    root.setLevel(level)
    # i logger uvicorn propagano al root (un solo formato/handler)
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        lg = logging.getLogger(name)
        lg.handlers = []
        lg.propagate = True


class RequestContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        rid = request.headers.get("X-Request-ID") or uuid4().hex
        request.state.request_id = rid          # fonte affidabile (sopravvive al reset)
        token = request_id_var.set(rid)
        start = time.monotonic()
        try:
            response = await call_next(request)
            dur_ms = int((time.monotonic() - start) * 1000)
            response.headers["X-Request-ID"] = rid
            logger.info("%s %s %s %dms", request.method, request.url.path,
                        response.status_code, dur_ms)
            return response
        finally:
            request_id_var.reset(token)


def install_exception_handlers(app) -> None:
    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception):
        rid = getattr(request.state, "request_id", None)
        request_id_var.set(rid)  # best-effort: arricchisce il log sottostante
        logger.exception("unhandled error")
        return JSONResponse(
            status_code=500,
            content={"detail": "Errore interno del server", "request_id": rid},
            headers={"X-Request-ID": rid} if rid else None,
        )
```

- [ ] **Step 5: esegui → passano**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest tests/test_observability.py -q`
Expected: PASS (4 test). (Il middleware nel mini-app garantisce `request.state.request_id`, quindi il 500 ha `request_id` non vuoto.)

- [ ] **Step 6: Commit**
```bash
cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight
git add backend/app/config.py backend/app/observability.py backend/tests/test_observability.py
git commit -m "$(printf 'feat(m5.2c): modulo observability (JsonFormatter, request-id middleware, exc handler) + log_level\n\nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>')"
```

---

### Task 2: Aggancio in `main.py` + `/ready` + test d'integrazione

**Files:**
- Modify: `backend/app/main.py`
- Test: `backend/tests/test_observability.py` (aggiungi i test d'integrazione)

**Interfaces:**
- Consumes: `configure_logging`, `RequestContextMiddleware`, `install_exception_handlers` (Task 1); `get_db` (`app.db`).

- [ ] **Step 1: aggiungi i test d'integrazione** — in `backend/tests/test_observability.py` aggiungi (usano il `client` reale del conftest e `get_db` override per il 503):
```python
from app.main import app
from app.db import get_db


def test_health_unchanged(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json() == {"status": "ok"}


def test_request_id_header_present_and_echoed(client):
    r1 = client.get("/health")
    assert r1.headers.get("X-Request-ID")  # generato
    r2 = client.get("/health", headers={"X-Request-ID": "abc123"})
    assert r2.headers.get("X-Request-ID") == "abc123"  # riusato


def test_ready_ok_with_db(client):
    r = client.get("/ready")
    assert r.status_code == 200 and r.json() == {"status": "ready"}


def test_ready_503_when_db_ping_fails(client):
    class BoomSession:
        def execute(self, *a, **k):
            raise RuntimeError("db down")
    app.dependency_overrides[get_db] = lambda: BoomSession()
    try:
        r = client.get("/ready")
        assert r.status_code == 503 and r.json() == {"status": "not ready"}
    finally:
        app.dependency_overrides.pop(get_db, None)
```
> NB: il fixture `client` (conftest) già fa l'override di `get_db` sulla sessione di test; `/ready` con quella sessione esegue `SELECT 1` → 200. Per il 503 si sovrascrive `get_db` con una sessione che solleva.

- [ ] **Step 2: esegui → i nuovi falliscono (/ready assente, middleware non agganciato)**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest tests/test_observability.py -q`
Expected: FAIL su `test_ready_*` (404) e/o `test_request_id_*` (header assente).

- [ ] **Step 3: aggancia in `main.py`** — modifica `backend/app/main.py`:
  - Import in testa:
```python
from fastapi import FastAPI, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session
from starlette.responses import JSONResponse

from app.db import get_db
from app.observability import configure_logging, RequestContextMiddleware, install_exception_handlers
```
  - Dopo `validate_runtime_config(settings)` aggiungi `configure_logging(settings)`.
  - Dopo `app = FastAPI(title="Research.Insight API")` aggiungi `app.add_middleware(RequestContextMiddleware)` (oltre al CORS già presente) e, dopo gli `include_router`, `install_exception_handlers(app)`.
  - Aggiungi l'endpoint `/ready` (accanto a `/health`):
```python
@app.get("/ready")
def ready(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse(status_code=503, content={"status": "not ready"})
    return {"status": "ready"}
```

- [ ] **Step 4: esegui i test observability → passano**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest tests/test_observability.py -q`
Expected: PASS (8 test).

- [ ] **Step 5: suite intera (SQLite) verde**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest -q`
Expected: PASS (intera suite + i nuovi). (Il middleware/handler non deve rompere i test esistenti; `configure_logging` viene chiamato a import-time di `app.main`, che tutta la suite importa già.)

- [ ] **Step 6: Smoke Postgres (throwaway :5544, MAI il DB reale)**
```bash
docker rm -f ri-citest-db 2>/dev/null
docker run -d --name ri-citest-db -e POSTGRES_USER=postgres -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=ri_citest -p 5544:5432 postgres:16
for i in $(seq 1 30); do docker exec ri-citest-db pg_isready -U postgres -d ri_citest >/dev/null 2>&1 && break; sleep 1; done
cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend
TEST_DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5544/ri_citest perl -e 'alarm 240; exec @ARGV' .venv/bin/python -m pytest tests/test_observability.py -q
docker rm -f ri-citest-db
```
Expected: PASS su Postgres (il `/ready` fa `SELECT 1`, portabile).

- [ ] **Step 7: Commit**
```bash
cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight
git add backend/app/main.py backend/tests/test_observability.py
git commit -m "$(printf 'feat(m5.2c): aggancia logging/request-id/exc-handler in main + endpoint /ready\n\nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>')"
```

---

## Self-Review (compilata)
**Spec coverage:** `log_level` → Task 1 Step 1; JsonFormatter/configure_logging/middleware/exception-handler → Task 1; aggancio main + `/ready` → Task 2; test (formatter, request-id, exc handler, /ready 200/503, /health) → Task 1+2; smoke Postgres → Task 2 Step 6. Fuori scope (Sentry/Prometheus/OTel/frontend) NON in alcun task ✓.

**Placeholder scan:** codice completo per config, modulo, main, test. Nessun "TBD".

**Type consistency:** `configure_logging(settings)`, `RequestContextMiddleware`, `install_exception_handlers(app)`, `request_id_var`, `JsonFormatter` coerenti tra modulo, main e test; `/ready` usa `get_db`+`text("SELECT 1")`.

**Rischi:** (a) **request_id nel 500**: l'`@app.exception_handler(Exception)` gira nel ServerErrorMiddleware (esterno al nostro middleware) DOPO il reset del contextvar → si usa `request.state.request_id` (sopravvive, è sullo scope) come fonte affidabile per body+header; il contextvar è best-effort per il log. (b) **TestClient**: il test dell'exception handler usa `raise_server_exceptions=False` per ricevere il 500 invece del re-raise. (c) **dev invariato**: `configure_logging` in dev usa formato leggibile, nessun JSON; la riga-richiesta è una sola riga INFO (no body/header/query). (d) **idempotenza**: `root.handlers=[handler]` rimpiazza, sicuro su re-import. (e) i logger uvicorn propagano al root (niente doppio handler).
