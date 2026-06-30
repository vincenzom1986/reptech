# M5.2c — Observability (core in-app) — Design

**Data:** 2026-06-30
**Branch:** `m52c-observability` (off `main` @ 9911f6c)
**Parte di:** M5.2 ops-hardening — a) config/secrets ✅, b) CI+smoke Postgres ✅, **c) observability** [questo].

## Goal
Rendere l'app diagnosticabile in produzione senza appesantire né dipendere da servizi esterni: logging strutturato configurabile, request-id, request logging, global exception handler, readiness check. Locale `dev` invariato nel comportamento.

## Contesto (stato attuale)
- `main.py`: solo `CORSMiddleware`, `validate_runtime_config(settings)` a import-time (M5.2a), `GET /health` → `{"status":"ok"}` (nessun DB). Nessun exception handler, request-id, request logging.
- Logging: solo `logging.getLogger` ad-hoc in `crypto.py`/`email/sender.py`. Nessuna config centrale (default uvicorn).
- `config.py`: `app_env`/`is_prod` (M5.2a). Nessun `log_level`.
- `db.py`: `engine = create_engine(settings.database_url, pool_pre_ping=True)`, `SessionLocal`, `get_db()` (dependency).
- `requirements.txt`: nessuna dep observability (no sentry/otel/prometheus/structlog).

## Decisioni (brainstorming)
- **Scope = core in-app**, zero servizi/account/dipendenze esterne: logging strutturato + request-id + request logging + global exception handler + `/ready`.
- Formato log condizionale via `is_prod` (M5.2a): leggibile in dev, JSON in prod.

## Approccio
Un modulo focalizzato `app/observability.py` con tutta la logica; `main.py` lo aggancia a import-time. Nessuna nuova dipendenza: `JsonFormatter` con stdlib `logging` + `json`.

---

## Componenti

### 1. Config (`backend/app/config.py`)
- Aggiungi `log_level: str = "INFO"` (env `LOG_LEVEL`).

### 2. `backend/app/observability.py` (nuovo)
- **ContextVar**: `request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)`.
- **`class JsonFormatter(logging.Formatter)`**: `format(record)` → `json.dumps({"ts": <iso>, "level": record.levelname, "logger": record.name, "msg": record.getMessage(), "request_id": request_id_var.get()})`; se `record.exc_info`, includi `"exc": self.formatException(record.exc_info)`. Solo stdlib.
- **`configure_logging(settings)`**: idempotente; imposta un `StreamHandler` sul root logger con `JsonFormatter` se `settings.is_prod` else un `logging.Formatter` leggibile (`"%(asctime)s %(levelname)s %(name)s [%(request_id)s] %(message)s"` con un filter che inietta `request_id`); livello da `settings.log_level`; allinea i logger `uvicorn`/`uvicorn.error`/`uvicorn.access`. Chiamato in `main.py` a import-time (dopo `validate_runtime_config`).
- **`class RequestContextMiddleware(BaseHTTPMiddleware)`** (starlette): `dispatch(request, call_next)` → `rid = request.headers.get("X-Request-ID") or uuid4().hex`; `token = request_id_var.set(rid)`; misura durata (`time.monotonic`); chiama `call_next`; in `finally` resetta il contextvar; setta `response.headers["X-Request-ID"] = rid`; logga una riga `logger.info("%s %s %s %dms", method, path, status, dur_ms)` (path = `request.url.path`, **senza** query string). In caso di eccezione propagata, il reset avviene comunque (finally).
- **`install_exception_handlers(app)`**: `@app.exception_handler(Exception)` → `logger.exception("unhandled error")` (traceback + request_id via formatter) → `JSONResponse(status_code=500, content={"detail": "Errore interno del server", "request_id": request_id_var.get()})`. NON gestisce `HTTPException`/`RequestValidationError` (restano a FastAPI).

### 3. `backend/app/main.py`
- `from app.observability import configure_logging, RequestContextMiddleware, install_exception_handlers`.
- Dopo `validate_runtime_config(settings)`: `configure_logging(settings)`.
- Dopo `app = FastAPI(...)`: `app.add_middleware(RequestContextMiddleware)` (+ CORS resta).
- `install_exception_handlers(app)`.
- Nuovo `GET /ready`:
```python
from sqlalchemy import text
from app.db import get_db

@app.get("/ready")
def ready(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse(status_code=503, content={"status": "not ready"})
    return {"status": "ready"}
```
`/health` invariato (liveness, nessun DB).

## Data flow
richiesta → `RequestContextMiddleware` (assegna/eco request-id, contextvar) → routing → (se eccezione non gestita) exception handler (log+500 pulito) → a fine richiesta log riga + header `X-Request-ID`. `configure_logging` decide il formato (JSON prod / leggibile dev) e il livello.

## Error handling / sicurezza
- **Niente segreti nei log**: si logga solo metodo/path(no query)/status/durata/request_id; il traceback va solo al server (mai al client); il 500 al client è generico + request_id.
- `HTTPException` 4xx invariati (gestiti da FastAPI).
- `/ready` cattura qualsiasi errore del ping → 503 (no leak).
- **Dev invariato**: default `dev` → formato leggibile, nessun JSON, nessun fail-fast; il comportamento funzionale non cambia (si aggiunge solo logging+header+/ready).

## Testing (`backend/tests/test_observability.py`)
- `JsonFormatter`: crea un `LogRecord`, `format`, `json.loads` → contiene `ts/level/logger/msg/request_id`; con `exc_info` contiene `exc`.
- request-id (via `client` reale): `GET /health` → risposta ha header `X-Request-ID`; inviando `X-Request-ID: abc` → l'header di risposta è `abc` (riuso).
- exception handler (app ISOLATA nel test): mini-`FastAPI()` + `install_exception_handlers` + rotta `/_boom` che `raise RuntimeError` → 500 con `{"detail","request_id"}` e **nessuno** stack nel body.
- `/ready`: con DB di test → 200 `{"status":"ready"}`; con `get_db` override a una sessione il cui `execute` solleva (o monkeypatch) → 503 `{"status":"not ready"}`.
- `/health`: invariato → 200 `{"status":"ok"}`.
- **Smoke Postgres** (throwaway :5544): `/ready` (`SELECT 1` portabile) + la suite observability verde su Postgres. Nessuna chiamata esterna (no Sentry).

## Scope
**In:** `log_level` in config; `app/observability.py` (JsonFormatter, configure_logging, RequestContextMiddleware, install_exception_handlers); aggancio in `main.py` + `/ready`; test.
**Fuori:** Sentry/error-tracking; metriche Prometheus `/metrics`; tracing OpenTelemetry; propagazione request-id nel frontend; rotazione/sink file dei log.

## Open questions
Nessuna (scope, formato, componenti risolti in brainstorming).
