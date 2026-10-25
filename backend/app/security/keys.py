from __future__ import annotations

import os

from sqlalchemy.orm import Session

from app.ai.models import PROVIDER_ENV
from app.models import ProviderKey
from app.security.crypto import decrypt


def resolve_api_key(provider: str, db: Session | None = None, org_id: int | None = None) -> str | None:
    """Chiave per il provider.

    Con contesto org (ENTRAMBI `db` e `org_id`) la chiave viene SOLO dalla ProviderKey
    salvata dall'org: l'env del server non vale mai per le richieste di un'org
    (None se l'org non ha salvato la chiave). Senza contesto org si legge l'env:
    è il percorso delle sole chiamate offline esplicite (`complete(..., offline=True)`).
    None se il provider è sconosciuto."""
    if provider not in PROVIDER_ENV:
        return None
    if db is not None and org_id is not None:
        row = db.get(ProviderKey, (org_id, provider))
        return decrypt(row.encrypted_key) if row is not None else None
    return os.environ.get(PROVIDER_ENV[provider])


def configured_providers(db: Session, org_id: int) -> set[str]:
    """Provider per cui l'org ha salvato una chiave (solo ProviderKey, mai l'env)."""
    return {prov for prov in PROVIDER_ENV if db.get(ProviderKey, (org_id, prov)) is not None}
