import threading
from contextlib import asynccontextmanager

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
from app.observability import configure_logging, RequestContextMiddleware, install_exception_handlers
from app.api import projects, ingest, mentions, schema, analytics, output, themes, ask, auth, orgs, sentiment, age
from app.api import age_llm
from app.api import reptech as reptech_routes
from app.api import reptech_monitor as reptech_monitor_routes
from app.api import sources as sources_routes
from app.api import settings as settings_routes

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
app.include_router(auth.router)
app.include_router(orgs.router)

install_exception_handlers(app)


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


@app.get("/branding")
def branding() -> dict[str, str]:
    """Nome e sottotitolo del prodotto (pubblico: servono già nella schermata di accesso).
    Configurabili per installazione con BRAND_NAME / BRAND_TAGLINE, senza ricompilare il frontend."""
    return {"name": settings.brand_name, "tagline": settings.brand_tagline}


@app.get("/ready")
def ready(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse(status_code=503, content={"status": "not ready"})
    return {"status": "ready"}
