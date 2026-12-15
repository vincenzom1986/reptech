"""API della valutazione su dataset (prova RDI): configurazione, anteprima, giri, risultati.

Ruolo Supervisor (admin/owner). Tutto è per organizzazione. Ogni rotta risponde in pochi secondi
(timeout di ingress di Azure a 240 s): il lavoro pesante lo fa il worker ML, l'interfaccia interroga
lo stato.
"""
from __future__ import annotations

import base64
import io
import json
import threading
import time
import zipfile

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, defer

from app.api.deps import AuthCtx, require_role
from app.config import settings as app_settings
from app.db import get_db
from app.models import RdiCorrection, RdiRun
from app.reptech import rdi_jobs as J

router = APIRouter(prefix="/rdi", tags=["rdi"])
SUPERVISOR = require_role("admin")
_BLOB_COLS = ("train_data", "test_data", "taxonomy_data", "result_zip", "golden_data", "review", "predictions")
_BLOBS = tuple(defer(getattr(RdiRun, c)) for c in _BLOB_COLS)
# colonne pesanti che servono davvero (le altre restano differite: training e test non si leggono mai qui)
REVIEW_COLS = ("predictions", "review", "taxonomy_data")
DELIVERY_COLS = REVIEW_COLS + ("result_zip", "golden_data")


def _user(ctx: AuthCtx) -> str | None:
    return getattr(ctx.user, "email", None)


async def _read(file: UploadFile, what: str) -> tuple[str, bytes]:
    data = await file.read()
    if not data:
        raise HTTPException(status_code=422, detail=f"{what}: file vuoto")
    if len(data) > J.MAX_FILE_BYTES:
        raise HTTPException(status_code=413, detail=f"{what}: file troppo grande (max 20 MB)")
    return file.filename or what, data


def _json_form(raw: str | None, what: str) -> dict:
    if not raw:
        return {}
    try:
        v = json.loads(raw)
    except ValueError:
        raise HTTPException(status_code=422, detail=f"{what}: JSON non valido") from None
    if not isinstance(v, dict):
        raise HTTPException(status_code=422, detail=f"{what}: atteso un oggetto JSON")
    return v


def _get_run(db: Session, ctx: AuthCtx, run_id: int, blobs: bool = False, load: tuple[str, ...] = ()) -> RdiRun:
    """`blobs=True` carica tutto; altrimenti le colonne pesanti restano differite, tranne quelle in `load`."""
    q = db.query(RdiRun).filter(RdiRun.id == run_id, RdiRun.org_id == ctx.org_id)
    if not blobs:
        q = q.options(*(defer(getattr(RdiRun, c)) for c in _BLOB_COLS if c not in load))
    run = q.first()
    if run is None:
        raise HTTPException(status_code=404, detail="Giro non trovato")
    return run


def _iso(dt):
    return dt.isoformat() if dt is not None else None


def _run_out(r: RdiRun, detail: bool = False) -> dict:
    out = {"id": r.id, "label": r.label, "status": r.status, "created_at": _iso(r.created_at),
           "started_at": _iso(r.started_at), "finished_at": _iso(r.finished_at), "requested_by": r.requested_by,
           "files": {"train": r.train_name, "test": r.test_name, "taxonomy": r.taxonomy_name,
                     "golden": r.golden_name},
           "has_golden": r.golden_name is not None,
           "stage": (r.progress or {}).get("stage"), "frac": (r.progress or {}).get("frac", 0.0),
           "error": r.error, "summary": r.summary,
           "engines": {k: (r.config or {}).get(k) for k in ("sentiment_engine", "topic_engine", "llm_model",
                                                             "embedding_model")},
           "profile": (r.config or {}).get("profilo"), "real_data": bool((r.config or {}).get("dati_reali"))}
    if detail:
        out["config"] = r.config
        out["log"] = (r.progress or {}).get("log", [])
        p = r.progress or {}
        out["live"] = {"incerti": p.get("incerti") or {}, "llm": p.get("llm")}
    return out


_INLINE_INFO: dict = {}


def _inline_info() -> dict:
    if not _INLINE_INFO:
        _INLINE_INFO.update(J.worker_info())
    return _INLINE_INFO


def _spawn_inline() -> None:
    """Sviluppo senza worker ML (RDI_INLINE=1): i giri girano in un thread del web, fino a coda vuota
    (la prova generale ne accoda più d'uno; il claim con SKIP LOCKED evita doppioni tra thread)."""
    from app.db import SessionLocal
    from app.reptech import worker

    def drain() -> None:
        while worker.run_rdi_once(SessionLocal):
            pass
    threading.Thread(target=drain, daemon=True).start()


