"""Errori comuni dell'AI opzionale: una base con `code` e un solo handler 409 (app/main.py)."""
from __future__ import annotations


class AiUnavailableError(Exception):
    """L'AI non è utilizzabile per questa richiesta. `code` sceglie il messaggio del 409."""

    code: str = "ai_unavailable"


class NoProviderConfiguredError(AiUnavailableError):
    """L'organizzazione non ha alcuna chiave LLM salvata (ProviderKey)."""

    code = "no_provider"


class AiDisabledError(AiUnavailableError):
    """L'AI è spenta per l'organizzazione (o la chiamata non ha un contesto org)."""

    code = "ai_disabled"


class AiCapReachedError(AiUnavailableError):
    """Tetto mensile AI raggiunto in modalità «blocca» (usato in F2)."""

    code = "cap_reached"

    def __init__(self, spent_eur: float = 0.0, cap_eur: float = 0.0) -> None:
        super().__init__(f"cap reached: {spent_eur} / {cap_eur}")
        self.spent_eur = float(spent_eur)
        self.cap_eur = float(cap_eur)
