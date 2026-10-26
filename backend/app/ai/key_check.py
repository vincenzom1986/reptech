"""Verifica delle chiavi dei provider AI senza spendere token.

Si usano gli endpoint di ELENCO dei provider (gratuiti), mai una generazione.
Lo stesso classificatore serve anche alla prova di richiesta vera (`/test`):
i messaggi per l'utente sono in italiano e non contengono mai testo del provider."""
from __future__ import annotations

import re

import httpx

PROVIDER_LABEL = {
    "anthropic": "Anthropic (Claude)",
    "openai": "OpenAI",
    "openrouter": "OpenRouter",
    "gemini": "Google Gemini",
}

CODES = ("ok", "invalid", "forbidden", "credit", "rate", "model", "network", "unknown")
# fallimenti che non si sistemano da soli: la chiave va cambiata
DEFINITIVE = frozenset({"invalid", "forbidden"})

_TIMEOUT = 10.0


def http_get(url: str, headers: dict, timeout: float = _TIMEOUT) -> tuple[int, object]:
    """Unico punto di rete del modulo (i test lo sostituiscono). Ritorna (status, json|None).
    Un timeout o un errore di connessione si propaga come eccezione di httpx."""
    resp = httpx.get(url, headers=headers, timeout=timeout)
    try:
        body = resp.json()
    except ValueError:
        body = None
    return resp.status_code, body


def _request(provider: str, key: str) -> tuple[str, dict]:
    """URL e header della verifica gratuita. La chiave va SEMPRE in un header, mai nell'URL."""
    if provider == "anthropic":
        return "https://api.anthropic.com/v1/models", {"x-api-key": key, "anthropic-version": "2023-06-01"}
    if provider == "openai":
        return "https://api.openai.com/v1/models", {"Authorization": f"Bearer {key}"}
    if provider == "openrouter":
        return "https://openrouter.ai/api/v1/auth/key", {"Authorization": f"Bearer {key}"}
    if provider == "gemini":
        return "https://generativelanguage.googleapis.com/v1beta/models", {"x-goog-api-key": key}
    raise ValueError(f"provider sconosciuto: {provider}")


def message_for(code: str | None, provider: str, kind: str = "auth", credit_usd: float | None = None) -> str | None:
    """Messaggio per l'utente costruito dal solo codice (kind = auth | request)."""
    if code is None:
        return None
    label = PROVIDER_LABEL.get(provider, provider)
    if code == "ok":
        if kind == "request":
            return "Richiesta di prova riuscita: il modello ha risposto."
        msg = "Chiave valida: il servizio l'ha accettata."
        if credit_usd is not None:
            msg += f" Credito residuo: {format_usd(credit_usd)} USD."
        return msg
    return {
        "invalid": f"Chiave rifiutata dal servizio: controlla di averla copiata per intero e che sia di {label}.",
        "forbidden": "Chiave riconosciuta ma senza i permessi necessari: controllali sul sito del provider.",
        "credit": "Chiave valida ma credito esaurito: ricaricalo dal sito del servizio.",
        "rate": "Troppe richieste: riprova tra qualche minuto.",
        "model": "Il modello di prova non è disponibile con questa chiave.",
        "network": "Impossibile raggiungere il servizio.",
    }.get(code, "Risposta inattesa dal servizio: riprova più tardi.")


def format_usd(value: float) -> str:
    """12.5 -> '12,50' (formato italiano, due decimali)."""
    return f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


_CREDIT_RE = re.compile(r"credit|insufficient[_ ]quota|billing|balance is too low|payment required|quota exceeded|exceeded your current quota",
                        re.IGNORECASE)
_MODEL_RE = re.compile(r"model[^.]{0,40}(not found|does not exist|not available|unavailable|not supported)"
                       r"|no endpoints found|unknown model|invalid model", re.IGNORECASE)
