from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

CURATED_MODELS: list[dict] = [
    {"id": "anthropic/claude-opus-4-8", "label": "Opus 4.8 · risultati migliori", "tier": "top", "provider": "anthropic"},
    {"id": "openai/gpt-4o", "label": "GPT-4o · alta qualità", "tier": "top", "provider": "openai"},
    {"id": "anthropic/claude-sonnet-4-6", "label": "Sonnet 4.6 · bilanciato", "tier": "balanced", "provider": "anthropic"},
    {"id": "anthropic/claude-haiku-4-5-20251001", "label": "Haiku 4.5 · veloce/economico", "tier": "cheap", "provider": "anthropic"},
    {"id": "openai/gpt-4o-mini", "label": "GPT-4o mini · economico", "tier": "cheap", "provider": "openai"},
    {"id": "gemini/gemini-2.5-flash", "label": "Gemini 2.5 Flash · economico/veloce", "tier": "cheap", "provider": "gemini"},
    {"id": "openrouter/deepseek/deepseek-chat", "label": "DeepSeek V3 · ottimo qualità/prezzo", "tier": "cheap", "provider": "openrouter"},
    {"id": "openrouter/meta-llama/llama-3.3-70b-instruct", "label": "Llama 3.3 70B · open, economico", "tier": "cheap", "provider": "openrouter"},
    {"id": "openrouter/deepseek/deepseek-chat:free", "label": "DeepSeek (gratis) · OpenRouter", "tier": "free", "provider": "openrouter"},
]

PROVIDER_ENV = {
    "anthropic": "ANTHROPIC_API_KEY",
    "openai": "OPENAI_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
    "gemini": "GEMINI_API_KEY",
}


def available_models(db: "Session") -> list[dict]:
    # Un modello compare se il suo provider ha una chiave configurata (DB o env).
    # Import lazy per evitare il ciclo models <-> keys.
    from app.security.keys import configured_providers

    provs = configured_providers(db)
    return [m for m in CURATED_MODELS if m["provider"] in provs]
