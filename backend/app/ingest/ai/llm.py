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


def _model_cost() -> dict:
    """Catalogo prezzi incluso in litellm (USD per token). Copia locale: nessuna rete."""
    import os
    os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")
    import litellm  # import lazy, come in complete()
    return getattr(litellm, "model_cost", None) or {}


# Il catalogo prezzi di litellm si carica in ~15-20 s la prima volta: lo si carica in un thread
# all'avvio e le richieste NON lo aspettano (rispondono «listino in caricamento»).
_PRICE_CATALOG = {"ready": False, "started": False}


def price_catalog_ready() -> bool:
    return bool(_PRICE_CATALOG["ready"])


def preload_price_catalog() -> None:
    """Avvia (una volta sola) il caricamento del catalogo in un thread; non blocca chi chiama."""
    import threading
    if _PRICE_CATALOG["started"]:
        return
    _PRICE_CATALOG["started"] = True

    def _go() -> None:
        try:
            _model_cost()
        except Exception:  # noqa: BLE001 — senza catalogo: nessun listino, ma niente «in caricamento» eterno
            pass
        finally:
            _PRICE_CATALOG["ready"] = True

    threading.Thread(target=_go, name="price-catalog", daemon=True).start()


def list_price_usd_per_mtok(model: str) -> tuple[float, float] | None:
    """Listino indicativo (USD per milione di token, ingresso/uscita) dal catalogo di litellm.

    Prova l'id completo e poi senza il prefisso del provider; None se il modello manca o il prezzo è 0."""
    try:
        catalog = _model_cost()
    except Exception:  # noqa: BLE001 — catalogo non disponibile: nessun listino
        return None
    candidates = [model]
    if "/" in model:
        candidates.append(model.split("/", 1)[1])
    for cand in candidates:
        entry = catalog.get(cand)
        if not isinstance(entry, dict):
            continue
        tin, tout = entry.get("input_cost_per_token"), entry.get("output_cost_per_token")
        if not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (tin, tout)):
            continue
        if not (math.isfinite(tin) and math.isfinite(tout)) or (tin <= 0 and tout <= 0):
            continue
        return round(tin * 1_000_000, 4), round(tout * 1_000_000, 4)
    return None
