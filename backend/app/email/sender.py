from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage
from typing import Protocol

from app.config import settings

log = logging.getLogger("app.email")


class EmailSender(Protocol):
    def send(self, to: str, subject: str, body: str) -> str | None: ...  # ritorna dev_link se non spedito


class ConsoleEmailSender:
    def send(self, to: str, subject: str, body: str) -> str | None:
        log.info("EMAIL (console) to=%s subject=%s\n%s", to, subject, body)
        return body  # il body contiene il link → ritornato come dev_link


class SmtpEmailSender:
    def send(self, to: str, subject: str, body: str) -> str | None:
        msg = EmailMessage()
        msg["From"] = settings.smtp_from; msg["To"] = to; msg["Subject"] = subject
        msg.set_content(body)
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port) as s:
            s.starttls()
            if settings.smtp_user:
                s.login(settings.smtp_user, settings.smtp_password)
            s.send_message(msg)
        return None


def get_email_sender() -> EmailSender:
    return SmtpEmailSender() if settings.smtp_host else ConsoleEmailSender()
