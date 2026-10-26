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


def last_check(row: ProviderKey) -> tuple[bool | None, str | None]:
    """Esito più recente tra verifica gratuita e prova di richiesta: (ok, code); (None, None) se mai verificata."""
    checks = [(row.auth_at, row.auth_ok, row.auth_code), (row.req_at, row.req_ok, row.req_code)]
    checks = [c for c in checks if c[0] is not None and c[2] is not None]
    if not checks:
        return None, None
    _, ok, code = max(checks, key=lambda c: _naive(c[0]))
    return ok, code


def _naive(dt):
    return dt.replace(tzinfo=None) if dt.tzinfo is not None else dt


def failing_providers(db: Session, org_id: int) -> set[str]:
    """Provider la cui ultima verifica è un fallimento definitivo (chiave rifiutata/senza permessi)."""
    from app.ai.key_check import DEFINITIVE  # lazy: key_check non dipende dai modelli ORM

    out = set()
    for row in db.query(ProviderKey).filter(ProviderKey.org_id == org_id).all():
        ok, code = last_check(row)
        if ok is False and code in DEFINITIVE:
            out.add(row.provider)
    return out
