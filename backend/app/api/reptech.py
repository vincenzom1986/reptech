"""API RepTech: dizionari (interscambio flussi), arricchimento, sezioni della dashboard."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.analytics import _panel_cache_key, _require_project
from app.api.deps import AuthCtx, get_current_user, require_role
from app.config import settings
from app.db import get_db
from app.metrics import graph_cache
from app.models import DictionaryUpload, Project
from app.reptech import analytics as ra
from app.reptech import dictionaries_store as ds
from app.reptech.pairs import row_key

router = APIRouter(prefix="/projects/{project_id}/reptech", tags=["reptech"])

MAX_NOTE = 200
MAX_DICT_BYTES = 20 * 1024 * 1024


def _reptech_project(db: Session, project_id: int, ctx: AuthCtx) -> Project:
    project = _require_project(db, project_id, ctx)      # 404 cross-org
    if project.kind != "reptech":
        raise HTTPException(status_code=409, detail="Funzione disponibile solo per i progetti RepTech")
    return project


def on_dictionary_changed(project_id: int, org_id: int | None) -> None:
    """Hook: un dizionario valido è stato caricato/rimosso → va ricalcolato l'arricchimento."""
    from app.api.reptech_jobs import start_enrichment_background
    start_enrichment_background(project_id, org_id)


def _upload_out(u: DictionaryUpload, today) -> dict:
    return {
        "id": u.id, "kind": u.kind, "filename": u.filename, "note": u.note, "user": u.user_label,
        "uploaded_at": u.uploaded_at.replace(tzinfo=None).isoformat() if u.uploaded_at else None,
        "effective_from": u.effective_from.isoformat(), "status": u.status, "errors": u.errors or [],
        "applied_now": u.applied_now, "deleted": u.deleted_at is not None,
        "can_delete": ds.can_delete(u),
        "in_force": u.status == "valid" and u.deleted_at is None and u.effective_from <= today,
    }


@router.post("/dictionaries", status_code=201)
async def upload_dictionary(
    project_id: int,
    kind: str = Form(...),
    note: str | None = Form(None),
    apply_now: bool = Form(False),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(require_role("admin")),
) -> dict:
    _reptech_project(db, project_id, ctx)
    if apply_now and settings.is_prod:
        raise HTTPException(status_code=403, detail="«Applica subito» esiste solo negli ambienti di demo")
    if kind not in ds.KINDS:
        raise HTTPException(status_code=422, detail=f"kind deve essere uno di {list(ds.KINDS)}")
    if note:
        from app.reptech.field_rules import enforce
        enforce(db, project_id, {"dizionari.nota": note})
    if note and len(note) > MAX_NOTE:
        raise HTTPException(status_code=422, detail=f"Le note non possono superare {MAX_NOTE} caratteri")
    content = await file.read()
    if len(content) > MAX_DICT_BYTES:
        raise HTTPException(status_code=413, detail="File troppo grande")
    user = ctx.user
    up = ds.store_upload(db, project_id, kind, file.filename or "dizionario.json", content, note,
                         user.id if user else None, apply_now=apply_now,
                         user_label=(user.name or user.email) if user else None)
    from app.security import audit
    audit.record(db, "config.dictionary", user=ctx.user, outcome="ok" if up.status == "valid" else "fail",
                 detail={"project_id": project_id, "kind": kind, "upload_id": up.id, "status": up.status,
                         "file": file.filename, "apply_now": apply_now})
    if up.status == "valid":
        on_dictionary_changed(project_id, ctx.org_id)
    return _upload_out(up, datetime.now(timezone.utc).date())


@router.get("/dictionaries")
def list_dictionaries(project_id: int, kind: str | None = Query(None), db: Session = Depends(get_db),
                      ctx: AuthCtx = Depends(require_role("admin"))) -> list[dict]:
    """Log dei caricamenti (sezione Interscambio flussi: solo Supervisor, RF-WEB-INTER-OBB-001)."""
    _reptech_project(db, project_id, ctx)
    q = db.query(DictionaryUpload).filter(DictionaryUpload.project_id == project_id)
    if kind:
        q = q.filter(DictionaryUpload.kind == kind)
    uploads = q.order_by(DictionaryUpload.uploaded_at.desc(), DictionaryUpload.id.desc()).all()
    today = datetime.now(timezone.utc).date()
    return [_upload_out(u, today) for u in uploads]


def _get_upload(db: Session, project_id: int, upload_id: int) -> DictionaryUpload:
    up = db.get(DictionaryUpload, upload_id)
    if up is None or up.project_id != project_id:
        raise HTTPException(status_code=404, detail="Caricamento non trovato")
    return up


