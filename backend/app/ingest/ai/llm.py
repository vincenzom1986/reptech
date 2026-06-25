from __future__ import annotations

from app.config import settings


def complete(messages: list[dict], *, model: str | None = None, response_format=None, timeout: float = 30.0) -> str:
    import litellm  # import lazy: i test non importano la rete

    from app.security.keys import resolve_api_key  # lazy: evita accoppiamento all'avvio

    chosen = model or settings.llm_model
    api_key = resolve_api_key(chosen.split("/")[0])
    extra = {"api_key": api_key} if api_key else {}
    response = litellm.completion(
        model=chosen,
        messages=messages,
        response_format=response_format,
        timeout=timeout,
        **extra,
    )
    return response.choices[0].message.content or ""
