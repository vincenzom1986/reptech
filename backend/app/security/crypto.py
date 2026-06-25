from __future__ import annotations

import logging
from functools import lru_cache
from pathlib import Path

from cryptography.fernet import Fernet

from app.config import settings

# backend/.app_key  (crypto.py → security → app → backend)
_KEY_FILE = Path(__file__).resolve().parents[2] / ".app_key"


def _load_or_create_key() -> bytes:
    if settings.app_encryption_key:
        return settings.app_encryption_key.encode()
    if _KEY_FILE.exists():
        return _KEY_FILE.read_bytes().strip()
    key = Fernet.generate_key()
    _KEY_FILE.write_bytes(key)
    logging.getLogger("app.security").warning(
        "APP_ENCRYPTION_KEY non impostata: generata una master key in %s. "
        "Impostala via env in produzione; se il file va perso, le chiavi salvate vanno re-inserite.",
        _KEY_FILE,
    )
    return key


@lru_cache(maxsize=1)
def _fernet() -> Fernet:
    return Fernet(_load_or_create_key())


def encrypt(plaintext: str) -> str:
    return _fernet().encrypt(plaintext.encode()).decode()


def decrypt(token: str) -> str:
    return _fernet().decrypt(token.encode()).decode()