# --- configurazione ----------------------------------------------------------------------------

class SettingsIn(BaseModel):
    values: dict


@router.get("/settings")
def get_settings(db: Session = Depends(get_db), ctx: AuthCtx = Depends(SUPERVISOR)) -> dict:
    from app.ai.models import available_models
    return {"schema": J.SCHEMA, "values": J.get_settings(db, ctx.org_id), "defaults": J.DEFAULTS,
            "models": available_models(db, ctx.org_id)}


@router.put("/settings")
def put_settings(body: SettingsIn, db: Session = Depends(get_db), ctx: AuthCtx = Depends(SUPERVISOR)) -> dict:
    try:
        values = J.save_settings(db, ctx.org_id, body.values, _user(ctx))
    except J.SettingsError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    return {"values": values}


class LlmTestIn(BaseModel):
    values: dict | None = None          # impostazioni non ancora salvate da provare


@router.post("/llm-test")
def llm_test(body: LlmTestIn, db: Session = Depends(get_db), ctx: AuthCtx = Depends(SUPERVISOR)) -> dict:
    """Una chiamata minima al modello configurato: raggiungibilità, chiave, latenza."""
    from app.ingest.ai.llm import complete
    from app.security.keys import resolve_api_key
    try:
        values = {**J.get_settings(db, ctx.org_id), **J.validate_values(body.values or {})}
    except J.SettingsError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    model = values.get("llm_model")
    if not model:
        return {"ok": False, "error": "Nessun modello LLM impostato"}
    key = resolve_api_key(J.provider_of(model), db, ctx.org_id)
    if not key:
        return {"ok": False, "model": model,
                "error": f"Nessuna chiave per il provider «{J.provider_of(model)}»: inseriscila in Impostazioni"}
    t0 = time.perf_counter()
    try:
        out = complete([{"role": "user", "content": "Rispondi solo con la parola: pronto"}], model=model,
                       timeout=min(float(values["llm_timeout"]), 60.0), temperature=0.0, api_key=key,
                       **J.llm_params(values))
    except Exception as exc:                                     # noqa: BLE001 — il messaggio serve all'utente
        return {"ok": False, "model": model, "error": str(exc)[:500],
                "latency_ms": int((time.perf_counter() - t0) * 1000)}
    return {"ok": True, "model": model, "reply": (out or "")[:80],
            "latency_ms": int((time.perf_counter() - t0) * 1000)}


@router.get("/status")
def status(db: Session = Depends(get_db), ctx: AuthCtx = Depends(SUPERVISOR)) -> dict:
    """Diagnostica: worker ML acceso, coda, modello e chiave LLM pronti."""
    from app.security.keys import configured_providers
    values = J.get_settings(db, ctx.org_id)
    model = values.get("llm_model") or ""
    queued = db.query(RdiRun).filter(RdiRun.status == "queued").count()
    running = db.query(RdiRun).filter(RdiRun.status.in_(("running", "cancel_requested"))).count()
    worker = J.worker_status(db)
    if app_settings.rdi_inline:                  # il web stesso esegue i giri: le sue capacità contano
        worker = {**worker, "info": _inline_info()}
    return {"worker": worker, "inline": app_settings.rdi_inline, "queue": {"queued": queued, "running": running},
            "llm": {"model": model or None,
                    "key_configured": bool(model) and J.provider_of(model) in configured_providers(db, ctx.org_id)},
            "embedding_model": values.get("embedding_model") or None}


# --- anteprima e giri --------------------------------------------------------------------------

@router.post("/preview")
async def preview(train: UploadFile = File(...), test: UploadFile = File(...), taxonomy: UploadFile = File(...),
                  golden: UploadFile | None = File(None),
                  train_columns: str | None = Form(None), test_columns: str | None = Form(None),
                  ctx: AuthCtx = Depends(SUPERVISOR)) -> dict:
    tr, te, tx = await _read(train, "Training"), await _read(test, "Test"), await _read(taxonomy, "Tassonomia")
    gd = await _read(golden, "Golden") if golden is not None else None
    return J.preview(tr[1], tr[0], te[1], te[0], tx[1], tx[0],
                     _json_form(train_columns, "train_columns") or None, _json_form(test_columns, "test_columns") or None,
                     golden=gd)


