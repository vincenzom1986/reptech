from __future__ import annotations

import logging
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr
from typing import Protocol

from app.config import settings

log = logging.getLogger("app.email")


class EmailSender(Protocol):
    def send(self, to: str, subject: str, body: str) -> str | None: ...  # ritorna dev_link se non spedito


class ConsoleEmailSender:
    def send(self, to: str, subject: str, body: str) -> str | None:
        log.info("EMAIL (console) to=%s subject=%s\n%s", to, subject, body)
        return body  # il body contiene il link → ritornato come dev_link


SMTP_TIMEOUT = 20      # secondi: un server che non risponde non deve bloccare la richiesta


class SmtpEmailSender:
    """Invio SMTP. Senza argomenti usa le variabili d'ambiente SMTP_* (comportamento storico, STARTTLS)."""

    def __init__(self, host: str | None = None, port: int | None = None, security: str = "starttls",
                 user: str | None = None, password: str | None = None, from_addr: str | None = None,
                 from_name: str | None = None, timeout: float = SMTP_TIMEOUT):
        env = host is None
        self.host = settings.smtp_host if env else host
        self.port = (settings.smtp_port if env else port) or (465 if security == "ssl" else 587)
        self.security = security
        self.user = settings.smtp_user if env else user
        self.password = settings.smtp_password if env else password
        self.from_addr = (settings.smtp_from if env else from_addr) or self.user or ""
        self.from_name = from_name
        self.timeout = timeout

    def __repr__(self) -> str:      # mai la password nei log
        return f"SmtpEmailSender(host={self.host!r}, port={self.port}, security={self.security!r})"

    def send(self, to: str, subject: str, body: str) -> str | None:
        msg = EmailMessage()
        msg["From"] = formataddr((self.from_name, self.from_addr)) if self.from_name else self.from_addr
        msg["To"] = to; msg["Subject"] = subject
        msg.set_content(body)
        if self.security == "ssl":
            conn = smtplib.SMTP_SSL(self.host, self.port, timeout=self.timeout, context=ssl.create_default_context())
        else:
            conn = smtplib.SMTP(self.host, self.port, timeout=self.timeout)
        with conn as s:
            if self.security == "starttls":
                s.starttls(context=ssl.create_default_context())
            if self.user and self.password:
                s.login(self.user, self.password)
            s.send_message(msg)
        return None


def get_email_sender() -> EmailSender:
    return SmtpEmailSender() if settings.smtp_host else ConsoleEmailSender()
