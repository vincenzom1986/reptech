"""Banner informativo della pagina di accesso (RNF-PRIV-OBB-003).

Il testo si configura per installazione (LOGIN_NOTICE_TITLE / LOGIN_NOTICE_TEXT), su richiesta della
Banca. Con LOGIN_NOTICE_REQUIRE_ACCEPT l'accesso richiede l'accettazione esplicita: il browser invia
la `version` (impronta del testo) e il server la confronta, così un testo cambiato va riaccettato;
l'accettazione è registrata nel registro di sicurezza.
"""
from __future__ import annotations

import hashlib

from app.config import settings


def current_notice() -> dict | None:
    title, text = settings.login_notice_title.strip(), settings.login_notice_text.strip()
    if not title and not text:
        return None
    version = hashlib.sha256(f"{title}\n{text}".encode("utf-8")).hexdigest()[:16]
    return {"title": title, "text": text, "require_accept": bool(settings.login_notice_require_accept),
            "version": version}
