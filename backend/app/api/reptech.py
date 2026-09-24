"""API RepTech: dizionari (interscambio flussi), arricchimento, sezioni della dashboard."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.analytics import _panel_cache_key, _require_project
from app.api.deps import AuthCtx, get_current_user, require_role
from app.db import get_db
from app.metrics import graph_cache
from app.models import DictionaryUpload, Project
from app.reptech import analytics as ra
from app.reptech import dictionaries_store as ds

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
    if kind not in ds.KINDS:
        raise HTTPException(status_code=422, detail=f"kind deve essere uno di {list(ds.KINDS)}")
    if note and len(note) > MAX_NOTE:
        raise HTTPException(status_code=422, detail=f"Le note non possono superare {MAX_NOTE} caratteri")
    content = await file.read()
    if len(content) > MAX_DICT_BYTES:
        raise HTTPException(status_code=413, detail="File troppo grande")
    user = ctx.user
    up = ds.store_upload(db, project_id, kind, file.filename or "dizionario.json", content, note,
                         user.id if user else None, apply_now=apply_now,
                         user_label=(user.name or user.email) if user else None)
    if up.status == "valid":
        on_dictionary_changed(project_id, ctx.org_id)
    return _upload_out(up, datetime.now(timezone.utc).date())


@router.get("/dictionaries")
def list_dictionaries(project_id: int, kind: str | None = Query(None), db: Session = Depends(get_db),
                      ctx: AuthCtx = Depends(get_current_user)) -> list[dict]:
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
                        ctx: AuthCtx = Depends(get_current_user)) -> Response:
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
    if up.status == "valid":
        on_dictionary_changed(project_id, ctx.org_id)


# --- arricchimento -------------------------------------------------------------------------

@router.post("/enrich", status_code=202)
def start_enrich(project_id: int, db: Session = Depends(get_db),
                 ctx: AuthCtx = Depends(require_role("admin"))) -> dict:
    """Ricalcola l'arricchimento (enti, sentiment/topic, interlocuzioni). Riservato al Supervisor:
    la classificazione usa l'LLM configurato per l'organizzazione (costo)."""
    from app.api.reptech_jobs import start_enrichment_background
    _reptech_project(db, project_id, ctx)
    job = start_enrichment_background(project_id, ctx.org_id)
    return _job_out(job)


@router.get("/enrich/status")
def enrich_status(project_id: int, db: Session = Depends(get_db),
                  ctx: AuthCtx = Depends(get_current_user)) -> dict:
    from app.api.reptech_jobs import _JOBS
    _reptech_project(db, project_id, ctx)
    job = _JOBS.get(project_id)
    return _job_out(job) if job else {"status": "idle"}


def _job_out(job: dict) -> dict:
    return {k: job.get(k) for k in ("status", "stage", "total", "done", "failed", "classified", "warning",
                                    "error")}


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
) -> ra.ReptechFilters:
    f = ra.ReptechFilters(period=period or None, entities=tuple(entities), categories=tuple(categories),
                          topics=tuple(topics), sentiments=tuple(sentiments), score_min=score_min,
                          score_max=score_max, channels=tuple(channels), langs=tuple(langs))
    try:
        f.validate()
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return f


def _cached(db: Session, endpoint: str, project_id: int, f: ra.ReptechFilters, compute, *extra):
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
    inter = ra.fetch_interlocutions(db, project_id, {r.id for r in rows})
    return rows, inter, meta


def _period_year(f: ra.ReptechFilters) -> int | None:
    return int(f.period[:4]) if f.period else None


@router.get("/filters-meta")
def reptech_filters_meta(project_id: int, db: Session = Depends(get_db),
                         ctx: AuthCtx = Depends(get_current_user)) -> dict:
    _reptech_project(db, project_id, ctx)
    return ra.filters_meta(db, project_id, ra.entity_meta(db, project_id))


@router.get("/home")
def reptech_home(project_id: int, f: ra.ReptechFilters = Depends(filters_dep), db: Session = Depends(get_db),
                 ctx: AuthCtx = Depends(get_current_user)) -> dict:
    _reptech_project(db, project_id, ctx)

    def compute():
        rows, inter, meta = _load(db, project_id, f)
        return ra.home(rows, inter, meta, ra.latest_stats(db, project_id, _period_year(f)))
    return _cached(db, "home", project_id, f, compute)


@router.get("/social")
def reptech_social(project_id: int, f: ra.ReptechFilters = Depends(filters_dep), db: Session = Depends(get_db),
                   ctx: AuthCtx = Depends(get_current_user)) -> dict:
    _reptech_project(db, project_id, ctx)

    def compute():
        rows, inter, _ = _load(db, project_id, f)
        return ra.social(rows, inter)
    return _cached(db, "social", project_id, f, compute)


@router.get("/entities")
def reptech_entities(project_id: int, f: ra.ReptechFilters = Depends(filters_dep), db: Session = Depends(get_db),
                     ctx: AuthCtx = Depends(get_current_user)) -> list[dict]:
    _reptech_project(db, project_id, ctx)

    def compute():
        rows, inter, meta = _load(db, project_id, f)
        return ra.entities_table(rows, inter, meta)
    return _cached(db, "entities", project_id, f, compute)


@router.get("/entities/{entity_key}")
def reptech_entity_card(project_id: int, entity_key: str, f: ra.ReptechFilters = Depends(filters_dep),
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
                "home": ra.home(rows, inter, meta, stats), "social": ra.social(rows, inter)}
    return _cached(db, "entity", project_id, fe, compute)


MENTION_KINDS = ("posts", "interlocutions", "articles", "entity_posts", "all")


@router.get("/mentions")
def reptech_mentions(project_id: int, response: Response, f: ra.ReptechFilters = Depends(filters_dep),
                     kind: str = Query("posts"), limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0),
                     db: Session = Depends(get_db), ctx: AuthCtx = Depends(get_current_user)) -> list[dict]:
    """Testo completo dei contenuti che soddisfano i criteri (RF-WEB-DASH-SOC-OBB-010, NEWS-OBB-005)."""
    from app.models import Interlocution, Mention, MentionEnrichment
    _reptech_project(db, project_id, ctx)
    if kind not in MENTION_KINDS:
        raise HTTPException(status_code=422, detail=f"kind deve essere uno di {list(MENTION_KINDS)}")
    meta = ra.entity_meta(db, project_id)
    rows = ra.fetch_rows(db, project_id, f, meta)
    sel = {
        "posts": lambda r: r.source_type == "post" and r.author_role == "utente",
        "interlocutions": lambda r: r.source_type == "post" and r.author_role == "utente" and r.is_interlocution,
        "articles": lambda r: r.source_type == "news",
        "entity_posts": lambda r: r.source_type == "post" and r.author_role == "ente",
        "all": lambda r: True,
    }[kind]
    picked = sorted((r for r in rows if sel(r)), key=lambda r: (r.published_at is None, r.published_at), reverse=True)
    response.headers["X-Total-Count"] = str(len(picked))
    page = [r.id for r in picked[offset:offset + limit]]
    if not page:
        return []
    mentions = {m.id: m for m in db.query(Mention).filter(Mention.id.in_(page))}
    enr = {e.mention_id: e for e in db.query(MentionEnrichment).filter(MentionEnrichment.mention_id.in_(page))}
    ils = {i.mention_id: i for i in db.query(Interlocution).filter(Interlocution.mention_id.in_(page))}
    resp_ids = [i.response_mention_id for i in ils.values() if i.response_mention_id]
    responses = {m.id: m for m in db.query(Mention).filter(Mention.id.in_(resp_ids))} if resp_ids else {}

    def iso(dt):
        return dt.replace(tzinfo=None).isoformat() if dt else None
    out = []
    for mid in page:
        m, e, il = mentions[mid], enr.get(mid), ils.get(mid)
        r = responses.get(il.response_mention_id) if il and il.response_mention_id else None
        out.append({
            "id": m.id, "text": m.text, "title": m.title, "url": m.url, "channel": m.channel,
            "language": m.language, "author": m.author_handle, "published_at": iso(m.published_at),
            "likes": m.likes, "reposts": m.shares,
            "entity": e.target_entity if e else None,
            "entity_name": meta.get(e.target_entity, {}).get("name") if e else None,
            "mention_kind": e.mention_kind if e else None, "author_role": e.author_role if e else None,
            "sentiment_class": e.sentiment_class if e else None, "sentiment_score": e.sentiment_score if e else None,
            "sentiment_rationale": e.sentiment_rationale if e else None,
            "topic": e.topic_primary if e else None, "topics": (e.topics or []) if e else [],
            "topic_evidence": (e.topic_evidence or []) if e else [],
            "interlocution": None if il is None else {
                "response_text": r.text if r else None, "response_at": iso(il.response_at),
                "response_minutes": il.response_minutes, "match_method": il.match_method,
                "reiteration": il.reiteration_of is not None},
        })
    return out
