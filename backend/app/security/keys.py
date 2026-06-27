from __future__ import annotations

import os

from sqlalchemy.orm import Session

from app.ai.models import PROVIDER_ENV
from app.models import ProviderKey
from app.security.crypto import decrypt


def resolve_api_key(provider: str, db: Session | None = None, org_id: int | None = None) -> str | None:
    """Chiave per il provider scoped all'org: DB (cifrata) ha precedenza sull'env.
    Una lettura DB è SEMPRE org-scoped: avviene solo quando ENTRAMBI `db` e `org_id`
    sono forniti (mai per provider soltanto → leak chiuso). Senza contesto org si
    degrada in sicurezza all'env (chiavi env a livello istanza, condivise — accettabile).
    None se assente/sconosciuto."""
    if provider not in PROVIDER_ENV:
        return None
    if db is not None and org_id is not None:
        row = db.get(ProviderKey, (org_id, provider))
        if row is not None:
            return decrypt(row.encrypted_key)
    return os.environ.get(PROVIDER_ENV[provider])


def configured_providers(db: Session, org_id: int) -> set[str]:
    """Provider con una chiave disponibile per questa org (DB oppure env di istanza)."""
    return {
        prov for prov, env in PROVIDER_ENV.items()
        if db.get(ProviderKey, (org_id, prov)) is not None
        or os.environ.get(env)
    }
