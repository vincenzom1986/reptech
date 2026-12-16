"""API della revisione dei casi incerti e della consegna (Classificazione testi, passi 3 e 4).

Stesso ruolo e stesse regole di `app/api/rdi.py`: Supervisor, tutto per organizzazione, risposte rapide
(la consegna si rigenera in memoria in pochi secondi anche su 3.000 post)."""
from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import AuthCtx
from app.api.rdi import DELIVERY_COLS, REVIEW_COLS, SUPERVISOR, _get_run, _user
from app.db import get_db
from app.models import User
from app.reptech import rdi_review as RR
from app.security import audit

router = APIRouter(prefix="/rdi/runs/{run_id}", tags=["rdi"])
TASK_RE = "^(sentiment|topic|topic_modeling)$"
VERSION_RE = "^(corrected|model)$"
TaskPath = Annotated[str, Path(pattern=TASK_RE)]


def _http(exc: RR.ReviewError) -> HTTPException:
    return HTTPException(status_code=exc.status, detail=str(exc))


class DecisionIn(BaseModel):
    """`seen`: `created_at` della decisione vista a schermo (null = nessuna). Se manca, nessun controllo."""
    value: Any
    note: str | None = None
    seen: str | None = None


def _seen(m: BaseModel):
    return m.seen if "seen" in m.model_fields_set else RR.ANY


def _people(db: Session, ctx: AuthCtx) -> list[User]:
    """Chi può rivedere: le utenze attive dell'organizzazione con il ruolo Supervisor (o superiore)."""
    rows = db.query(User).filter(User.org_id == ctx.org_id, User.role.in_(("owner", "admin"))).order_by(User.name)
    return [u for u in rows if u.active is not False]


@router.get("/review")
def get_review(run_id: int, task: str = Query("sentiment", pattern=TASK_RE), db: Session = Depends(get_db),
               ctx: AuthCtx = Depends(SUPERVISOR)) -> dict:
    out = RR.review_payload(db, _get_run(db, ctx, run_id, load=REVIEW_COLS), task)
    return {**out, "me": _user(ctx), "people": [{"email": u.email, "name": u.name or u.email} for u in _people(db, ctx)]}


class AssignIn(BaseModel):
    people: list[str] = Field(..., max_length=50)
    tasks: list[Annotated[str, Field(pattern=TASK_RE)]] = Field(list(RR.TASKS), min_length=1)


@router.post("/review-assign")
def assign(run_id: int, body: AssignIn, db: Session = Depends(get_db), ctx: AuthCtx = Depends(SUPERVISOR)) -> dict:
    """Divide i casi prioritari ancora da decidere, di tutti i task, fra le persone indicate (lista vuota: annulla)."""
    run = _get_run(db, ctx, run_id, load=REVIEW_COLS)
    unknown = set(body.people) - {u.email for u in _people(db, ctx)}
    if unknown:
        raise HTTPException(status_code=422, detail="Non possono rivedere (utenza assente, non attiva o senza ruolo "
                                                    f"Supervisor): {', '.join(sorted(unknown))}")
    try:
        load = RR.assign_cases(db, run, body.people, tuple(body.tasks))
    except RR.ReviewError as exc:
        raise _http(exc) from None
    audit.record(db, "rdi.review", org_id=ctx.org_id, user=ctx.user,
                 detail={"run": run.id, "azione": "divisione dei casi", "task_divisi": body.tasks, "assegnati": load})
    return {"assigned": load}


class BulkItem(BaseModel):
    post_id: str
    value: Any = None
    seen: str | None = None


class BulkIn(BaseModel):
    """Decisioni su più casi insieme: `save` salva il valore di ogni riga, `restore` toglie le decisioni."""
    action: str = Field("save", pattern="^(save|restore)$")
    items: list[BulkItem] = Field(..., min_length=1, max_length=5000)
    note: str | None = None


@router.post("/review/{task}/bulk")
def bulk_decisions(run_id: int, task: TaskPath, body: BulkIn, db: Session = Depends(get_db),
                   ctx: AuthCtx = Depends(SUPERVISOR)) -> dict:
    """Tutte o nessuna: un valore non valido annulla l'intera operazione. Un solo evento di audit con i conteggi
    (senza testi dei post), nella stessa transazione delle decisioni."""
    run = _get_run(db, ctx, run_id, load=REVIEW_COLS)
    ids = [i.post_id for i in body.items]
    if len(set(ids)) != len(ids):
        raise HTTPException(status_code=422, detail="Lo stesso post compare più volte nella selezione")
    confirmed = corrected = removed = 0
    try:
        # un solo savepoint attorno a tutto: un errore annulla anche le scritture già fatte (con pysqlite il
        # RELEASE di un savepoint aperto senza BEGIN conferma da solo, quello esterno lo impedisce)
        with db.begin_nested():
            for it in body.items:
                RR.check_assignee(run, task, it.post_id, _user(ctx))
                if body.action == "restore":
                    removed += RR.delete_decision(db, run, task, it.post_id, _user(ctx), _seen(it))
                    continue
                row = RR.save_decision(db, run, task, it.post_id, it.value, body.note, _user(ctx), _seen(it))
                confirmed += row.confirmed_model
                corrected += not row.confirmed_model
    except RR.ReviewError as exc:
        db.rollback()
        raise HTTPException(status_code=exc.status, detail=f"Nessuna decisione salvata (post {it.post_id}): {exc}") from None
    out = {"saved": confirmed + corrected, "confirmed": confirmed, "corrected": corrected, "removed": removed,
           "counts": RR.counts(db, run)}
    audit.record(db, "rdi.review", org_id=ctx.org_id, user=ctx.user,
                 detail={"run": run.id, "task": task, "azione": "massiva " + ("ripristino" if body.action == "restore" else "decisione"),
                         "casi": len(ids), "conferme": confirmed, "correzioni": corrected, "ripristini": removed})
    return out


@router.put("/review/{task}/{post_id:path}")
def put_decision(run_id: int, task: TaskPath, post_id: str, body: DecisionIn, db: Session = Depends(get_db),
                 ctx: AuthCtx = Depends(SUPERVISOR)) -> dict:
    run = _get_run(db, ctx, run_id, load=REVIEW_COLS)
    try:
        RR.check_assignee(run, task, post_id, _user(ctx))
        row = RR.save_decision(db, run, task, post_id, body.value, body.note, _user(ctx), _seen(body))
    except RR.ReviewError as exc:
        db.rollback()
        raise _http(exc) from None
    out = {"decision": RR._decision_out(row), "counts": RR.counts(db, run)}
    # decisione ed evento di audit nella stessa transazione: audit.record conferma entrambi.
    # Niente testo del post nel registro: solo giro, task e id.
    audit.record(db, "rdi.review", org_id=ctx.org_id, user=ctx.user,
                 detail={"run": run.id, "task": task, "post": post_id,
                         "azione": "conferma" if row.confirmed_model else "correzione"})
    return out


@router.delete("/review/{task}/{post_id:path}", status_code=204)
def delete_decision(run_id: int, task: TaskPath, post_id: str, seen: str | None = None, db: Session = Depends(get_db),
                    ctx: AuthCtx = Depends(SUPERVISOR)) -> Response:
    run = _get_run(db, ctx, run_id, load=REVIEW_COLS)
    try:
        RR.check_assignee(run, task, post_id, _user(ctx))
        found = RR.delete_decision(db, run, task, post_id, _user(ctx), RR.ANY if seen is None else seen)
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
