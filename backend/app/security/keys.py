from __future__ import annotations

import os

from sqlalchemy.orm import Session

from app.ai.models import PROVIDER_ENV
from app.db import SessionLocal
from app.models import ProviderKey
from app.security.crypto import decrypt


def _db_key(db: Session, provider: str) -> str | None:
    row = db.query(ProviderKey).filter(ProviderKey.provider == provider).first()
    return decrypt(row.encrypted_key) if row else None


def resolve_api_key(provider: str, db: Session | None = None) -> str | None:
    """Chiave per il provider: DB (cifrata) ha precedenza sull'env. None se assente/sconosciuto."""
    if provider not in PROVIDER_ENV:
        return None
    own = db is None
    if own:
        db = SessionLocal()
    try:
        key = _db_key(db, provider)
        if key:
            return key
    finally:
        if own:
            db.close()
    return os.environ.get(PROVIDER_ENV[provider])


def configured_providers(db: Session) -> set[str]:
    """Provider con una chiave disponibile (DB oppure env)."""
    return {
        prov for prov, env in PROVIDER_ENV.items()
        if db.query(ProviderKey).filter(ProviderKey.provider == prov).first() is not None
        or os.environ.get(env)
    }
