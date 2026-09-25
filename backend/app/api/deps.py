from datetime import datetime, timezone
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.models import Session as DbSession, User
from app.security.tokens import hash_token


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
        raise HTTPException(status_code=401, detail="Session expired")
    # SQLite stores naive datetimes; compare as naive UTC
    expires = sess.expires_at
    now = datetime.now(timezone.utc)
    if expires.tzinfo is None:
        now = now.replace(tzinfo=None)
    if expires < now:
        raise HTTPException(status_code=401, detail="Session expired")
    user = db.get(User, sess.user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="Accesso richiesto: effettua il login")
    return AuthCtx(user=user, org_id=user.org_id, role=user.role)


def require_role(*roles: str):
    def _dep(ctx: AuthCtx = Depends(get_current_user)) -> AuthCtx:
        allowed = set(roles) | {"owner"}  # owner sempre incluso
        if ctx.role not in allowed:
            raise HTTPException(status_code=403, detail="Operazione non consentita per il tuo ruolo")
        return ctx
    return _dep
