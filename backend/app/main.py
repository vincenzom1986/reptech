from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.config_check import validate_runtime_config
from app.api import projects, ingest, mentions, schema, analytics, output, themes, ask, auth, orgs
from app.api import settings as settings_routes

validate_runtime_config(settings)

app = FastAPI(title="Research.Insight API")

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


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
