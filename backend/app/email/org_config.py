"""Posta in uscita configurabile da «Amministrazione», una per organizzazione.

Le impostazioni stanno in `ServiceConfig.data["mail"]` (nessuna migrazione). La password è salvata cifrata
(`crypto.encrypt`) e non esce mai dalle risposte: il client vede solo `password_set`.

Precedenza dell'invio: configurazione dell'organizzazione se attiva → variabili d'ambiente SMTP_* → console
(solo fuori produzione; in produzione, senza server, l'invio fallisce con un messaggio chiaro).
"""
from __future__ import annotations

import socket
import smtplib
import ssl
from typing import Any

from sqlalchemy.orm import Session

from app.config import settings
from app.email.sender import ConsoleEmailSender, EmailSender, SmtpEmailSender
from app.models import ServiceConfig, User
from app.security import crypto

KEY = "mail"
SECURITY = ("starttls", "ssl", "none")
DEFAULT_FROM_NAME = "EY RepTech"
EMPTY: dict[str, Any] = {"enabled": False, "host": "", "port": 587, "security": "starttls",
                         "username": "", "from_address": "", "from_name": DEFAULT_FROM_NAME, "password_enc": ""}


class MailConfigError(ValueError):
    pass


class MailNotConfigured(RuntimeError):
    """Produzione senza alcun server di posta: meglio un errore chiaro che un invio finto nel log."""


class UnconfiguredSender:
    def send(self, to: str, subject: str, body: str) -> str | None:
        raise MailNotConfigured("posta in uscita non configurata")

SOURCE_LABEL = {"interfaccia": "configurazione di Amministrazione › Posta in uscita",
                "ambiente": "variabili d'ambiente dell'installazione",
                "console": "nessun server (solo log)", "nessuna": "nessun server configurato"}


def _row(db: Session, org_id: int) -> ServiceConfig | None:
    return db.query(ServiceConfig).filter(ServiceConfig.org_id == org_id).first()


def stored(db: Session, org_id: int) -> dict:
    row = _row(db, org_id)
    raw = (row.data or {}).get(KEY) if row else None
    return {**EMPTY, **(raw if isinstance(raw, dict) else {})}


def source(cfg: dict) -> str:
    """Da dove partirebbe la posta: «interfaccia», «ambiente» (SMTP_HOST), «console» (solo log, fuori
    produzione) o «nessuna» (produzione senza server: l'invio fallisce)."""
    if cfg.get("enabled") and cfg.get("host"):
        return "interfaccia"
    if settings.smtp_host:
        return "ambiente"
    return "nessuna" if settings.is_prod else "console"


def server_label(cfg: dict) -> str:
    """Server effettivamente usato, per i messaggi al Supervisor (mai credenziali)."""
    src = source(cfg)
    if src == "interfaccia":
        return f"{cfg['host']}:{cfg['port']}, {SOURCE_LABEL[src]}"
    if src == "ambiente":
        return f"{settings.smtp_host}:{settings.smtp_port}, {SOURCE_LABEL[src]}"
    return SOURCE_LABEL[src]


def public(db: Session, org_id: int) -> dict:
    cfg = stored(db, org_id)
    out = {k: cfg[k] for k in ("enabled", "host", "port", "security", "username", "from_address",
                                       "from_name")}
    return {**out, "password_set": bool(cfg.get("password_enc")), "source": source(cfg),
            "env_configured": bool(settings.smtp_host)}


def _text(v: Any, field: str, limit: int) -> str:
    if v is None:
        return ""
    if not isinstance(v, str) or len(v) > limit:
        raise MailConfigError(f"«{field}»: testo non valido (massimo {limit} caratteri).")
    return v.strip()


def validate(body: dict, current: dict) -> dict:
    """Nuova configurazione a partire dal body del PUT; la password vuota o assente resta quella di prima."""
    from app.service.config import EMAIL_RE
    if not isinstance(body, dict):
        raise MailConfigError("Impostazioni non valide.")
    cfg = dict(current)
    cfg["enabled"] = bool(body.get("enabled", current["enabled"]))
    cfg["host"] = _text(body.get("host", current["host"]), "Server SMTP", 255)
    try:
        port = int(body.get("port", current["port"]))
    except (TypeError, ValueError) as exc:
        raise MailConfigError("La porta deve essere un numero tra 1 e 65535.") from exc
    if not 1 <= port <= 65535:
        raise MailConfigError("La porta deve essere un numero tra 1 e 65535.")
    cfg["port"] = port
    sec = body.get("security", current["security"])
    if sec not in SECURITY:
        raise MailConfigError("Sicurezza della connessione non prevista (ammesse: STARTTLS, SSL, nessuna).")
    cfg["security"] = sec
    cfg["username"] = _text(body.get("username", current["username"]), "Utente", 320)
    cfg["from_address"] = _text(body.get("from_address", current["from_address"]), "Mittente", 320)
    name = body.get("from_name", current["from_name"])
    if name is None or (isinstance(name, str) and not name.strip()):
        name = DEFAULT_FROM_NAME
    name = _text(name, "Nome del mittente", 100)
    if any(c in name for c in "\r\n"):
        raise MailConfigError("Il nome del mittente non può andare a capo.")
    cfg["from_name"] = name
    if not cfg["from_address"] and EMAIL_RE.match(cfg["username"]):
        cfg["from_address"] = cfg["username"]       # per Gmail il mittente è l'account stesso
    if cfg["from_address"] and not EMAIL_RE.match(cfg["from_address"]):
        raise MailConfigError("Il mittente non è un indirizzo e-mail valido.")
    if cfg["enabled"]:
        if not cfg["host"]:
            raise MailConfigError("Per attivare la posta in uscita va indicato il server SMTP.")
        if not cfg["from_address"]:
            raise MailConfigError("Per attivare la posta in uscita va indicato il mittente.")
    password = body.get("password")
    if body.get("clear_password"):
        cfg["password_enc"] = ""
    elif password:
        if not isinstance(password, str) or len(password) > 512:
            raise MailConfigError("Password non valida.")
        cfg["password_enc"] = crypto.encrypt(password)
    return cfg