# Gemini risponde 400 (non 401) a una chiave sbagliata; alcuni provider scrivono solo il testo
_INVALID_RE = re.compile(r"api key not valid|invalid api key|incorrect api key|invalid x-api-key|invalid[_ ]api[_ ]key|authentication[_ ]error",
                         re.IGNORECASE)
_STATUS_RE = re.compile(r"\b(401|402|403|404|408|429)\b")
_BY_STATUS = {401: "invalid", 402: "credit", 403: "forbidden", 404: "model", 408: "network", 429: "rate"}
# nomi delle eccezioni di litellm/httpx (si confronta il nome: litellm non si importa qui)
_BY_CLASS = {
    "AuthenticationError": "invalid",
    "PermissionDeniedError": "forbidden",
    "NotFoundError": "model",
    "RateLimitError": "rate",
    "Timeout": "network",
    "APITimeoutError": "network",
    "APIConnectionError": "network",
    "TimeoutException": "network",
    "ConnectError": "network",
    "ConnectTimeout": "network",
    "ReadTimeout": "network",
    "TimeoutError": "network",
    "ConnectionError": "network",
    "ServiceUnavailableError": "network",
}


def classify(status: int | None = None, exc: BaseException | None = None, text: str = "") -> str:
    """Codice dell'esito da status HTTP e/o eccezione. Il testo serve solo a distinguere
    credito esaurito e modello mancante, mai a costruire il messaggio."""
    if exc is not None:
        text = f"{text} {exc}"
        if status is None:
            sc = getattr(exc, "status_code", None)
            status = sc if isinstance(sc, int) else None
    if status is not None and 200 <= status < 300:
        return "ok"
    if _CREDIT_RE.search(text) or status == 402:
        return "credit"
    if status in _BY_STATUS:
        return _BY_STATUS[status]
    if exc is not None:
        for cls in type(exc).__mro__:
            if cls.__name__ in _BY_CLASS:
                return _BY_CLASS[cls.__name__]
    if _INVALID_RE.search(text):
        return "invalid"
    if _MODEL_RE.search(text):
        return "model"
    m = _STATUS_RE.search(text)
    if m:
        return _BY_STATUS[int(m.group(1))]
    return "unknown"


def check_key(provider: str, key: str) -> dict:
    """Verifica gratuita: {code, credit_usd}. Non solleva mai (rete giù = code "network")."""
    url, headers = _request(provider, key)
    try:
        status, body = http_get(url, headers, _TIMEOUT)
    except Exception as exc:  # noqa: BLE001 — timeout/connessione o errore imprevisto
        code = classify(exc=exc)
        return {"code": code if code != "unknown" else "network", "credit_usd": None}
    code = classify(status=status, text="" if 200 <= status < 300 else _safe_text(body))
    credit = _openrouter_credit(body) if provider == "openrouter" and code == "ok" else None
    if credit is not None and credit <= 0:
        code = "credit"
    return {"code": code, "credit_usd": credit}


def _safe_text(body: object) -> str:
    return str(body)[:500] if body is not None else ""


def _openrouter_credit(body: object) -> float | None:
    """Credito residuo della chiave OpenRouter (`data.limit_remaining`, USD); None se senza limite."""
    data = body.get("data") if isinstance(body, dict) else None
    if not isinstance(data, dict):
        return None
    rem = data.get("limit_remaining")
    if isinstance(rem, (int, float)) and not isinstance(rem, bool):
        return round(float(rem), 2)
    return None


_PREFIX = {"anthropic": ("sk-ant-",), "openrouter": ("sk-or-",), "gemini": ("AIza", "AQ.")}


def format_ok(provider: str, key: str | None) -> bool | None:
    """La chiave somiglia al provider? Confronta solo i primi caratteri."""
    if not key:
        return None
    key = key.strip()
    if provider == "openai":
        return key.startswith("sk-") and not key.startswith(("sk-ant-", "sk-or-"))
    prefixes = _PREFIX.get(provider)
    return key.startswith(prefixes) if prefixes else None