@router.get("/dictionaries/{upload_id}/file")
def download_dictionary(project_id: int, upload_id: int, db: Session = Depends(get_db),
                        ctx: AuthCtx = Depends(require_role("admin"))) -> Response:
    _reptech_project(db, project_id, ctx)
    up = _get_upload(db, project_id, upload_id)
    return Response(up.content, media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="{up.filename}"'})


@router.delete("/dictionaries/{upload_id}", status_code=204)
def delete_dictionary(project_id: int, upload_id: int, db: Session = Depends(get_db),
                      ctx: AuthCtx = Depends(require_role("admin"))) -> None:
    _reptech_project(db, project_id, ctx)
    up = _get_upload(db, project_id, upload_id)
    if not ds.can_delete(up):
        raise HTTPException(status_code=409,
                            detail="Cancellazione consentita solo entro il giorno 10 e prima dell'entrata in vigore")
    up.deleted_at = datetime.now(timezone.utc)
    db.commit()
    from app.security import audit
    audit.record(db, "config.dictionary", user=ctx.user,
                 detail={"project_id": project_id, "upload_id": upload_id, "action": "delete"})
    if up.status == "valid":
        on_dictionary_changed(project_id, ctx.org_id)


# --- arricchimento -------------------------------------------------------------------------

@router.post("/enrich", status_code=202)
def start_enrich(project_id: int, db: Session = Depends(get_db),
                 ctx: AuthCtx = Depends(require_role("admin"))) -> dict:
    """Ricalcola l'arricchimento (enti, sentiment/topic, interlocuzioni). Riservato al Supervisor:
    la classificazione usa l'LLM configurato per l'organizzazione (costo). È l'unico avvio che valuta
    anche le coppie arretrate dei contenuti già classificati (D15)."""
    from app.api.reptech_jobs import start_enrichment_background
    _reptech_project(db, project_id, ctx)
    job = start_enrichment_background(project_id, ctx.org_id, backlog=True)    # anche le arretrate (D15)
    return _job_out(job)


@router.get("/enrich/status")
def enrich_status(project_id: int, db: Session = Depends(get_db),
                  ctx: AuthCtx = Depends(get_current_user)) -> dict:
    from app.api.reptech_jobs import _JOBS
    _reptech_project(db, project_id, ctx)
    job = _JOBS.get(project_id)
    return _job_out(job) if job else {"status": "idle"}


def _job_out(job: dict) -> dict:
    return {k: job.get(k) for k in ("status", "kind", "stage", "total", "done", "failed", "classified", "excluded",
                                    "warning", "error", "model_id")}


# --- parametri del motore ------------------------------------------------------------------

def _params_out(db: Session, project_id: int, ctx: AuthCtx) -> dict:
    from app.reptech import params as rp
    row = rp.get_row(db, project_id)
    saved, used = rp.load(db, project_id), rp.applied(db, project_id)
    return {"params": saved, "defaults": rp.defaults(), "limits": rp.limits(),
            # valori con cui i dati sono stati calcolati l'ultima volta; se i dati vanno ricalcolati
            # (regole del motore, parametri, elenco degli account non privati) serve «Ricalcola»
            "applied": used, **rp.pending_out(db, project_id),
            "updated_by": row.updated_by if row else None,
            "updated_at": row.updated_at.replace(tzinfo=None).isoformat(timespec="seconds")
            if row and row.updated_at else None,
            "editable": ctx.role in ("admin", "owner")}


@router.get("/params")
def get_params(project_id: int, db: Session = Depends(get_db), ctx: AuthCtx = Depends(get_current_user)) -> dict:
    """Parametri del motore del progetto (finestre di tempo): li legge chiunque veda il progetto."""
    _reptech_project(db, project_id, ctx)
    return _params_out(db, project_id, ctx)


@router.put("/params")
def put_params(project_id: int, body: dict, db: Session = Depends(get_db),
               ctx: AuthCtx = Depends(require_role("admin"))) -> dict:
    """Modifica dei parametri (solo RepTech Supervisor), evento `config.reptech_params`. Si possono
    inviare anche solo alcuni parametri; i dati cambiano al «Ricalcola» successivo."""
    from app.reptech import params as rp
    from app.security import audit
    _reptech_project(db, project_id, ctx)
    if not body:
        raise HTTPException(status_code=422, detail="Nessun parametro da salvare")
    try:
        before, after = rp.save(db, project_id, body, (ctx.user.name or ctx.user.email) if ctx.user else None)
    except rp.ParamError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    audit.record(db, "config.reptech_params", user=ctx.user,
                 detail={"project_id": project_id, "params": after, "before": before})
    return _params_out(db, project_id, ctx)


# --- account non privati ----------------------------------------------------------------------

def _who(ctx: AuthCtx) -> str | None:
    return (ctx.user.name or ctx.user.email) if ctx.user else None


def _account_out(a) -> dict:
    from app.reptech import non_private as npa
    return {"id": a.id, "channel": a.channel, "handle": a.handle, "category": a.category,
            "category_label": npa.CATEGORIES.get(a.category, a.category), "note": a.note,
            "created_by": a.created_by,
            "created_at": a.created_at.replace(tzinfo=None).isoformat(timespec="seconds") if a.created_at else None}


def _accounts_out(db: Session, project_id: int, ctx: AuthCtx) -> dict:
    from app.reptech import non_private as npa
    from app.reptech import params as rp
    return {"items": [_account_out(a) for a in npa.list_accounts(db, project_id)],
            "categories": [{"id": k, "label": v} for k, v in npa.CATEGORIES.items()],
            "editable": ctx.role in ("admin", "owner"), **rp.pending_out(db, project_id)}


@router.get("/non-private-accounts")
def list_non_private_accounts(project_id: int, db: Session = Depends(get_db),
                              ctx: AuthCtx = Depends(get_current_user)) -> dict:
    """Account che il Supervisore ha dichiarato «non privati» per il progetto (fonte + account,
    categoria). Li legge chiunque veda il progetto, come i parametri del motore."""
    _reptech_project(db, project_id, ctx)
    return _accounts_out(db, project_id, ctx)


@router.post("/non-private-accounts", status_code=201)
def add_non_private_account(project_id: int, body: dict, db: Session = Depends(get_db),
                            ctx: AuthCtx = Depends(require_role("admin"))) -> dict:
    """Aggiunta di una voce (solo RepTech Supervisor), evento `config.non_private_accounts`. I dati
    cambiano al «Ricalcola» successivo."""
    from app.reptech import non_private as npa
    from app.security import audit
    _reptech_project(db, project_id, ctx)
    try:
        a = npa.add(db, project_id, body.get("channel"), body.get("handle"), body.get("category"),
                    body.get("note"), _who(ctx))
    except npa.DuplicateAccount as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except npa.NonPrivateError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    out = _account_out(a)
    audit.record(db, "config.non_private_accounts", user=ctx.user,
                 detail={"project_id": project_id, "action": "add", "channel": out["channel"],
                         "handle": out["handle"], "category": out["category"]})
    return out


@router.post("/non-private-accounts/import")
async def import_non_private_accounts(project_id: int, file: UploadFile = File(...), db: Session = Depends(get_db),
                                      ctx: AuthCtx = Depends(require_role("admin"))) -> dict:
    """Caricamento da CSV (colonne fonte, account, categoria, nota). Le righe valide si aggiungono,
    quelle non valide tornano con riga e motivo, i doppioni si ignorano e si contano."""
    from app.reptech import non_private as npa
    from app.security import audit
    _reptech_project(db, project_id, ctx)
    content = await file.read()
    if len(content) > npa.MAX_CSV_BYTES:
        raise HTTPException(status_code=413, detail="File troppo grande")
    try:
        res = npa.import_csv(db, project_id, content, _who(ctx))
    except npa.NonPrivateError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    audit.record(db, "config.non_private_accounts", user=ctx.user,
                 detail={"project_id": project_id, "action": "import", "file": file.filename,
                         "added": res["added"], "duplicates": res["duplicates"], "invalid": len(res["invalid"])})
    return {**res, **_accounts_out(db, project_id, ctx)}


@router.delete("/non-private-accounts/{account_id}", status_code=204)
def delete_non_private_account(project_id: int, account_id: int, db: Session = Depends(get_db),
                               ctx: AuthCtx = Depends(require_role("admin"))) -> None:
    from app.reptech import non_private as npa
    from app.security import audit
    _reptech_project(db, project_id, ctx)
    a = npa.remove(db, project_id, account_id)
    if a is None:
        raise HTTPException(status_code=404, detail="Voce non trovata")
    audit.record(db, "config.non_private_accounts", user=ctx.user,
                 detail={"project_id": project_id, "action": "remove", "channel": a.channel, "handle": a.handle,
                         "category": a.category})


# --- sezioni della dashboard -----------------------------------------------------------------

def filters_dep(
    period: str | None = Query(None, description="AAAA oppure AAAA-MM"),
    entities: list[str] = Query(default=[]),
    categories: list[str] = Query(default=[]),
    topics: list[str] = Query(default=[]),
    sentiments: list[str] = Query(default=[]),
    score_min: float | None = Query(None, ge=-1, le=1),
    score_max: float | None = Query(None, ge=-1, le=1),
    channels: list[str] = Query(default=[]),
    langs: list[str] = Query(default=[]),
    model: int | None = Query(None, description="id del modello del registro (RF-IA-RETR-OBB-001)"),
) -> ra.ReptechFilters:
    f = ra.ReptechFilters(period=period or None, entities=tuple(entities), categories=tuple(categories),
                          topics=tuple(topics), sentiments=tuple(sentiments), score_min=score_min,
                          score_max=score_max, channels=tuple(channels), langs=tuple(langs), model=model)
    try:
        f.validate()
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return f


def checked_filters(project_id: int, f: ra.ReptechFilters = Depends(filters_dep),
                    db: Session = Depends(get_db)) -> ra.ReptechFilters:
    """Filtri + controlli configurati dal Supervisor sui campi compilati (RNF-ACC-OBB-005)."""
    from app.reptech.field_rules import enforce
    vals = {}
    if f.score_min is not None:
        vals["filtri.score_min"] = f.score_min
    if f.score_max is not None:
        vals["filtri.score_max"] = f.score_max
    if vals:
        enforce(db, project_id, vals)
    return f


def _check_model(db: Session, project_id: int, f: ra.ReptechFilters) -> None:
    from app.reptech.registry import get_model
    if f.model is not None and get_model(db, project_id, f.model) is None:
        raise HTTPException(status_code=422, detail="Modello non presente nel registro del progetto")


def _cached(db: Session, endpoint: str, project_id: int, f: ra.ReptechFilters, compute, *extra):
    _check_model(db, project_id, f)
    key = _panel_cache_key(db, f"reptech-{endpoint}", project_id, None, f, *extra)
    hit = graph_cache.panels.get(key)
    if hit is not None:
        return {**hit} if isinstance(hit, dict) else list(hit)
    value = compute()
    graph_cache.panels.put(key, value)
    return value


def _load(db: Session, project_id: int, f: ra.ReptechFilters):
    meta = ra.entity_meta(db, project_id)
    rows = ra.fetch_rows(db, project_id, f, meta)
    inter = ra.fetch_interlocutions(db, project_id, {row_key(r) for r in rows})   # per coppia (D3)
    return rows, inter, meta


def _run_ver(db: Session, project_id: int) -> int:
    """Id dell'ultima run di topic modelling riuscita: nella chiave di cache perché il worker ML
    aggiorna le assegnazioni in un altro processo (count invariato → la cache non lo saprebbe)."""
    from app.reptech.topic_model import active_run
    run = active_run(db, project_id)
    return run.id if run else 0


def _period_year(f: ra.ReptechFilters) -> int | None:
    return int(f.period[:4]) if f.period else None


@router.get("/filters-meta")
def reptech_filters_meta(project_id: int, db: Session = Depends(get_db),
                         ctx: AuthCtx = Depends(get_current_user)) -> dict:
    _reptech_project(db, project_id, ctx)
    return ra.filters_meta(db, project_id, ra.entity_meta(db, project_id))


@router.get("/home")
def reptech_home(project_id: int, f: ra.ReptechFilters = Depends(checked_filters), db: Session = Depends(get_db),
                 ctx: AuthCtx = Depends(get_current_user)) -> dict:
    _reptech_project(db, project_id, ctx)

    def compute():
        rows, inter, meta = _load(db, project_id, f)
        return ra.home(rows, inter, meta, ra.latest_stats(db, project_id, _period_year(f)))
    return _cached(db, "home", project_id, f, compute)


@router.get("/social")
def reptech_social(project_id: int, f: ra.ReptechFilters = Depends(checked_filters), db: Session = Depends(get_db),
                   ctx: AuthCtx = Depends(get_current_user)) -> dict:
    _reptech_project(db, project_id, ctx)

    def compute():
        from app.reptech.topic_model import general_topics
        rows, inter, meta = _load(db, project_id, f)
        hist, in_scope = _history(db, project_id, f, meta, rows)
        out = ra.social(rows, inter, general_topics(db, project_id)["post"],
                        ra.detect_social_anomalies(hist, meta, in_scope),
                        ra.entity_replies_to_private(db, project_id, rows, inter))
        for block in (out["posts"]["authors"], out["interlocutions"]["authors"]):
            for a in block["top"]:
                a["entity_names"] = [meta.get(k, {}).get("name", k) for k in a["entities"]]
        return out
    return _cached(db, "social", project_id, f, compute, _run_ver(db, project_id))


def _history(db: Session, project_id: int, f: ra.ReptechFilters, meta: dict, rows):
    """Anomalie: servono i mesi precedenti al periodo scelto → storia senza filtro di periodo,
    anomalie poi ristrette ai mesi del periodo."""
    if not f.period:
        return rows, None
    hist = ra.fetch_rows(db, project_id, ra.ReptechFilters(**{**f.__dict__, "period": None}), meta)
    return hist, {ra._month(r.published_at) for r in rows if r.published_at} or {f.period[:7]}


@router.get("/news")
def reptech_news(project_id: int, f: ra.ReptechFilters = Depends(checked_filters), db: Session = Depends(get_db),
                 ctx: AuthCtx = Depends(get_current_user)) -> dict:
    """Sezione news database (RF-WEB-DASH-NEWS-OBB-001…004) + anomalie (RF-NEWS-QUAN-002)."""
    _reptech_project(db, project_id, ctx)

    def compute():
        from app.reptech.topic_model import general_topics
        meta = ra.entity_meta(db, project_id)
        rows = ra.fetch_rows(db, project_id, f, meta)
        hist, in_scope = _history(db, project_id, f, meta, rows)
        anomalies = ra.detect_anomalies([r for r in hist if r.source_type == "news"], meta, in_scope)
        return ra.news(rows, general_topics(db, project_id)["news"], anomalies)
    return _cached(db, "news", project_id, f, compute, _run_ver(db, project_id))


@router.get("/annual")
def reptech_annual(project_id: int, year: int | None = Query(None, ge=2000, le=2100),
                   f: ra.ReptechFilters = Depends(checked_filters), db: Session = Depends(get_db),
                   ctx: AuthCtx = Depends(get_current_user)) -> dict:
    """Vista annuale (RF-WEB-DASH-VIS-OBB-001…004): anno scelto e i due precedenti."""
    from app.reptech.annual import annual
    _reptech_project(db, project_id, ctx)
    if f.topics or f.sentiments or f.period:
        raise HTTPException(status_code=422, detail="La vista annuale si filtra per anno, ente, categoria, fonte e lingua")
    return _cached(db, "annual", project_id, f, lambda: annual(db, project_id, f, year), year,
                   _stats_ver(db, project_id))


def _stats_ver(db: Session, project_id: int) -> int:
    """Le statistiche della Banca arrivano coi caricamenti del Dizionario Enti e possono essere
    aggiornate SUL POSTO (stesso ente e anno: né count né id cambiano) → versione = ultimo upload."""
    from sqlalchemy import func
    return db.query(func.max(DictionaryUpload.id)).filter(DictionaryUpload.project_id == project_id,
                                                         DictionaryUpload.kind == "enti").scalar() or 0


@router.get("/comparison")
def reptech_comparison(project_id: int, f: ra.ReptechFilters = Depends(checked_filters), db: Session = Depends(get_db),
                       ctx: AuthCtx = Depends(get_current_user)) -> dict:
    _reptech_project(db, project_id, ctx)

    def compute():
        rows = ra.fetch_rows(db, project_id, f, ra.entity_meta(db, project_id))
        return ra.comparison(rows)
    return _cached(db, "comparison", project_id, f, compute)


@router.get("/topics/{topic_id}")
def reptech_topic_detail(project_id: int, topic_id: str, f: ra.ReptechFilters = Depends(checked_filters),
                         db: Session = Depends(get_db), ctx: AuthCtx = Depends(get_current_user)) -> dict:
    """Approfondimento su un ambito di tutela (RF-WEB-DASH-HOME-OBB-005)."""
    _reptech_project(db, project_id, ctx)
    ft = ra.ReptechFilters(**{**f.__dict__, "topics": ()})

    def compute():
        meta = ra.entity_meta(db, project_id)
        out = ra.topic_detail(ra.fetch_rows(db, project_id, ft, meta), topic_id, meta)
        out["name"] = ra.topic_names(db, project_id).get(topic_id, topic_id)
        return out
    return _cached(db, "topic", project_id, ft, compute, topic_id)


# --- topic modelling (worker ML) ---------------------------------------------------------------

def _run_out(run) -> dict | None:
    if run is None:
        return None

    def iso(dt):
        return dt.replace(tzinfo=None).isoformat() if dt else None
    return {"id": run.id, "status": run.status, "model_version": run.model_version, "n_docs": run.n_docs,
            "error": run.error, "requested_by": run.requested_by, "created_at": iso(run.created_at),
            "started_at": iso(run.started_at), "finished_at": iso(run.finished_at)}


@router.get("/topic-model")
def topic_model_status(project_id: int, db: Session = Depends(get_db),
                       ctx: AuthCtx = Depends(get_current_user)) -> dict:
    from app.reptech.topic_model import active_run, general_topics, latest_run
    _reptech_project(db, project_id, ctx)
    topics = general_topics(db, project_id)
    return {"latest": _run_out(latest_run(db, project_id)), "active": _run_out(active_run(db, project_id)),
            "topics": {s: len(v) for s, v in topics.items()}}


@router.post("/topic-model", status_code=202)
def topic_model_enqueue(project_id: int, db: Session = Depends(get_db),
                        ctx: AuthCtx = Depends(require_role("admin"))) -> dict:
    """Accoda il ricalcolo dei topic generali: lo esegue il worker ML (Supervisor)."""
    from app.reptech.topic_model import enqueue_run
    _reptech_project(db, project_id, ctx)
    user = ctx.user
    return _run_out(enqueue_run(db, project_id, requested_by=(user.name or user.email) if user else None))


@router.get("/entities")
def reptech_entities(project_id: int, f: ra.ReptechFilters = Depends(checked_filters), db: Session = Depends(get_db),
                     ctx: AuthCtx = Depends(get_current_user)) -> list[dict]:
    _reptech_project(db, project_id, ctx)

    def compute():
        rows, inter, meta = _load(db, project_id, f)
        return ra.entities_table(rows, inter, meta)
    return _cached(db, "entities", project_id, f, compute)


@router.get("/entities/{entity_key}")
def reptech_entity_card(project_id: int, entity_key: str, f: ra.ReptechFilters = Depends(checked_filters),
                        db: Session = Depends(get_db), ctx: AuthCtx = Depends(get_current_user)) -> dict:
    """Scheda ente (RF-WEB-DASH-GEN-OBB-003): le sezioni filtrate su quel solo ente + anagrafica."""
    _reptech_project(db, project_id, ctx)
    meta = ra.entity_meta(db, project_id)
    if entity_key not in meta:
        raise HTTPException(status_code=404, detail="Ente non presente nel Dizionario Enti")
    fe = ra.ReptechFilters(**{**f.__dict__, "entities": (entity_key,), "categories": ()})

    def compute():
        rows, inter, _ = _load(db, project_id, fe)
        stats = ra.latest_stats(db, project_id, _period_year(fe))
        return {"entity": meta[entity_key], "stats": stats.get(entity_key),
                "home": ra.home(rows, inter, meta, stats), "social": ra.social(rows, inter, replies_to_private=ra.entity_replies_to_private(db, project_id, rows, inter))}
    return _cached(db, "entity", project_id, fe, compute)


MENTION_KINDS = ("posts", "interlocutions", "articles", "entity_posts", "all")
MENTION_ORDERS = ("date", "sentiment")


@router.get("/mentions")
def reptech_mentions(project_id: int, response: Response, f: ra.ReptechFilters = Depends(checked_filters),
                     kind: str = Query("posts"), limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0),
                     order: str = Query("date"), keyword: str | None = Query(None),
                     general_topic: int | None = Query(None),
                     search: str | None = Query(None, description="ricerca libera nel testo e nel titolo"),
                     db: Session = Depends(get_db), ctx: AuthCtx = Depends(get_current_user)) -> list[dict]:
    """Testo completo dei contenuti che soddisfano i criteri (RF-WEB-DASH-SOC-OBB-010, NEWS-OBB-005).

    Una voce per contenuto (D11): un contenuto compare se almeno una delle sue valutazioni (righe di
    `fetch_rows`, una per coppia contenuto + ente) corrisponde ai filtri; `X-Total-Count` conta i
    contenuti e la paginazione è sui contenuti distinti. `evaluations` ha una scheda per ente valutato,
    ciascuna con la sua interlocuzione; i campi di primo livello restano quelli dell'ente principale."""
    from app.models import Interlocution, Mention, MentionEnrichment
    _reptech_project(db, project_id, ctx)
    if kind not in MENTION_KINDS:
        raise HTTPException(status_code=422, detail=f"kind deve essere uno di {list(MENTION_KINDS)}")
    if order not in MENTION_ORDERS:
        raise HTTPException(status_code=422, detail=f"order deve essere uno di {list(MENTION_ORDERS)}")
    _check_model(db, project_id, f)
    meta = ra.entity_meta(db, project_id)
    rows = ra.fetch_rows(db, project_id, f, meta)
    sel = {
        "posts": lambda r: r.source_type == "post" and r.author_role == "utente",
        "interlocutions": lambda r: r.source_type == "post" and r.author_role == "utente" and r.is_interlocution,
        "articles": lambda r: r.source_type == "news",
        "entity_posts": lambda r: r.source_type == "post" and r.author_role == "ente",
        "all": lambda r: True,
    }[kind]
    found = None
    if search is not None:
        from app.reptech.field_rules import enforce
        enforce(db, project_id, {"contenuti.ricerca": search})       # RNF-ACC-OBB-005
        if search.strip():
            like = "%" + search.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            found = {i for (i,) in db.query(Mention.id).filter(
                Mention.project_id == project_id,
                or_(Mention.text.ilike(like, escape="\\"), Mention.title.ilike(like, escape="\\")))}
    kw = (keyword or "").strip().lower()
    picked = [r for r in rows if sel(r) and (not kw or kw in (r.topic_evidence or []))
              and (general_topic is None or r.topic_general == general_topic)
              and (found is None or r.id in found)]
    # contenuti distinti (D11): prima gli id ordinati e paginati, poi le valutazioni di quegli id
    by_id: dict[int, list] = {}
    for r in picked:
        by_id.setdefault(r.id, []).append(r)
    contents = [v[0] for v in by_id.values()]
    if order == "sentiment":
        # dal più negativo (RF-WEB-DASH-NEWS-OBB-003/004): score crescente, senza score in fondo; un
        # contenuto si colloca con la più negativa delle sue valutazioni che corrispondono ai filtri
        def worst(mid):
            scores = [r.sentiment_score for r in by_id[mid] if r.sentiment_score is not None]
            return min(scores) if scores else None
        key = {mid: worst(mid) for mid in by_id}
        contents.sort(key=lambda r: (key[r.id] is None, key[r.id] or 0, -r.id))
    else:
        contents.sort(key=lambda r: (r.published_at is None, r.published_at), reverse=True)
    response.headers["X-Total-Count"] = str(len(contents))
    page = [r.id for r in contents[offset:offset + limit]]
    if not page:
        return []
    mentions = {m.id: m for m in db.query(Mention).filter(Mention.id.in_(page))}
    enr = {e.mention_id: e for e in db.query(MentionEnrichment).filter(MentionEnrichment.mention_id.in_(page))}
    pred = {}
    if f.model is not None:           # risultati del modello scelto al posto di quelli correnti
        from app.models import MentionPrediction
        pred = {p.mention_id: p for p in db.query(MentionPrediction)
                .filter(MentionPrediction.model_id == f.model, MentionPrediction.mention_id.in_(page))}
    # una interlocuzione per coppia contenuto + ente (D3)
    ils = {(i.mention_id, i.entity_key): i for i in db.query(Interlocution).filter(Interlocution.mention_id.in_(page))}
    # interlocuzione rimasta sul vecchio ente principale (pipeline fermata dopo lo stadio degli enti)
    ils_principal = ra.principal_fallback(db, ils, {(e.mention_id, e.target_entity) for e in enr.values()})
    pairs = _evaluated_pairs(db, project_id, page) if f.model is None else {}
    focus = ra._entity_filter(f, meta) or set()
    resp_ids = [x for i in ils.values() for x in (i.response_mention_id, i.outcome_mention_id) if x]
    responses = {m.id: m for m in db.query(Mention).filter(Mention.id.in_(resp_ids))} if resp_ids else {}
    # chi ha pubblicato il contenuto che dà l'esito, per spiegare gli esiti positivi senza risposta (Q17)
    roles = ra.outcome_roles(db, project_id, ils.values())
    from app.reptech import params as rparams
    response_window_days = rparams.applied(db, project_id)["response_window_days"]

    def iso(dt):
        return dt.replace(tzinfo=None).isoformat() if dt else None

    def interlocution(il):
        if il is None:
            return None
        r = responses.get(il.response_mention_id) if il.response_mention_id else None
        return {
            "response_text": r.text if r else None, "response_at": iso(il.response_at),
            "response_minutes": il.response_minutes, "match_method": il.match_method,
            "outcome": il.outcome, "private_handoff": bool(il.private_handoff),
            "outcome_text": responses[il.outcome_mention_id].text
            if il.outcome_mention_id in responses else None,
            "outcome_at": iso(il.outcome_at),
            # autore del contenuto che dà l'esito: «ente» o «utente» (None senza contenuto)
            "outcome_by": roles.get(il.outcome_mention_id),
            "outcome_note": ra.outcome_note(il, roles.get(il.outcome_mention_id), response_window_days),
            "resolution_minutes": il.resolution_minutes,
            "intervention_at": iso(il.intervention_at), "intervention_minutes": il.intervention_minutes,
            "entity_resolution_minutes": il.entity_resolution_minutes,
            "user_confirmation_minutes": il.user_confirmation_minutes,
            "reiteration": il.reiteration_of is not None,
            "reiteration_same_topic": bool(il.reiteration_same_topic)}

    def card(mid, key, kind, primary, v, topic):
        return {"entity_key": key, "entity_name": meta.get(key, {}).get("name") if key else None,
                "kind": kind, "is_primary": primary,
                "sentiment_class": v.sentiment_class if v else None,
                "sentiment_score": v.sentiment_score if v else None, "topic_primary": topic,
                "tone": v.tone if v else None, "is_interlocution": v.is_interlocution if v else None,
                "interlocution": interlocution(ils.get((mid, key))
                                               or (ils_principal.get((mid, key)) if primary else None))}
    out = []
    for mid in page:
        m, e = mentions[mid], enr.get(mid)
        il = (ils.get((mid, e.target_entity)) or ils_principal.get((mid, e.target_entity))) if e else None
        s = pred.get(mid) if f.model is not None else e
        # una scheda per ente valutato (D11): quella dell'ente principale con la valutazione di primo
        # livello (con `f.model` le predizioni, che esistono solo per l'ente principale, D10), poi le
        # altre coppie valutate dei contenuti degli utenti (D5, D6). Prima l'ente filtrato, se c'è,
        # poi il principale, poi gli altri per chiave
        evaluations = []
        if e is not None:
            evaluations.append(card(mid, e.target_entity, e.mention_kind, True, s, e.topic_primary))
            if e.author_role == "utente":
                evaluations += [card(mid, p.entity_key, p.kind, False, p, p.topic_primary)
                                for p in pairs.get(mid, ()) if p.entity_key != e.target_entity]
        evaluations.sort(key=lambda c: (c["entity_key"] not in focus, not c["is_primary"], c["entity_key"] or ""))
        out.append({
            "id": m.id, "text": m.text, "title": m.title, "url": m.url, "channel": m.channel,
            "language": m.language, "language_origin": e.language_origin if e else None, "author": m.author_handle, "published_at": iso(m.published_at),
            "likes": m.likes, "reposts": m.shares,
            "entity": e.target_entity if e else None,
            "entity_name": meta.get(e.target_entity, {}).get("name") if e else None,
            "mention_kind": e.mention_kind if e else None, "author_role": e.author_role if e else None,
            # autore di un post degli utenti: utente privato oppure no, e perché ("elenco:<categoria>" |
            # "fonte:<tipo>"); per enti e articoli la distinzione non si applica (None)
            "is_private_user": bool(e.is_private_user) if e and e.source_type == "post" and e.author_role == "utente"
            else None,
            "non_private_reason": e.non_private_reason if e else None,
            "sentiment_class": s.sentiment_class if s else None, "sentiment_score": s.sentiment_score if s else None,
            "sentiment_score_method": s.sentiment_score_method if s else None,
            "sentiment_rationale": s.sentiment_rationale if s else None,
            "topic": e.topic_primary if e else None, "topics": (e.topics or []) if e else [],
            "topic_evidence": (e.topic_evidence or []) if e else [],
            "topic_general": e.topic_general if e else None,
            "tone": s.tone if s else None, "tone_confidence": s.tone_confidence if s else None,
            "tone_evidence": (s.tone_evidence or []) if s else [], "tone_source": s.tone_source if s else None,
            "sentiment_refined_from": s.sentiment_refined_from if s else None,
            "interlocution": interlocution(il),
            "evaluations": evaluations,
        })
    return out


