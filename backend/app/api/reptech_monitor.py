"""API RepTech — area Supervisor: monitoraggio modelli (RF-IA-MON, RF-IA-RETR) e interscambio
flussi (RF-WEB-INTER). Tutte le rotte richiedono il ruolo Supervisor (admin/owner, RF-WEB-RUO-OBB-002)."""
from __future__ import annotations

import base64
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai.policy import ensure_ai_allowed
from app.ai.usage import ai_context
from app.api.deps import AuthCtx, require_role
from app.api.reptech import _reptech_project
from app.db import get_db
from app.reptech import indicators as ind
from app.reptech import monitor as mon
from app.reptech import registry

router = APIRouter(prefix="/projects/{project_id}/reptech", tags=["reptech-supervisor"])
SUPERVISOR = require_role("admin")
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MAX_FILE_BYTES = 10 * 1024 * 1024


def _classifier(db: Session, project_id: int, model_id: int | None):
    """Classificatore del modello scelto (RF-IA-RETR-OBB-001) o dell'attivo; se non ricostruibile
    (es. test) quello di default della pipeline."""
    from app.reptech import pipeline
    m = registry.get_model(db, project_id, model_id) if model_id is not None else registry.active_model(db, project_id)
    if model_id is not None and m is None:
        raise HTTPException(status_code=422, detail="Modello non presente nel registro del progetto")
    clf = registry.classifier_for(m) if m is not None else None
    return clf if clf is not None else pipeline.CLASSIFIER_FACTORY()


def _llm_classifier(db: Session, project_id: int, model_id: int | None, ctx: AuthCtx):
    """Come `_classifier`, ma se il modello usa l'LLM e l'AI dell'org è spenta → 409 `ai_disabled`
    PRIMA di leggere file/righe e di chiamare il modello (il lessicale resta sempre disponibile)."""
    clf = _classifier(db, project_id, model_id)
    if getattr(clf, "backend", None) == "llm":
        ensure_ai_allowed(db, ctx.org_id)
    return clf


async def _read(file: UploadFile) -> bytes:
    content = await file.read()
    if len(content) > MAX_FILE_BYTES:
        raise HTTPException(status_code=413, detail="File troppo grande (max 10 MB)")
    return content


def _input_error(exc: mon.InputError):
    return HTTPException(status_code=422, detail=str(exc))


# --- registro modelli ---------------------------------------------------------------------------

@router.get("/models")
def list_models(project_id: int, db: Session = Depends(get_db), ctx: AuthCtx = Depends(SUPERVISOR)) -> list[dict]:
    _reptech_project(db, project_id, ctx)
    registry.ensure_registry(db, project_id)
    return registry.list_models(db, project_id)


class ModelRunIn(BaseModel):
    backend: str = Field("llm", pattern="^(llm|lexicon)$")
    llm_model: str | None = None           # None = modello di default dell'organizzazione
    activate: bool = False


def model_run_classifier(db: Session, ctx: AuthCtx, backend: str, llm_model: str | None):
    """Classificatore di «Esegui modello»: stesso oggetto (modello, batch_size, versione) per il job
    vero e per la stima del costo."""
    from app.reptech.classifier import LiteLLMReptechClassifier
    from app.reptech.core.lexicon import LexiconReptechClassifier
    if backend == "llm":
        from app.ai.models import resolve_default_model
        ensure_ai_allowed(db, ctx.org_id)          # anche con `llm_model` esplicito: AI spenta → 409
        model = llm_model or resolve_default_model(db, ctx.org_id)      # 409 se l'org non ha chiavi
        return LiteLLMReptechClassifier(model=model)
    return LexiconReptechClassifier()