def save(db: Session, org_id: int, body: dict, who: str | None) -> dict:
    cfg = validate(body, stored(db, org_id))
    row = _row(db, org_id)
    if row is None:
        row = ServiceConfig(org_id=org_id, data={})
        db.add(row)
    row.data = {**(row.data or {}), KEY: cfg}         # nuovo dict: SQLAlchemy registra la modifica del JSON
    row.updated_by = who
    db.commit()
    return public(db, org_id)


def _from_cfg(cfg: dict) -> SmtpEmailSender:
    password = crypto.decrypt(cfg["password_enc"]) if cfg.get("password_enc") else None
    return SmtpEmailSender(host=cfg["host"], port=cfg["port"], security=cfg["security"],
                           user=cfg["username"] or None, password=password, from_addr=cfg["from_address"],
                           from_name=cfg["from_name"])


def sender_for_org(db: Session, org_id: int | None) -> EmailSender:
    if org_id is not None:
        cfg = stored(db, org_id)
        if source(cfg) == "interfaccia":
            return _from_cfg(cfg)
    if settings.smtp_host:
        return SmtpEmailSender()
    return UnconfiguredSender() if settings.is_prod else ConsoleEmailSender()


class RecipientOrgSender:
    """Mittente per la posta fuori da una sessione (verifica, reset password, preavvisi di scadenza):
    usa la configurazione dell'organizzazione del destinatario, se è un utente noto."""

    def __init__(self, db: Session):
        self.db = db

    def send(self, to: str, subject: str, body: str) -> str | None:
        user = self.db.query(User).filter(User.email == to.lower()).first()
        return sender_for_org(self.db, user.org_id if user else None).send(to, subject, body)


def describe_error(exc: BaseException) -> str:
    """Messaggio leggibile in italiano; non contiene mai la password."""
    if isinstance(exc, MailNotConfigured):
        return ("Posta in uscita non configurata: in Amministrazione › Posta in uscita compila il server, "
                "spunta «Usa questa configurazione» e salva.")
    if isinstance(exc, smtplib.SMTPAuthenticationError):
        return ("Autenticazione rifiutata dal server di posta: controlla utente e password. Per Gmail serve la "
                "verifica in due passaggi e una «password per le app», non la password dell'account.")
    if isinstance(exc, smtplib.SMTPSenderRefused):
        return "Il server ha rifiutato il mittente: deve coincidere con l'account con cui ti autentichi."
    if isinstance(exc, smtplib.SMTPRecipientsRefused):
        return "Il server ha rifiutato l'indirizzo del destinatario."
    if isinstance(exc, smtplib.SMTPNotSupportedError):
        return ("Il server non supporta l'operazione richiesta (STARTTLS o autenticazione): controlla la "
                "sicurezza della connessione e la porta.")
    if isinstance(exc, smtplib.SMTPServerDisconnected):
        return ("Il server di posta ha chiuso la connessione: controlla la sicurezza della connessione e la porta "
                "(STARTTLS di solito 587, SSL 465).")
    if isinstance(exc, smtplib.SMTPResponseException):
        return f"Il server di posta ha risposto con un errore (codice {exc.smtp_code})."
    if isinstance(exc, smtplib.SMTPException):
        return "Errore nel dialogo con il server di posta."
    if isinstance(exc, ssl.SSLError):
        return ("Errore TLS/SSL: controlla la sicurezza della connessione e la porta (STARTTLS di solito 587, "
                "SSL 465).")
    if isinstance(exc, (socket.timeout, TimeoutError)):
        return ("Il server di posta non risponde entro il tempo massimo: controlla server e porta e che la rete "
                "consenta connessioni in uscita.")
    if isinstance(exc, socket.gaierror):
        return "Server di posta non trovato: controlla il nome del server SMTP."
    if isinstance(exc, ConnectionRefusedError):
        return "Connessione rifiutata dal server di posta: controlla server e porta."
    if isinstance(exc, OSError):
        return "Impossibile collegarsi al server di posta: controlla server, porta e rete."
    return "Invio non riuscito per un errore imprevisto."
