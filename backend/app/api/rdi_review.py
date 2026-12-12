"""API della revisione dei casi incerti e della consegna (Classificazione testi, passi 3 e 4).

Stesso ruolo e stesse regole di `app/api/rdi.py`: Supervisor, tutto per organizzazione, risposte rapide
(la consegna si rigenera in memoria in pochi secondi anche su 3.000 post)."""
from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import AuthCtx
from app.api.rdi import DELIVERY_COLS, REVIEW_COLS, SUPERVISOR, _get_run, _user
from app.db import get_db
from app.reptech import rdi_review as RR
from app.security import audit

router = APIRouter(prefix="/rdi/runs/{run_id}", tags=["rdi"])
TASK_RE = "^(sentiment|topic|topic_modeling)$"
VERSION_RE = "^(corrected|model)$"
TaskPath = Annotated[str, Path(pattern=TASK_RE)]


def _http(exc: RR.ReviewError) -> HTTPException:
    return HTTPException(status_code=exc.status, detail=str(exc))


class DecisionIn(BaseModel):
    value: Any
    note: str | None = None


@router.get("/review")
def get_review(run_id: int, task: str = Query("sentiment", pattern=TASK_RE), db: Session = Depends(get_db),
               ctx: AuthCtx = Depends(SUPERVISOR)) -> dict:
    return RR.review_payload(db, _get_run(db, ctx, run_id, load=REVIEW_COLS), task)


@router.put("/review/{task}/{post_id:path}")
def put_decision(run_id: int, task: TaskPath, post_id: str, body: DecisionIn, db: Session = Depends(get_db),
                 ctx: AuthCtx = Depends(SUPERVISOR)) -> dict:
    run = _get_run(db, ctx, run_id, load=REVIEW_COLS)
    try:
        row = RR.save_decision(db, run, task, post_id, body.value, body.note, _user(ctx))
    except RR.ReviewError as exc:
        raise _http(exc) from None
    out = {"decision": RR._decision_out(row), "counts": RR.counts(db, run)}
    # decisione ed evento di audit nella stessa transazione: audit.record conferma entrambi.
    # Niente testo del post nel registro: solo giro, task e id.
    audit.record(db, "rdi.review", org_id=ctx.org_id, user=ctx.user,
                 detail={"run": run.id, "task": task, "post": post_id,
                         "azione": "conferma" if row.confirmed_model else "correzione"})
    return out


@router.delete("/review/{task}/{post_id:path}", status_code=204)
def delete_decision(run_id: int, task: TaskPath, post_id: str, db: Session = Depends(get_db),
                    ctx: AuthCtx = Depends(SUPERVISOR)) -> Response:
    run = _get_run(db, ctx, run_id, load=REVIEW_COLS)
    try:
        found = RR.delete_decision(db, run, task, post_id)
    except RR.ReviewError as exc:
        raise _http(exc) from None
    if not found:
        raise HTTPException(status_code=404, detail="Nessuna decisione su questo caso")
    # il ripristino si conferma insieme all'evento di audit
    audit.record(db, "rdi.review", org_id=ctx.org_id, user=ctx.user,
                 detail={"run": run.id, "task": task, "post": post_id, "azione": "ripristino"})
    return Response(status_code=204)


@router.get("/corrections")
def corrections(run_id: int, db: Session = Depends(get_db), ctx: AuthCtx = Depends(SUPERVISOR)) -> list[dict]:
    return RR.corrections_log(db, _get_run(db, ctx, run_id, load=REVIEW_COLS))


@router.get("/delivery")
def delivery(run_id: int, version: str = Query("corrected", pattern=VERSION_RE), db: Session = Depends(get_db),
             ctx: AuthCtx = Depends(SUPERVISOR)) -> dict:
    """Controlli §7, contatori, golden e nomi dei topic della versione scelta, prima di scaricare."""
    run = _get_run(db, ctx, run_id, load=DELIVERY_COLS)
    try:
        d = RR.build_delivery(db, run, version)
    except RR.ReviewError as exc:
        raise _http(exc) from None
    ok = RR.has_review(run)
    return {"version": version, "available": ok, "message": None if ok else RR.OLD_RUN,
            "validation": d.validation, "counts": RR.counts(db, run), "golden": d.golden,
            "tm_names": RR._tm_names(run.predictions or {}), "files": sorted(d.files)}