def _evaluated_pairs(db: Session, project_id: int, ids: list[int]) -> dict[int, list]:
    """Coppie contenuto + ente valutate (`classified_at` non vuoto, D5) dei contenuti dati, per contenuto."""
    from app.models import MentionEntity
    out: dict[int, list] = {}
    for p in (db.query(MentionEntity).filter(MentionEntity.project_id == project_id, MentionEntity.mention_id.in_(ids),
                                             MentionEntity.classified_at.isnot(None))
              .order_by(MentionEntity.mention_id, MentionEntity.entity_key)):
        out.setdefault(p.mention_id, []).append(p)
    return out


# --- reportistica (RF-WEB-DASH-GEN-OBB-004) ---------------------------------------------------

@router.get("/reports/{kind}")
def reptech_report(project_id: int, kind: str, fmt: str = Query("pdf", alias="format"),
                   entity: str | None = Query(None), year: int | None = Query(None),
                   topic: str | None = Query(None), f: ra.ReptechFilters = Depends(checked_filters),
                   db: Session = Depends(get_db), ctx: AuthCtx = Depends(get_current_user)) -> Response:
    """Report annuale per ente, tematico, periodico, classifica enti — in PDF, XLSX o CSV."""
    from app.reptech import reports as rp
    from app.reptech.field_rules import enforce
    _reptech_project(db, project_id, ctx)
    _check_model(db, project_id, f)
    if year is not None:
        enforce(db, project_id, {"report.anno": year})
    if fmt not in rp.FORMATS:
        raise HTTPException(status_code=422, detail=f"format deve essere uno di {list(rp.FORMATS)}")
    try:
        rep = rp.build(db, project_id, kind, f, entity=entity, year=year, topic=topic)
        body, media = rp.render(rep, fmt)
    except rp.ReportError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    name = f"reptech_{rep.slug}_{datetime.now(timezone.utc):%Y%m%d}.{fmt}"
    return Response(content=body, media_type=media, headers={"Content-Disposition": f'attachment; filename="{name}"'})
