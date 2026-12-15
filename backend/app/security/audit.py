"""Registro di sicurezza (RNF-SEC-OBB-010/011/012): scrittura, verifica della catena, allarmi.

`record` aggiunge un evento e fa COMMIT subito (anche quando la richiesta poi fallisce, come un
accesso errato): va chiamato dopo il commit dell'operazione che registra, non prima. Ogni evento
finisce anche nel log applicativo (logger "security", JSON in produzione) per il SIEM.
"""
from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.models import AuditEvent

logger = logging.getLogger("security")
GENESIS = "0" * 64
_LOCK_KEY = 726100   # pg_advisory_xact_lock: una catena, scritture serializzate

EVENT_LABEL = {
    "auth.login": "Accesso", "auth.logout": "Uscita", "auth.locked": "Account bloccato (troppi tentativi)",
    "auth.register": "Registrazione", "auth.verify": "Verifica e-mail", "auth.password_reset": "Reimpostazione password",
    "auth.password_change": "Cambio password", "auth.saml": "Accesso federato (SAML)",
    "service.notice": "Avviso di manutenzione", "service.config": "Configurazione del servizio",
    "service.support": "Richiesta all'Help Desk", "directory.import": "Flusso anagrafica/ruoli",
    "auth.accept_invite": "Accettazione invito", "auth.notice": "Condizioni d'uso accettate",
    "access.denied": "Accesso negato (ruolo)", "access.other_org": "Accesso negato (risorsa di altra organizzazione)",
    "org.invite": "Invito utente", "org.invite_revoke": "Invito revocato", "org.member_role": "Modifica ruolo",
    "org.member_remove": "Rimozione utente", "config.provider_key": "Chiave modello linguistico",
    "config.help": "Help online", "config.field_rule": "Controllo sui campi", "config.index": "Configurazione indici",
    "config.dictionary": "Dizionario", "config.reptech_params": "Parametri del motore",
    "config.non_private_accounts": "Account non privati", "config.model": "Modello attivato", "config.source": "Fonte automatica",
    "config.ai_deployments": "Deployment AI dichiarati", "config.ai_profile": "Profilo AI",
    "rdi.review": "Revisione di un caso (Classificazione testi)", "rdi.retry": "Riprova di un giro (Classificazione testi)",
    "project.create": "Progetto creato", "project.delete": "Progetto eliminato", "audit.export": "Esportazione del registro",
    "data.retention_policy": "Tempi di conservazione dei dati", "data.retention_purge": "Cancellazione per scadenza dei termini",
    "data.export": "Estrazione dei dati su richiesta", "data.delete": "Cancellazione dei dati su richiesta",
}
ALERT_EVENTS = ("auth.login", "auth.locked", "access.denied", "access.other_org")


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def compute_hash(prev: str, ts: str, org_id, user_id, user_email, event: str, outcome: str, detail, ip) -> str:
    payload = json.dumps([prev, ts, org_id, user_id, user_email, event, outcome, detail, ip],
                         sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def record(db: Session, event: str, *, outcome: str = "ok", org_id: int | None = None, user=None,
           email: str | None = None, detail: dict[str, Any] | None = None) -> AuditEvent:
    from app.observability import client_ip_var, request_id_var
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        from sqlalchemy import text
        db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _LOCK_KEY})
    last = db.query(AuditEvent.hash).order_by(AuditEvent.id.desc()).first()
    prev = last[0] if last else GENESIS
    uid = getattr(user, "id", None)
    mail = (email or getattr(user, "email", None) or None)
    org = org_id if org_id is not None else getattr(user, "org_id", None)
    ip = client_ip_var.get()
    ts = _now_iso()
    ev = AuditEvent(ts=ts, org_id=org, user_id=uid, user_email=mail, event=event, outcome=outcome,
                    detail=detail or None, ip=ip, request_id=(request_id_var.get() or None) and request_id_var.get()[:64],
                    prev_hash=prev, hash=compute_hash(prev, ts, org, uid, mail, event, outcome, detail or None, ip))
    db.add(ev)
    db.commit()
    (logger.warning if outcome == "fail" or event == "auth.locked" else logger.info)(
        "audit %s %s org=%s user=%s ip=%s", event, outcome, org, mail, ip)
    return ev


def verify_chain(db: Session) -> dict:
    """Ricalcola le impronte di tutto il registro nell'ordine di scrittura."""
    prev, n = GENESIS, 0
    for ev in db.query(AuditEvent).order_by(AuditEvent.id).yield_per(1000):
        n += 1
        if ev.prev_hash != prev or ev.hash != compute_hash(prev, ev.ts, ev.org_id, ev.user_id, ev.user_email,
                                                            ev.event, ev.outcome, ev.detail, ev.ip):
            return {"ok": False, "checked": n, "broken_at": ev.id}
        prev = ev.hash
    return {"ok": True, "checked": n, "broken_at": None}


def alerts(db: Session, org_id: int, hours: int = 24) -> dict:
    """Allarmi per il Supervisor: eventi di sicurezza falliti nelle ultime `hours` ore."""
    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    cut = since.replace(tzinfo=None) if db.bind.dialect.name == "sqlite" else since   # SQLite: datetime naive
    q = db.query(AuditEvent).filter(AuditEvent.org_id == org_id, AuditEvent.created_at >= cut)
    failed = locked = denied = 0
    for ev in q:
        if ev.event == "auth.login" and ev.outcome == "fail":
            failed += 1
        elif ev.event == "auth.locked":
            locked += 1
        elif ev.event in ("access.denied", "access.other_org"):
            denied += 1
    return {"hours": hours, "failed_logins": failed, "locked_accounts": locked, "denied_access": denied,
            "alert": locked > 0 or failed >= 10 or denied >= 10}
