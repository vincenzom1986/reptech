from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session
from starlette.responses import JSONResponse

from app.config import settings
from app.config_check import validate_runtime_config
from app.db import get_db
from app.observability import configure_logging, RequestContextMiddleware, install_exception_handlers
from app.api import projects, ingest, mentions, schema, analytics, output, themes, ask, auth, orgs
from app.api import settings as settings_routes

validate_runtime_config(settings)
configure_logging(settings)

app = FastAPI(title="Research.Insight API")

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
app.include_router(settings_routes.router)
app.include_router(auth.router)
app.include_router(orgs.router)

install_exception_handlers(app)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
def ready(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse(status_code=503, content={"status": "not ready"})
    return {"status": "ready"}