@router.post("/runs", status_code=202)
async def create_run(train: UploadFile = File(...), test: UploadFile = File(...), taxonomy: UploadFile = File(...),
                     golden: UploadFile | None = File(None),
                     overrides: str | None = Form(None), label: str | None = Form(None),
                     db: Session = Depends(get_db), ctx: AuthCtx = Depends(SUPERVISOR)) -> dict:
    """`golden` è facoltativo e serve solo alle prove interne: se c'è, il giro calcola i punti."""
    files = {"train": await _read(train, "Training"), "test": await _read(test, "Test"),
             "taxonomy": await _read(taxonomy, "Tassonomia")}
    if golden is not None:
        files["golden"] = await _read(golden, "Golden")
    try:
        run = J.create_run(db, ctx.org_id, files=files, overrides=_json_form(overrides, "overrides"),
                           label=label, user=_user(ctx))
    except J.SettingsError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    if app_settings.rdi_inline:
        _spawn_inline()
    return _run_out(run)


class RehearsalIn(BaseModel):
    foundry_down: bool = False


@router.post("/rehearsal", status_code=202)
def rehearsal(body: RehearsalIn, db: Session = Depends(get_db), ctx: AuthCtx = Depends(SUPERVISOR)) -> dict:
    """Prova generale: accoda i kit finti A/B/C (formati diversi) con il golden, più a scelta un giro con
    Foundry configurato ma spento. Si usa la configurazione salvata dell'organizzazione."""
    try:
        runs = J.create_rehearsal(db, ctx.org_id, foundry_down=body.foundry_down, user=_user(ctx))
    except J.SettingsError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    if app_settings.rdi_inline:
        _spawn_inline()
    return {"runs": [_run_out(r) for r in runs]}


@router.get("/kit/{variant}")
def kit(variant: str, ctx: AuthCtx = Depends(SUPERVISOR)) -> dict:
    """File di un kit finto (A: CSV «;», B: Excel, C: CSV «,» + JSON) per provare il passo «Dati»
    senza materiale della Banca. I file si generano in memoria (nessuna lettura dal disco: si accettano
    solo A, B o C) e viaggiano in base64: il browser li ricompone come File."""
    from app.reptech.core.rdi.kit import kit_files
    spec = next((r for r in J.REHEARSAL if r[0] == variant.upper()), None)
    if spec is None:
        raise HTTPException(status_code=404, detail="Kit sconosciuto: A, B o C")
    files = kit_files(spec[0], seed=spec[1])
    return {"variant": spec[0], "label": spec[2],
            "files": {k: {"name": n, "data": base64.b64encode(b).decode("ascii")} for k, (n, b) in files.items()}}


class SyntheticIn(BaseModel):
    formato: str = Field("A", pattern="^[ABCabc]$")
    n_train: int = Field(300, ge=20, le=5000)
    n_test: int = Field(600, ge=20, le=5000)
    seed: int = Field(7, ge=0, le=2**31 - 1)
    negativo: float = Field(45, ge=0, le=100)
    positivo: float = Field(25, ge=0, le=100)
    neutro: float = Field(30, ge=0, le=100)
    fuori_tema: float = Field(0.10, ge=0, le=0.9)
    ironia: float | None = Field(None, ge=0, le=1)
    coerente: bool = True


@router.post("/synthetic")
def synthetic(body: SyntheticIn, ctx: AuthCtx = Depends(SUPERVISOR)) -> dict:
    """Dati sintetici con parametri (formato dei file, quantità, mix, fuori tema, ironia): training, test,
    tassonomia e golden generati in memoria con regole fisse, senza modelli linguistici né costi."""
    from app.reptech.core.rdi.kit import KitOptions, kit_files
    try:
        opt = KitOptions(negativo=body.negativo, positivo=body.positivo, neutro=body.neutro,
                         fuori_tema=body.fuori_tema, ironia=body.ironia, coerente=body.coerente)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    v = body.formato.upper()
    files = kit_files(v, seed=body.seed, n_train=body.n_train, n_test=body.n_test, options=opt)
    return {"variant": v, "label": f"Dati sintetici {v} · seme {body.seed}",
            "files": {k: {"name": n, "data": base64.b64encode(b).decode("ascii")} for k, (n, b) in files.items()}}


@router.get("/runs")
def list_runs(limit: int = Query(50, ge=1, le=200), db: Session = Depends(get_db),
              ctx: AuthCtx = Depends(SUPERVISOR)) -> list[dict]:
    rows = (db.query(RdiRun).options(*_BLOBS).filter(RdiRun.org_id == ctx.org_id)
            .order_by(RdiRun.id.desc()).limit(limit).all())
    return [_run_out(r) for r in rows]


