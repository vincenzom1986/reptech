from __future__ import annotations

from typing import TYPE_CHECKING

from app.config import settings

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
]

PROVIDER_ENV = {
    "anthropic": "ANTHROPIC_API_KEY",
    "openai": "OPENAI_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
    "gemini": "GEMINI_API_KEY",
}

# Default bilanciato/economico per provider (usato quando il provider del default
# globale non è configurato per l'org). Tutti presenti in CURATED_MODELS.
PROVIDER_DEFAULT_MODEL = {
    "anthropic": "anthropic/claude-sonnet-4-6",
    "openai": "openai/gpt-4o-mini",
    "gemini": "gemini/gemini-2.5-flash",
    "openrouter": "openrouter/deepseek/deepseek-chat",
}

_PROVIDER_PRIORITY = ["anthropic", "openai", "gemini", "openrouter"]


class NoProviderConfiguredError(Exception):
    """L'organizzazione non ha alcun provider LLM configurato (né DB né env)."""


def available_models(db: "Session", org_id: int) -> list[dict]:
    # Un modello compare se il suo provider ha una chiave configurata (DB o env) per questa org.
    # Import lazy per evitare il ciclo models <-> keys.
    from app.security.keys import configured_providers

    provs = configured_providers(db, org_id)
    return [m for m in CURATED_MODELS if m["provider"] in provs]


def resolve_default_model(db: "Session", org_id: int) -> str:
    """Modello di default usabile per l'org.

    Se il provider del default globale (`settings.llm_model`) è configurato per
    l'org lo mantiene; altrimenti sceglie il modello bilanciato del primo provider
    configurato per priorità. Solleva NoProviderConfiguredError se l'org non ha
    alcun provider (né DB né env)."""
    from app.security.keys import configured_providers  # lazy: evita ciclo models <-> keys

    provs = configured_providers(db, org_id)
    if not provs:
        raise NoProviderConfiguredError()
    default_provider = settings.llm_model.split("/")[0]
    if default_provider in provs:
        return settings.llm_model
    for prov in _PROVIDER_PRIORITY:
        if prov in provs:
            return PROVIDER_DEFAULT_MODEL[prov]
    return settings.llm_model  # difensivo: provs ⊆ PROVIDER_ENV ⊆ priority