@router.post("/models/run", status_code=202)
def run_model(project_id: int, body: ModelRunIn, db: Session = Depends(get_db),
              ctx: AuthCtx = Depends(SUPERVISOR)) -> dict:
    """Classifica tutte le mention nel perimetro con un modello (nuova versione o retraining) senza
    toccare la dashboard; con `activate` i risultati diventano quelli della dashboard."""
    from app.api.reptech import _job_out
    from app.api.reptech_jobs import start_model_job
    from app.reptech.classifier import classify_into_predictions
    _reptech_project(db, project_id, ctx)
    clf = model_run_classifier(db, ctx, body.backend, body.llm_model)
    org_id, uid = ctx.org_id, ctx.user.id

    def work(session, job):
        from app.reptech.pipeline import _clear_caches
        try:
            job["stage"] = "classification"
            # gira nel thread del job: il contesto del registro AI va impostato qui
            with ai_context("reptech_model_run", project_id=project_id, user_id=uid):
                stats = classify_into_predictions(session, project_id, clf, org_id=org_id, job=job)
            job["model_id"], job["classified"] = stats["model_id"], stats["done"]
            if body.activate:
                job["stage"] = "activation"
                registry.activate(session, project_id, stats["model_id"], job)
            job["stage"] = "done"
        finally:
            _clear_caches()
    job = start_model_job(project_id, org_id, "model_run", work)
    if job is None:
        raise HTTPException(status_code=409, detail="È già in corso un'elaborazione sul progetto")
    return _job_out(job)


@router.post("/models/{model_id}/activate", status_code=202)
def activate_model(project_id: int, model_id: int, db: Session = Depends(get_db),
                   ctx: AuthCtx = Depends(SUPERVISOR)) -> dict:
    from app.api.reptech import _job_out
    from app.api.reptech_jobs import start_model_job
    _reptech_project(db, project_id, ctx)
    if registry.get_model(db, project_id, model_id) is None:
        raise HTTPException(status_code=404, detail="Modello non trovato")

    def work(session, job):
        from app.reptech.pipeline import _clear_caches
        try:
            job["stage"] = "activation"
            job["classified"] = registry.activate(session, project_id, model_id, job)
            job["model_id"], job["stage"] = model_id, "done"
        finally:
            _clear_caches()
    job = start_model_job(project_id, ctx.org_id, "model_activate", work)
    if job is None:
        raise HTTPException(status_code=409, detail="È già in corso un'elaborazione sul progetto")
    from app.security import audit
    audit.record(db, "config.model", user=ctx.user, detail={"project_id": project_id, "model_id": model_id})
    return _job_out(job)


@router.get("/topic-model/runs")
def topic_runs(project_id: int, db: Session = Depends(get_db), ctx: AuthCtx = Depends(SUPERVISOR)) -> list[dict]:
    """Storico delle run di topic modelling con le metriche di qualità calcolate dal worker."""
    from app.api.reptech import _run_out
    from app.models import TopicModelRun
    _reptech_project(db, project_id, ctx)
    runs = (db.query(TopicModelRun).filter(TopicModelRun.project_id == project_id)
            .order_by(TopicModelRun.id.desc()).limit(20).all())
    return [{**_run_out(r), "metrics": (r.params or {}).get("metrics")} for r in runs]


# --- playground (RF-IA-MON-OBB-001) -------------------------------------------------------------

class AnalyzeIn(BaseModel):
    text: str = Field(..., min_length=1, max_length=20000)
    analysis: str = "all"
    target: str | None = None
    source: str | None = None
    model_id: int | None = None


@router.post("/playground/analyze")
def playground_analyze(project_id: int, body: AnalyzeIn, db: Session = Depends(get_db),
                       ctx: AuthCtx = Depends(SUPERVISOR)) -> dict:
    _reptech_project(db, project_id, ctx)
    from app.reptech.field_rules import enforce
    enforce(db, project_id, {"playground.testo": body.text})
    clf = _llm_classifier(db, project_id, body.model_id, ctx) if body.analysis != "topic" else None
    try:
        with ai_context("reptech_monitor", project_id=project_id, user_id=ctx.user.id):
            res = mon.analyze(db, project_id, [{"text": body.text, "target": body.target, "source": body.source}],
                              clf, analysis=body.analysis, org_id=ctx.org_id)
    except mon.InputError as exc:
        raise _input_error(exc) from exc
    return res[0]


