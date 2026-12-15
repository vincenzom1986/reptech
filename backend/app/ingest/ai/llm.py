from __future__ import annotations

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
    temperature: float | None = None,
    api_key: str | None = None,
    api_base: str | None = None,
    api_version: str | None = None,
    reasoning_effort: str | None = None,
) -> str:
    """`api_key`/`api_base`/`api_version` espliciti hanno precedenza (es. endpoint Foundry salvato
    nelle impostazioni RDI); senza, la chiave si risolve per org (DB) o da env."""
    import litellm  # import lazy: i test non importano la rete

    from app.security.keys import resolve_api_key  # lazy: evita accoppiamento all'avvio

    chosen = model
    if chosen is None:
        if db is not None and org_id is not None:
            from app.ai.models import resolve_default_model  # lazy: evita ciclo llm <-> models
            chosen = resolve_default_model(db, org_id)
        else:
            chosen = settings.llm_model
    api_key = api_key or resolve_api_key(chosen.split("/")[0], db, org_id)
    extra = {"api_key": api_key} if api_key else {}
    if api_base:
        extra["api_base"] = api_base
    if api_version:
        extra["api_version"] = api_version
    if reasoning_effort:
        # modelli a ragionamento (GPT-6 Sol…): rifiutano la temperatura, che quindi non si invia
        extra["reasoning_effort"] = reasoning_effort
        # LiteLLM non conosce ancora tutti i modelli a ragionamento (es. gpt-6-sol) e scarterebbe il parametro
        extra["allowed_openai_params"] = ["reasoning_effort"]
    elif temperature is not None:
        extra["temperature"] = temperature
    response = litellm.completion(
        model=chosen,
        messages=messages,
        response_format=response_format,
        timeout=timeout,
        **extra,
    )
    return response.choices[0].message.content or ""
