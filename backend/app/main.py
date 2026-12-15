import threading
from contextlib import asynccontextmanager

from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.ai.models import NoProviderConfiguredError
from app.config import settings
from app.config_check import validate_runtime_config
from app.db import get_db
from app.api.deps import require_listening
from app.observability import configure_logging, RequestContextMiddleware, install_exception_handlers
from app.api import projects, ingest, mentions, schema, analytics, output, themes, ask, auth, orgs, sentiment, age
from app.api import age_llm
from app.api import reptech as reptech_routes
from app.api import reptech_monitor as reptech_monitor_routes
from app.api import sources as sources_routes
from app.api import settings as settings_routes
from app.api import ui_config
from app.api import audit as audit_routes
from app.api import retention as retention_routes
from app.api import ai_config as ai_config_routes
from app.api import rdi as rdi_routes
from app.api import rdi_review as rdi_review_routes
from app.api import service as service_routes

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
    if settings.sources_scheduler_enabled:           # raccolta continua dalle fonti automatiche
        from app.ingest.sources.runner import start_scheduler
        start_scheduler()
    if settings.retention_scheduler_enabled:         # cancellazione allo scadere dei termini (RNF-PRIV-OBB-004)
        from app.reptech.retention import start_scheduler as start_retention_scheduler
        start_retention_scheduler()
    yield


app = FastAPI(title="Research.Insight API", lifespan=_lifespan)

app.add_middleware(RequestContextMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_LISTENING = [Depends(require_listening)]   # vecchio prodotto: solo con FEATURE_LISTENING
app.include_router(projects.router)
app.include_router(ingest.router)
app.include_router(mentions.router)
app.include_router(schema.router)
app.include_router(analytics.router, dependencies=_LISTENING)
app.include_router(output.router, dependencies=_LISTENING)
app.include_router(themes.router, dependencies=_LISTENING)
app.include_router(ask.router, dependencies=_LISTENING)
app.include_router(sentiment.router, dependencies=_LISTENING)
app.include_router(age.router, dependencies=_LISTENING)
app.include_router(age_llm.router, dependencies=_LISTENING)
app.include_router(reptech_routes.router)
app.include_router(reptech_monitor_routes.router)
app.include_router(sources_routes.router)
app.include_router(settings_routes.router)
app.include_router(auth.router)
app.include_router(orgs.router)
app.include_router(ui_config.help_router)
app.include_router(ui_config.rules_router)
app.include_router(audit_routes.router)
app.include_router(retention_routes.router)
app.include_router(rdi_routes.router)
app.include_router(rdi_review_routes.router)
app.include_router(ai_config_routes.router)
app.include_router(service_routes.router)

install_exception_handlers(app)


_VALIDATION_IT = {"missing": "campo obbligatorio", "int_parsing": "deve essere un numero intero",
                  "float_parsing": "deve essere un numero", "bool_parsing": "deve essere vero o falso",
                  "string_too_short": "testo troppo corto", "string_too_long": "testo troppo lungo",
                  "greater_than_equal": "valore troppo basso", "less_than_equal": "valore troppo alto",
                  "enum": "valore non ammesso", "literal_error": "valore non ammesso", "json_invalid": "JSON non valido"}


@app.exception_handler(RequestValidationError)
async def _validation_it(request: Request, exc: RequestValidationError):
    """Errori di validazione in italiano (RNF-ACC-OBB-004): un messaggio leggibile in `detail`,
    il dettaglio tecnico resta in `errors`."""
    parts = []
    for e in exc.errors():
        loc = ".".join(str(x) for x in e.get("loc", ()) if x not in ("body", "query", "path", "form"))
        parts.append(f"«{loc or 'richiesta'}»: {_VALIDATION_IT.get(e.get('type', ''), 'valore non valido')}")
    return JSONResponse(status_code=422, content={"detail": "Dati non validi — " + "; ".join(parts),
                                                  "errors": jsonable_encoder(exc.errors())})


@app.exception_handler(NoProviderConfiguredError)
async def _no_provider_configured(request: Request, exc: NoProviderConfiguredError):
    rid = getattr(request.state, "request_id", None)
    return JSONResponse(
        status_code=409,
        content={"detail": "Nessuna chiave LLM configurata per l'organizzazione: aggiungine una in Impostazioni.",
                 "request_id": rid},
        headers={"X-Request-ID": rid} if rid else None,
    )


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


def _saml_enabled() -> bool:
    from app.security import saml
    return saml.enabled()


@app.get("/branding")
def branding() -> dict:
    """Nome e sottotitolo del prodotto (pubblico: servono già nella schermata di accesso).
    Configurabili per installazione con BRAND_NAME / BRAND_TAGLINE, senza ricompilare il frontend.
    `listening` (FEATURE_LISTENING) dice all'interfaccia se mostrare il vecchio prodotto listening;
    `saml` dice se mostrare «Accedi con l'account della Banca»;
    `demo` è falso in produzione (nasconde le scorciatoie da demo, come «Applica subito» sui dizionari)."""
    return {"name": settings.brand_name, "tagline": settings.brand_tagline, "listening": settings.feature_listening,
            "demo": not settings.is_prod, "saml": _saml_enabled()}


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
