import math
import threading
from contextlib import asynccontextmanager

from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.gzip import GZipMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.ai.errors import AiCapReachedError, AiUnavailableError
from app.config import settings
from app.config_check import validate_runtime_config
from app.db import get_db
from app.observability import configure_logging, RequestContextMiddleware, install_exception_handlers
from app.api import projects, ingest, mentions, schema, analytics, output, themes, ask, auth, orgs, sentiment, age
from app.api import age_llm
from app.api import reptech as reptech_routes
from app.api import reptech_monitor as reptech_monitor_routes
from app.api import sources as sources_routes
from app.api import settings as settings_routes
from app.api import ai as ai_routes
from app.api import ui_config
from app.api import audit as audit_routes
from app.api import retention as retention_routes
from app.api import brandwatch as brandwatch_routes
from app.api import lens as lens_routes
from app.api import brands as brands_routes

validate_runtime_config(settings)
configure_logging(settings)


def _startup_warm() -> None:
    """Scalda i pannelli di tutti i progetti col dato al riavvio del backend
    (in un thread separato, no-op se il flag e' spento — vedi settings.warmup_enabled)."""
    if not settings.warmup_enabled:
        return

    def _go() -> None:
        from app.db import SessionLocal
        from app.metrics import warmer
        from app.models.mention import Mention
        db = SessionLocal()
        try:
            pids = [pid for (pid,) in db.query(Mention.project_id).distinct()]
        finally:
            db.close()
        for pid in pids:
            warmer.enqueue(pid, "startup")

    threading.Thread(target=_go, name="warmup-startup", daemon=True).start()


@asynccontextmanager
async def _lifespan(app: FastAPI):
    _startup_warm()
    if settings.warmup_enabled:      # spento nei test: il thread importerebbe litellm mentre i test lo sostituiscono
        from app.ingest.ai.llm import preload_price_catalog
        preload_price_catalog()
    if settings.sources_scheduler_enabled:
        from app.ingest.sources.runner import start_scheduler
        start_scheduler()
    if settings.retention_scheduler_enabled:
        from app.reptech.retention import start_scheduler as start_retention_scheduler
        start_retention_scheduler()
    from app.ingest.sources.bw_sync import start_bw_sync_worker
    start_bw_sync_worker()
    yield


app = FastAPI(title="Research.Insight API", lifespan=_lifespan)

app.add_middleware(RequestContextMiddleware)
app.add_middleware(GZipMiddleware, minimum_size=1024)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(projects.router)
app.include_router(ingest.router)
app.include_router(mentions.router)
app.include_router(schema.router)
app.include_router(analytics.router)
app.include_router(output.router)
app.include_router(themes.router)
app.include_router(ask.router)
app.include_router(sentiment.router)
app.include_router(age.router)
app.include_router(age_llm.router)
app.include_router(reptech_routes.router)
app.include_router(reptech_monitor_routes.router)
app.include_router(sources_routes.router)
app.include_router(settings_routes.router)
app.include_router(ai_routes.router)
app.include_router(ai_routes.project_router)
app.include_router(auth.router)
app.include_router(orgs.router)
app.include_router(ui_config.help_router)
app.include_router(ui_config.rules_router)
app.include_router(audit_routes.router)
app.include_router(retention_routes.router)
app.include_router(brandwatch_routes.router)
app.include_router(lens_routes.router)
app.include_router(brands_routes.router)

install_exception_handlers(app)


_VALIDATION_IT = {"missing": "campo obbligatorio", "int_parsing": "deve essere un numero intero",
                  "float_parsing": "deve essere un numero", "bool_parsing": "deve essere vero o falso",
                  "string_too_short": "testo troppo corto", "string_too_long": "testo troppo lungo",
                  "greater_than_equal": "valore troppo basso", "less_than_equal": "valore troppo alto",
                  "enum": "valore non ammesso", "literal_error": "valore non ammesso", "json_invalid": "JSON non valido"}


def _sanitize_nonfinite(value):
    """Copia di `value` con ogni float non finito (a qualsiasi profondità) sostituito dalla sua stringa."""
    if isinstance(value, float):
        return value if math.isfinite(value) else str(value)
    if isinstance(value, dict):
        return {k: _sanitize_nonfinite(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_sanitize_nonfinite(v) for v in value]
    return value


@app.exception_handler(RequestValidationError)
async def _validation_it(request: Request, exc: RequestValidationError):
    """Errori di validazione in italiano (RNF-ACC-OBB-004): un messaggio leggibile in `detail`,
    il dettaglio tecnico resta in `errors`."""
    parts = []
    for e in exc.errors():
        loc = ".".join(str(x) for x in e.get("loc", ()) if x not in ("body", "query", "path", "form"))
        parts.append(f"«{loc or 'richiesta'}»: {_VALIDATION_IT.get(e.get('type', ''), 'valore non valido')}")
    errors = jsonable_encoder(exc.errors())
    errors = _sanitize_nonfinite(errors)  # NaN/Infinity nel corpo JSON non sono serializzabili
    return JSONResponse(status_code=422, content={"detail": "Dati non validi — " + "; ".join(parts),
                                                  "errors": errors})


_AI_UNAVAILABLE_IT = {
    "ai_disabled": ("L'AI è spenta per la tua organizzazione. Un amministratore può accenderla in "
                    "Collegamenti → Chiavi dei modelli AI."),
    "no_provider": "Nessuna chiave LLM configurata per l'organizzazione: aggiungine una in Collegamenti → Chiavi dei modelli AI.",
}


def _fmt_eur(value: float) -> str:
    return f"{value:.2f}".replace(".", ",")


@app.exception_handler(AiUnavailableError)
async def _ai_unavailable(request: Request, exc: AiUnavailableError):
    """Un solo handler 409 per tutti gli errori AI (classe specifica → precedenza sul catch-all)."""
    rid = getattr(request.state, "request_id", None)
    if isinstance(exc, AiCapReachedError):
        detail = (f"Tetto mensile AI raggiunto ({_fmt_eur(exc.spent_eur)} € su {_fmt_eur(exc.cap_eur)} €). "
                  "Il proprietario può alzarlo in Collegamenti → Chiavi dei modelli AI.")
    else:
        detail = _AI_UNAVAILABLE_IT.get(exc.code, "L'AI non è disponibile per la tua organizzazione.")
    return JSONResponse(
        status_code=409,
        content={"detail": detail, "code": exc.code, "request_id": rid},
        headers={"X-Request-ID": rid} if rid else None,
    )


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/branding")
def branding() -> dict[str, str]:
    """Nome e sottotitolo del prodotto (pubblico: servono già nella schermata di accesso).
    Configurabili per installazione con BRAND_NAME / BRAND_TAGLINE, senza ricompilare il frontend."""
    return {"name": settings.brand_name, "tagline": settings.brand_tagline}


@app.get("/login-notice")
def login_notice() -> dict:
    """Banner informativo della pagina di accesso (pubblico). `notice` null se non configurato."""
    from app.security.notice import current_notice
    return {"notice": current_notice()}


@app.get("/ready")
def ready(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse(status_code=503, content={"status": "not ready"})
    return {"status": "ready"}
