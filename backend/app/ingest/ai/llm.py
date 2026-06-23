from __future__ import annotations

from app.config import settings


def complete(messages: list[dict], *, model: str | None = None, response_format=None, timeout: float = 30.0) -> str:
    import litellm  # import lazy: i test non importano la rete

    response = litellm.completion(
        model=model or settings.llm_model,
        messages=messages,
        response_format=response_format,
        timeout=timeout,
    )
    return response.choices[0].message.content or ""
