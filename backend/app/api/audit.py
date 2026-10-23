"""Registro di sicurezza per il Supervisor (RNF-SEC-OBB-010/011/012): consultazione con filtri,
esportazione CSV, verifica dell'integrità della catena e allarmi delle ultime 24 ore.
Solo lettura: non esistono API di modifica o cancellazione del registro."""
from __future__ import annotations

import csv
import io
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.api.deps import AuthCtx, require_role
from app.db import get_db
from app.models import AuditEvent
from app.security import audit

router = APIRouter(prefix="/audit", tags=["audit"])
SUPERVISOR = require_role("admin")
MAX_EXPORT = 50_000


def _query(db: Session, ctx: AuthCtx, event: str | None, outcome: str | None, user: str | None,
           frm: str | None, to: str | None):
    q = db.query(AuditEvent).filter(AuditEvent.org_id == ctx.org_id)
    if event:
        q = q.filter(AuditEvent.event == event) if "." in event else q.filter(AuditEvent.event.like(f"{event}.%"))
    if outcome:
        if outcome not in ("ok", "fail"):
            raise HTTPException(status_code=422, detail="Esito: usare 'ok' o 'fail'")
        q = q.filter(AuditEvent.outcome == outcome)
    if user:
        q = q.filter(AuditEvent.user_email.ilike(f"%{user.strip()}%"))
    try:
        d0 = date.fromisoformat(frm) if frm else None
        d1 = date.fromisoformat(to) if to else None
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Date nel formato AAAA-MM-GG") from exc
    if d0:
        q = q.filter(AuditEvent.created_at >= datetime.combine(d0, datetime.min.time()))
    if d1:
        q = q.filter(AuditEvent.created_at < datetime.combine(d1 + timedelta(days=1), datetime.min.time()))
    return q


def _out(ev: AuditEvent) -> dict:
    return {"id": ev.id, "ts": ev.ts, "event": ev.event, "label": audit.EVENT_LABEL.get(ev.event, ev.event),
            "outcome": ev.outcome, "user": ev.user_email, "ip": ev.ip, "detail": ev.detail,
            "request_id": ev.request_id}


@router.get("/events")
def list_events(response: Response, event: str | None = None, outcome: str | None = None, user: str | None = None,
                frm: str | None = Query(None, alias="from"), to: str | None = None,
                limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0),
                db: Session = Depends(get_db), ctx: AuthCtx = Depends(SUPERVISOR)) -> list[dict]:
    q = _query(db, ctx, event, outcome, user, frm, to)
    response.headers["X-Total-Count"] = str(q.count())
    return [_out(e) for e in q.order_by(AuditEvent.id.desc()).offset(offset).limit(limit)]


@router.get("/events.csv")
def export_events(event: str | None = None, outcome: str | None = None, user: str | None = None,
                  frm: str | None = Query(None, alias="from"), to: str | None = None,
                  db: Session = Depends(get_db), ctx: AuthCtx = Depends(SUPERVISOR)) -> Response:
    rows = [_out(e) for e in _query(db, ctx, event, outcome, user, frm, to)
            .order_by(AuditEvent.id.desc()).limit(MAX_EXPORT)]
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["id", "data_ora_utc", "evento", "descrizione", "esito", "utente", "ip", "dettaglio", "request_id"])
    for r in rows:
        w.writerow([r["id"], r["ts"], r["event"], r["label"], r["outcome"], r["user"] or "", r["ip"] or "",
                    "" if r["detail"] is None else r["detail"], r["request_id"] or ""])
    audit.record(db, "audit.export", user=ctx.user, detail={"rows": len(rows)})
    return Response(("﻿" + buf.getvalue()).encode("utf-8"), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="registro-sicurezza.csv"'})


@router.get("/verify")
def verify(db: Session = Depends(get_db), ctx: AuthCtx = Depends(SUPERVISOR)) -> dict:
    """Integrità dell'intero registro (catena delle impronte): una riga modificata o cancellata a
    posteriori interrompe la catena."""
    return audit.verify_chain(db)


@router.get("/alerts")
def alerts(hours: int = Query(24, ge=1, le=720), db: Session = Depends(get_db),
           ctx: AuthCtx = Depends(SUPERVISOR)) -> dict:
    return audit.alerts(db, ctx.org_id, hours)


@router.get("/event-types")
def event_types(ctx: AuthCtx = Depends(SUPERVISOR)) -> list[dict]:
    return [{"event": k, "label": v} for k, v in audit.EVENT_LABEL.items()]