@router.get("/runs/{run_id}")
def get_run(run_id: int, db: Session = Depends(get_db), ctx: AuthCtx = Depends(SUPERVISOR)) -> dict:
    return _run_out(_get_run(db, ctx, run_id), detail=True)


@router.post("/runs/{run_id}/cancel")
def cancel_run(run_id: int, db: Session = Depends(get_db), ctx: AuthCtx = Depends(SUPERVISOR)) -> dict:
    run = _get_run(db, ctx, run_id)
    if run.status not in ("queued", "running"):
        raise HTTPException(status_code=409, detail="Il giro non è in corso")
    return _run_out(J.cancel(db, run))


@router.post("/runs/{run_id}/retry", status_code=202)
def retry_run(run_id: int, db: Session = Depends(get_db), ctx: AuthCtx = Depends(SUPERVISOR)) -> dict:
    """«Riprova»: nuovo giro in coda con gli stessi file e la stessa configurazione (il giro fallito resta)."""
    run = _get_run(db, ctx, run_id, blobs=True)
    try:
        new = J.retry_run(db, run, _user(ctx))
    except J.SettingsError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    from app.security import audit
    audit.record(db, "rdi.retry", org_id=ctx.org_id, user=ctx.user, detail={"run": new.id, "from": run.id})
    if app_settings.rdi_inline:
        _spawn_inline()
    return _run_out(new)


@router.delete("/runs/{run_id}", status_code=204)
def delete_run(run_id: int, db: Session = Depends(get_db), ctx: AuthCtx = Depends(SUPERVISOR)) -> Response:
    """Cancella file caricati e risultati (il materiale della prova non va conservato oltre il necessario)."""
    run = _get_run(db, ctx, run_id)
    if run.status in ("running", "cancel_requested"):
        raise HTTPException(status_code=409, detail="Giro in corso: annullalo prima di eliminarlo")
    # le decisioni della revisione vanno tolte qui: ON DELETE CASCADE vale su Postgres, non su SQLite
    db.query(RdiCorrection).filter(RdiCorrection.run_id == run.id).delete(synchronize_session=False)
    db.delete(run)
    db.commit()
    return Response(status_code=204)


def _zip(db: Session, ctx: AuthCtx, run_id: int, load: tuple[str, ...] = ("result_zip",)) -> tuple[RdiRun, bytes]:
    run = _get_run(db, ctx, run_id, load=load)
    if not run.result_zip:
        raise HTTPException(status_code=409, detail="Risultati non ancora disponibili")
    return run, run.result_zip


_MEDIA = {".csv": "text/csv; charset=utf-8", ".md": "text/markdown; charset=utf-8",
          ".json": "application/json", ".pdf": "application/pdf"}


@router.get("/runs/{run_id}/files")
def list_files(run_id: int, db: Session = Depends(get_db), ctx: AuthCtx = Depends(SUPERVISOR)) -> list[dict]:
    _, blob = _zip(db, ctx, run_id)
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        return [{"name": i.filename, "size": i.file_size} for i in z.infolist()]


@router.get("/runs/{run_id}/download")
def download(run_id: int, file: str | None = Query(None),
             version: str = Query("corrected", pattern="^(corrected|model)$"),
             db: Session = Depends(get_db), ctx: AuthCtx = Depends(SUPERVISOR)) -> Response:
    """Senza `file`: lo zip completo della versione. Con `file`: un singolo file, byte per byte (i CSV escono
    esattamente come validati). `version=corrected` (predefinita) applica le decisioni della revisione;
    `model` dà gli output dei modelli senza interventi. I giri precedenti alla revisione escono com'erano."""
    from app.reptech import rdi_review as RR
    run, _ = _zip(db, ctx, run_id, load=DELIVERY_COLS)
    csv_only = file is not None and file.lower().endswith(".csv")   # un CSV non richiede la metodologia
    try:
        files = RR.build_delivery(db, run, version, csv_only=csv_only).files
    except RR.ReviewError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from None
    if file is None:
        suffix = "_solo_modello" if version == "model" else ""
        name = f"rdi_giro_{run.id}{suffix}.zip"
        return Response(RR.zip_files(files), media_type="application/zip",
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})
    if file not in files:
        raise HTTPException(status_code=404, detail="File non presente nei risultati")
    ext = file[file.rfind("."):] if "." in file else ""
    return Response(files[file], media_type=_MEDIA.get(ext, "application/octet-stream"),
                    headers={"Content-Disposition": f'attachment; filename="{file}"'})
