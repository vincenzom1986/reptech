from datetime import datetime, timezone
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.models import Session as DbSession, User
from app.security.tokens import hash_token


_PASSWORD_FREE = ("/auth/", "/branding")   # rotte ammesse anche con la password da cambiare


@dataclass
class AuthCtx:
    user: User
    org_id: int
    role: str


def get_current_user(request: Request, db: Session = Depends(get_db)) -> AuthCtx:
    raw = request.cookies.get(settings.session_cookie_name)
    if not raw:
        raise HTTPException(status_code=401, detail="Accesso richiesto: effettua il login")
    sess = db.query(DbSession).filter(DbSession.token_hash == hash_token(raw)).first()
    if sess is None:
        raise HTTPException(status_code=401, detail="Sessione scaduta: effettua di nuovo il login")
    # SQLite stores naive datetimes; compare as naive UTC
    expires = sess.expires_at
    now = datetime.now(timezone.utc)
    if expires.tzinfo is None:
        now = now.replace(tzinfo=None)
    if expires < now:
        raise HTTPException(status_code=401, detail="Sessione scaduta: effettua di nuovo il login")
    user = db.get(User, sess.user_id)
    if user is None or user.active is False or user.role == "none":
        raise HTTPException(status_code=401, detail="Accesso richiesto: effettua il login")
    if not request.url.path.startswith(_PASSWORD_FREE):
        from app.security import password_policy
        if password_policy.status(user)["must_change"]:
            # password assegnata o scaduta (RNF-SEC-OBB-003): finché non la cambia l'utente non opera
            raise HTTPException(status_code=403, detail="La password è scaduta o va cambiata al primo accesso: "
                                                        "cambiala per continuare.",
                                headers={"X-Password-Change": "required"})
    return AuthCtx(user=user, org_id=user.org_id, role=user.role)


def require_listening() -> None:
    """Rotte del vecchio prodotto «listening» (analytics, temi, chiedi ai dati, insight, sentiment, stima
    dell'età): esistono solo con FEATURE_LISTENING acceso. Spento, l'app è solo RepTech e queste rotte
    rispondono 404 — in particolare quelle che profilano persone fisiche (età, influencer)."""
    from app.config import settings
    if not settings.feature_listening:
        raise HTTPException(status_code=404, detail="Funzione non disponibile in questa installazione")


def require_role(*roles: str):
    def _dep(request: Request, ctx: AuthCtx = Depends(get_current_user), db: Session = Depends(get_db)) -> AuthCtx:
        allowed = set(roles) | {"owner"}  # owner sempre incluso
        if ctx.role not in allowed:
            from app.security import audit
            audit.record(db, "access.denied", outcome="fail", user=ctx.user,
                         detail={"method": request.method, "path": request.url.path, "role": ctx.role})
            raise HTTPException(status_code=403, detail="Operazione non consentita per il tuo ruolo")
        return ctx
    return _dep
