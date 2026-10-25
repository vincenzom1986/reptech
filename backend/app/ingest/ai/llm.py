from __future__ import annotations

import math
from typing import TYPE_CHECKING

from app.config import settings

if TYPE_CHECKING:
    from sqlalchemy.orm import Session


def complete(
    messages: list[dict],
    *,
    model: str | None = None,
    db: "Session | None" = None,
    org_id: int | None = None,
    response_format=None,
    timeout: float = 30.0,
    offline: bool = False,
    bypass_switch: bool = False,
) -> str:
    """Unico imbuto verso LiteLLM.

    - `offline=True`: solo per il pacchetto `ml/` e le CLI di sviluppo; modello da
      `settings.llm_model` se non indicato e chiave dall'env del server.
    - altrimenti: la policy (`ensure_ai_allowed`) gira PRIMA di importare litellm →
      AI spenta o chiamata senza org = AiDisabledError, nessuna rete; la chiave viene
      solo dalla ProviderKey dell'org. `bypass_switch=True` serve solo alla prova di
      una chiave (permessa anche con l'AI spenta)."""
    from app.security.keys import resolve_api_key  # lazy: evita accoppiamento all'avvio

    if offline:
        chosen = model or settings.llm_model
        api_key = resolve_api_key(chosen.split("/")[0])
    else:
        from app.ai.policy import ensure_ai_allowed  # lazy: evita ciclo llm <-> models

        ensure_ai_allowed(db, org_id, bypass_switch=bypass_switch)
        chosen = model
        if chosen is None:
            from app.ai.models import resolve_default_model  # lazy: evita ciclo llm <-> models
            chosen = resolve_default_model(db, org_id)
        api_key = resolve_api_key(chosen.split("/")[0], db, org_id)
        if not api_key or not api_key.strip():
            # chiave assente o vuota: senza api_key esplicita LiteLLM leggerebbe da solo l'env del server:
            # per le richieste di un'org vale solo la sua chiave salvata
            from app.ai.errors import NoProviderConfiguredError
            raise NoProviderConfiguredError()

    import litellm  # import lazy: i test non importano la rete

    extra = {"api_key": api_key} if api_key else {}
    if offline:
        response = litellm.completion(model=chosen, messages=messages,
                                      response_format=response_format, timeout=timeout, **extra)
        return response.choices[0].message.content or ""

    # F2: ogni chiamata dell'org finisce nel registro `ai_usage` (sessione propria, mai un errore)
    from app.ai.usage import record_usage
    bind = db.get_bind()
    feature = "key_test" if bypass_switch else None
    try:
        response = litellm.completion(
            model=chosen,
            messages=messages,
            response_format=response_format,
            timeout=timeout,
            **extra,
        )
    except Exception:
        # errore del provider: si registra (ingresso stimato, uscita 0) e si rilancia
        record_usage(bind, org_id=org_id, model=chosen, tokens_in=_estimate_tokens(_chars_of(messages)),
                     tokens_out=0, estimated=True, status="error", feature=feature)
        raise
    content = response.choices[0].message.content or ""
    tokens_in, tokens_out, estimated = _usage_tokens(response, messages, content)
    record_usage(bind, org_id=org_id, model=chosen, tokens_in=tokens_in, tokens_out=tokens_out,
                 estimated=estimated, status="ok", feature=feature)
    return content


def _estimate_tokens(chars: int) -> int:
    """Stima grezza quando il provider non dichiara i token: ~4 caratteri per token."""
    return math.ceil(chars / 4)


def _chars_of(messages: list[dict]) -> int:
    total = 0
    for m in messages:
        c = m.get("content") if isinstance(m, dict) else None
        total += len(c) if isinstance(c, str) else len(str(c or ""))
    return total


def _usage_tokens(response, messages: list[dict], content: str) -> tuple[int, int, bool]:
    """Token da `response.usage`; quelli mancanti (alcuni provider/OpenRouter) stimati chars/4."""
    usage = getattr(response, "usage", None)
    t_in = getattr(usage, "prompt_tokens", None) if usage is not None else None
    t_out = getattr(usage, "completion_tokens", None) if usage is not None else None
    estimated = False
    if not isinstance(t_in, int) or isinstance(t_in, bool):
        t_in, estimated = _estimate_tokens(_chars_of(messages)), True
    if not isinstance(t_out, int) or isinstance(t_out, bool):
        t_out, estimated = _estimate_tokens(len(content)), True
    return t_in, t_out, estimated
