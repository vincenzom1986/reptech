"""Requisiti di servizio dell'applicazione.

- `GET  /service/notices/current`   avvisi di manutenzione da mostrare (tutti gli utenti)      RNF-LIV-OBB-002
- `GET/POST /service/notices`, `DELETE /service/notices/{id}`   gestione (Supervisor)
- `GET  /service/helpdesk`          contatti dell'Help Desk (tutti)                              RNF-LIV-OBB-006
- `GET/POST /service/support`       richieste di assistenza: le proprie; tutte per il Supervisor
- `GET/PUT /service/config`         configurazione parametrica (Supervisor)
- `GET/PUT /service/mail`, `POST /service/mail/test`   posta in uscita (SMTP) e e-mail di prova (Supervisor)
- `GET  /service/manuals`, `GET /service/manuals/{key}.pdf`   manuali per profilo                RNF-DOC-OBB-001
- `GET  /service/directory/imports`, `POST /service/directory/{kind}`   flussi anagrafica/ruoli  RNF-INT-OBB-004/005
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import AuthCtx, get_current_user, require_role
from app.db import get_db
from app.email import org_config as mail_config
from app.email.sender import ConsoleEmailSender, EmailSender
from app.models import DirectoryImport, MaintenanceNotice, SupportRequest
from app.security import audit
from app.service import config as service_config
from app.service import directory, manuals

router = APIRouter(prefix="/service", tags=["service"])
SUPERVISOR = require_role("admin")
MIN_NOTICE_HOURS = 24


def get_email_sender(db: Session = Depends(get_db), ctx: AuthCtx = Depends(get_current_user)) -> EmailSender:
    return mail_config.sender_for_org(db, ctx.org_id)


def _who(ctx: AuthCtx) -> str | None:
    return (ctx.user.name or ctx.user.email) if ctx.user else None


def _aware(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _iso(dt: datetime | None) -> str | None:
    return _aware(dt).strftime("%Y-%m-%dT%H:%M:%SZ") if dt else None


def _fmt_it(dt: datetime) -> str:
    from zoneinfo import ZoneInfo
    return _aware(dt).astimezone(ZoneInfo("Europe/Rome")).strftime("%d/%m/%Y alle %H:%M")


# --- avvisi di manutenzione ---------------------------------------------------------------------

class NoticeIn(BaseModel):
    starts_at: datetime
    ends_at: datetime
    message: str = Field(default="", max_length=1000)


def _notice_out(n: MaintenanceNotice, now: datetime) -> dict:
    start, end = _aware(n.starts_at), _aware(n.ends_at)
    state = "annullato" if n.cancelled else "concluso" if end <= now else "in corso" if start <= now else "programmato"
    return {"id": n.id, "starts_at": _iso(start), "ends_at": _iso(end), "message": n.message, "state": state,
            "created_by": n.created_by, "created_at": _iso(n.created_at), "emailed_at": _iso(n.emailed_at),
            "emailed_to": n.emailed_to,
            "advance_hours": round((start - _aware(n.created_at or now)).total_seconds() / 3600, 1)}


@router.get("/notices/current")
def current_notices(db: Session = Depends(get_db), ctx: AuthCtx = Depends(get_current_user)) -> list[dict]:
    now = datetime.now(timezone.utc)
    rows = (db.query(MaintenanceNotice)
            .filter(MaintenanceNotice.org_id == ctx.org_id, MaintenanceNotice.cancelled.is_(False))
            .order_by(MaintenanceNotice.starts_at).all())
    return [_notice_out(n, now) for n in rows if _aware(n.ends_at) > now]


@router.get("/notices")
def list_notices(db: Session = Depends(get_db), ctx: AuthCtx = Depends(SUPERVISOR)) -> list[dict]:
    now = datetime.now(timezone.utc)
    rows = (db.query(MaintenanceNotice).filter(MaintenanceNotice.org_id == ctx.org_id)
            .order_by(MaintenanceNotice.starts_at.desc()).limit(200).all())
    return [_notice_out(n, now) for n in rows]


@router.post("/notices")
def create_notice(body: NoticeIn, db: Session = Depends(get_db), ctx: AuthCtx = Depends(SUPERVISOR),
                  sender: EmailSender = Depends(get_email_sender)) -> dict:
    now = datetime.now(timezone.utc)
    start, end = _aware(body.starts_at), _aware(body.ends_at)
    if end <= start:
        raise HTTPException(status_code=422, detail="La fine della manutenzione deve essere successiva all'inizio.")
    if end <= now:
        raise HTTPException(status_code=422, detail="La manutenzione indicata è già conclusa.")
    n = MaintenanceNotice(org_id=ctx.org_id, starts_at=start, ends_at=end, message=body.message.strip(),
                          created_by=_who(ctx), created_at=now)
    db.add(n)
    db.commit()
    contacts = service_config.load(db, ctx.org_id)["maintenance"]["contacts"]
    text = (f"Il servizio RepTech non sarà disponibile per manutenzione dal {_fmt_it(start)} "
            f"al {_fmt_it(end)} (ora italiana).")
    if n.message:
        text += f"\n\n{n.message}"
    sent, failed = 0, []
    mail_ready = not isinstance(sender, ConsoleEmailSender)     # senza SMTP la posta finisce solo nel log: non è un invio
    for c in contacts if mail_ready else []:
        try:
            sender.send(c, "RepTech: avviso di manutenzione programmata", text)
            sent += 1
        except Exception:      # un indirizzo che non riceve non deve bloccare la pubblicazione dell'avviso
            failed.append(c)
    if sent:
        n.emailed_at, n.emailed_to = datetime.now(timezone.utc), sent
        db.commit()
    late = start - now < timedelta(hours=MIN_NOTICE_HOURS)
    audit.record(db, "service.notice", user=ctx.user,
                 detail={"action": "pubblicato", "id": n.id, "starts_at": _iso(start), "ends_at": _iso(end),
                         "emailed_to": sent, "email_failed": len(failed), "under_24h": late,
                         "mail_configured": mail_ready})
    return {**_notice_out(n, now), "late": late, "email_failed": failed, "no_contacts": not contacts,
            "no_mail": not mail_ready}


@router.delete("/notices/{notice_id}")
def cancel_notice(notice_id: int, db: Session = Depends(get_db), ctx: AuthCtx = Depends(SUPERVISOR)) -> dict:
    n = db.query(MaintenanceNotice).filter(MaintenanceNotice.id == notice_id,
                                           MaintenanceNotice.org_id == ctx.org_id).first()
    if n is None:
        raise HTTPException(status_code=404, detail="Avviso non trovato")
    n.cancelled = True
    db.commit()
    audit.record(db, "service.notice", user=ctx.user, detail={"action": "annullato", "id": n.id})
    return {"ok": True}


# --- Help Desk ----------------------------------------------------------------------------------

class SupportIn(BaseModel):
    kind: Literal["assistenza", "malfunzionamento"]
    lang: Literal["it", "en"] = "it"
    subject: str = Field(min_length=3, max_length=200)
    body: str = Field(min_length=10, max_length=5000)
    section: str | None = Field(default=None, max_length=100)


def _support_out(r: SupportRequest) -> dict:
    return {"reference": r.reference, "kind": r.kind, "lang": r.lang, "subject": r.subject, "body": r.body,
            "section": r.section, "email": r.email, "created_at": _iso(r.created_at), "forwarded": r.forwarded}


@router.get("/helpdesk")
def helpdesk(db: Session = Depends(get_db), ctx: AuthCtx = Depends(get_current_user)) -> dict:
    hd = service_config.load(db, ctx.org_id)["helpdesk"]
    return {k: hd[k] for k in ("tollfree", "international", "hours", "languages")}


@router.post("/support")
def create_support(body: SupportIn, db: Session = Depends(get_db), ctx: AuthCtx = Depends(get_current_user),
                   sender: EmailSender = Depends(get_email_sender)) -> dict:
    r = SupportRequest(org_id=ctx.org_id, user_id=ctx.user.id, email=ctx.user.email, kind=body.kind, lang=body.lang,
                       subject=body.subject.strip(), body=body.body.strip(), section=body.section)
    db.add(r)
    db.flush()
    r.reference = f"HD-{datetime.now(timezone.utc).year}-{r.id:06d}"     # riferimento unico per il tracciamento
    db.commit()
    to = service_config.load(db, ctx.org_id)["helpdesk"]["email"]
    if to and not isinstance(sender, ConsoleEmailSender):
        try:
            sender.send(to, f"[{r.reference}] {r.kind}: {r.subject}",
                        f"Riferimento: {r.reference}\nDa: {r.email}\nLingua: {r.lang}\nTipo: {r.kind}\n"
                        f"Pagina: {r.section or '-'}\n\n{r.body}")
            r.forwarded = True
            db.commit()
        except Exception:      # la richiesta resta registrata e visibile al Supervisor anche se l'inoltro fallisce
            pass
    audit.record(db, "service.support", user=ctx.user, detail={"reference": r.reference, "kind": r.kind})
    return _support_out(r)


@router.get("/support")
def list_support(scope: Literal["mine", "all"] = "mine", db: Session = Depends(get_db),
                 ctx: AuthCtx = Depends(get_current_user)) -> list[dict]:
    q = db.query(SupportRequest).filter(SupportRequest.org_id == ctx.org_id)
    if scope == "all":
        if ctx.role not in ("admin", "owner"):
            raise HTTPException(status_code=403, detail="Operazione non consentita per il tuo ruolo")
    else:
        q = q.filter(SupportRequest.user_id == ctx.user.id)
    return [_support_out(r) for r in q.order_by(SupportRequest.id.desc()).limit(200)]


# --- configurazione -----------------------------------------------------------------------------

@router.get("/config")
def get_config(db: Session = Depends(get_db), ctx: AuthCtx = Depends(SUPERVISOR)) -> dict:
    return service_config.load(db, ctx.org_id)


@router.put("/config")
def put_config(body: dict, db: Session = Depends(get_db), ctx: AuthCtx = Depends(SUPERVISOR)) -> dict:
    try:
        cfg = service_config.save(db, ctx.org_id, body, _who(ctx))
    except service_config.ConfigError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    audit.record(db, "service.config", user=ctx.user, detail={"sections": sorted(body.keys())})
    return cfg


# --- posta in uscita ----------------------------------------------------------------------------

class MailTestIn(BaseModel):
    to: str = Field(min_length=3, max_length=320)


@router.get("/mail")
def get_mail(db: Session = Depends(get_db), ctx: AuthCtx = Depends(SUPERVISOR)) -> dict:
    return mail_config.public(db, ctx.org_id)


@router.put("/mail")
def put_mail(body: dict, db: Session = Depends(get_db), ctx: AuthCtx = Depends(SUPERVISOR)) -> dict:
    try:
        out = mail_config.save(db, ctx.org_id, body, _who(ctx))
    except mail_config.MailConfigError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    # mai la password nel registro: solo se è stata cambiata o cancellata
    pw = "cancellata" if body.get("clear_password") else "cambiata" if body.get("password") else "invariata"
    audit.record(db, "service.mail", user=ctx.user,
                 detail={"action": "salvata", "enabled": out["enabled"], "host": out["host"], "port": out["port"],
                         "security": out["security"], "from": out["from_address"], "password": pw})
    return out


@router.post("/mail/test")
def test_mail(body: MailTestIn, db: Session = Depends(get_db), ctx: AuthCtx = Depends(SUPERVISOR)) -> dict:
    to = body.to.strip().lower()
    if not service_config.EMAIL_RE.match(to):
        raise HTTPException(status_code=422, detail="L'indirizzo del destinatario non è valido.")
    cfg = mail_config.stored(db, ctx.org_id)
    sender = mail_config.sender_for_org(db, ctx.org_id)
    src = mail_config.source(cfg)
    server = mail_config.server_label(cfg)
    name = mail_config.DEFAULT_FROM_NAME
    try:
        sender.send(to, f"{name} – e-mail di prova",
                    f"Questa è un'e-mail di prova inviata da {name} ({_who(ctx) or 'Supervisor'}).\n"
                    "Se la ricevi, la posta in uscita è configurata correttamente.")
        if src == "console":
            ok, message = False, ("Nessun server di posta configurato: l'e-mail è stata solo scritta nel log "
                                  "dell'applicazione, non spedita.")
        else:
            ok, message = True, (f"E-mail di prova inviata con {server}: controlla la casella del destinatario "
                                 "(anche lo spam).")
    except Exception as exc:      # l'esito va mostrato al Supervisor, non trasformato in un 500
        ok, message = False, f"{mail_config.describe_error(exc)} Server usato: {server}."
    audit.record(db, "service.mail", outcome="ok" if ok else "fail", user=ctx.user,
                 detail={"action": "prova", "to": to, "source": src})
    return {"ok": ok, "message": message, "source": src}


# --- manuali ------------------------------------------------------------------------------------

@router.get("/manuals")
def list_manuals(ctx: AuthCtx = Depends(get_current_user)) -> list[dict]:
    return manuals.available(ctx.role)


@router.get("/manuals/{key}.pdf")
def manual_pdf(key: str, db: Session = Depends(get_db), ctx: AuthCtx = Depends(get_current_user)) -> Response:
    item = next((m for m in manuals.available(ctx.role) if m["key"] == key), None)
    if item is None:      # need to know: il manuale del Supervisor non è visibile allo User
        raise HTTPException(status_code=404, detail="Manuale non disponibile")
    data = manuals.pdf(key, service_config.load(db, ctx.org_id))
    return Response(content=data, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{item["filename"]}"'})


# --- flussi anagrafica e ruoli ------------------------------------------------------------------

def _import_out(r: DirectoryImport) -> dict:
    return {"id": r.id, "kind": r.kind, "filename": r.filename, "origin": r.origin, "outcome": r.outcome,
            "counts": r.counts, "errors": r.errors, "run_by": r.run_by, "created_at": _iso(r.created_at)}


@router.get("/directory/imports")
def list_imports(db: Session = Depends(get_db), ctx: AuthCtx = Depends(SUPERVISOR)) -> list[dict]:
    rows = (db.query(DirectoryImport).filter(DirectoryImport.org_id == ctx.org_id)
            .order_by(DirectoryImport.id.desc()).limit(100).all())
    return [_import_out(r) for r in rows]


@router.post("/directory/{kind}")
async def upload_directory(kind: Literal["users", "roles"], file: UploadFile = File(...),
                           dry_run: bool = Query(False), db: Session = Depends(get_db),
                           ctx: AuthCtx = Depends(SUPERVISOR)) -> dict:
    content = await file.read(directory.MAX_BYTES + 1)
    return directory.run(db, ctx.org_id, kind, content, filename=file.filename, origin="upload",
                         who=_who(ctx), user=ctx.user, dry_run=dry_run)
