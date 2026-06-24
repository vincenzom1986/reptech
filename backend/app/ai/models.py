from __future__ import annotations

import os

CURATED_MODELS: list[dict] = [
    {"id": "anthropic/claude-opus-4-8", "label": "Opus 4.8 · risultati migliori", "tier": "top", "provider": "anthropic"},
    {"id": "openai/gpt-4o", "label": "GPT-4o · alta qualità", "tier": "top", "provider": "openai"},
    {"id": "anthropic/claude-sonnet-4-6", "label": "Sonnet 4.6 · bilanciato", "tier": "balanced", "provider": "anthropic"},
    {"id": "anthropic/claude-haiku-4-5-20251001", "label": "Haiku 4.5 · veloce/economico", "tier": "cheap", "provider": "anthropic"},
    {"id": "openai/gpt-4o-mini", "label": "GPT-4o mini · economico", "tier": "cheap", "provider": "openai"},
    {"id": "openrouter/deepseek/deepseek-chat:free", "label": "DeepSeek (gratis) · OpenRouter", "tier": "free", "provider": "openrouter"},
]

PROVIDER_ENV = {
    "anthropic": "ANTHROPIC_API_KEY",
    "openai": "OPENAI_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
}


def available_models() -> list[dict]:
    # .get() (non subscript) così un provider non mappato non solleva KeyError:
    # il modello viene semplicemente filtrato fuori. /ai/models non deve mai fallire.
    return [
        m for m in CURATED_MODELS
        if (env := PROVIDER_ENV.get(m["provider"])) and os.environ.get(env)
    ]