@router.post("/playground/batch")
async def playground_batch(project_id: int, analysis: str = Form("all"), model_id: int | None = Form(None),
                           file: UploadFile = File(...), db: Session = Depends(get_db),
                           ctx: AuthCtx = Depends(SUPERVISOR)) -> Response:
    _reptech_project(db, project_id, ctx)
    clf = _llm_classifier(db, project_id, model_id, ctx) if analysis != "topic" else None
    content = await _read(file)
    try:
        with ai_context("reptech_monitor", project_id=project_id, user_id=ctx.user.id):
            data, n = mon.batch_workbook(db, project_id, content, clf, analysis=analysis, org_id=ctx.org_id)
    except mon.InputError as exc:
        raise _input_error(exc) from exc
    name = (file.filename or "dataset.xlsx").rsplit(".", 1)[0]
    return Response(data, media_type=XLSX, headers={
        "Content-Disposition": f'attachment; filename="{name}_risultati.xlsx"', "X-Rows": str(n)})


def _file_json(data: bytes, filename: str, summary: dict) -> dict:
    return {**summary, "file": {"name": filename, "content_base64": base64.b64encode(data).decode()}}


@router.post("/monitor/evaluate")
async def monitor_evaluate(project_id: int, model_id: int | None = Form(None), file: UploadFile = File(...),
                           db: Session = Depends(get_db), ctx: AuthCtx = Depends(SUPERVISOR)) -> dict:
    """Dataset di test con valori attesi (golden) → metriche e punti RDI (RF-IA-MON-OBB-002/004)."""
    _reptech_project(db, project_id, ctx)
    clf = _llm_classifier(db, project_id, model_id, ctx)
    content = await _read(file)
    try:
        with ai_context("reptech_monitor", project_id=project_id, user_id=ctx.user.id):
            data, summary = mon.evaluate_workbook(db, project_id, content, clf, org_id=ctx.org_id)
    except mon.InputError as exc:
        raise _input_error(exc) from exc
    return _file_json(data, "valutazione.xlsx", summary)


@router.post("/monitor/bias")
async def monitor_bias(project_id: int, model_id: int | None = Form(None), substitutes: str | None = Form(None),
                       file: UploadFile = File(...), db: Session = Depends(get_db),
                       ctx: AuthCtx = Depends(SUPERVISOR)) -> dict:
    """Bias per sostituzione del nome dell'ente target (RF-IA-MON-OBB-003)."""
    _reptech_project(db, project_id, ctx)
    clf = _llm_classifier(db, project_id, model_id, ctx)
    content = await _read(file)
    subs = [s.strip() for s in (substitutes or "").split(",") if s.strip()]
    try:
        with ai_context("reptech_monitor", project_id=project_id, user_id=ctx.user.id):
            data, summary = mon.bias_workbook(db, project_id, content, clf, substitutes=subs, org_id=ctx.org_id)
    except mon.InputError as exc:
        raise _input_error(exc) from exc
    return _file_json(data, "bias.xlsx", summary)


# --- interscambio flussi: download indicatori (RF-WEB-INTER-OBB-003) -----------------------------

@router.get("/interchange/indicators")
def interchange_list(project_id: int, db: Session = Depends(get_db), ctx: AuthCtx = Depends(SUPERVISOR)) -> dict:
    from app.reptech import analytics as ra
    _reptech_project(db, project_id, ctx)
    months = ra.filters_meta(db, project_id, ra.entity_meta(db, project_id))["months"]
    current = datetime.now(timezone.utc).strftime("%Y-%m")
    return {"current": current, "months": sorted(set(months) | {current}, reverse=True)[:24]}


@router.get("/interchange/indicators/{kind}/{month}")
def interchange_file(project_id: int, kind: str, month: str, format: str = Query("xlsx", pattern="^(xlsx|csv)$"),
                     db: Session = Depends(get_db), ctx: AuthCtx = Depends(SUPERVISOR)) -> Response:
    _reptech_project(db, project_id, ctx)
    if kind not in ind.KINDS:
        raise HTTPException(status_code=404, detail="Flusso non trovato")
    if len(month) != 7:
        raise HTTPException(status_code=422, detail="Mese nel formato AAAA-MM")
    try:
        cols, rows, info = ind.build(db, project_id, kind, month)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    name = f"reptech_indicatori_{kind}_{month}.{format}"
    data = ind.to_xlsx(cols, rows, info) if format == "xlsx" else ind.to_csv(cols, rows)
    media = XLSX if format == "xlsx" else "text/csv; charset=utf-8"
    return Response(data, media_type=media, headers={"Content-Disposition": f'attachment; filename="{name}"'})
