from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Response, Request
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.email.sender import EmailSender, get_email_sender as _default_get_email_sender
from app.models import Organization, User
from app.models.auth import AuthToken, Invitation, Session as DbSession
from app.schemas.auth import (
    LoginRequest,
    PasswordResetConfirmRequest,
    PasswordResetRequestRequest,
    RegisterRequest,
    VerifyRequest,
)
from app.schemas.orgs import AcceptInvite
from app.security.passwords import dummy_verify, hash_password, verify_password
from app.security.tokens import hash_token, new_token
from app.api.deps import AuthCtx, get_current_user
from app.security import audit


router = APIRouter(prefix="/auth", tags=["auth"])


def get_email_sender() -> EmailSender:
    return _default_get_email_sender()


@router.post("/register")
def register(
    body: RegisterRequest,
    db: Session = Depends(get_db),
    email_sender: EmailSender = Depends(get_email_sender),
):
    email = body.email.lower()

    existing = db.query(User).filter(User.email == email).first()
    if existing:
        raise HTTPException(status_code=409, detail="E-mail già registrata")

    org = Organization(name=body.org_name or email)
    db.add(org)
    db.flush()  # get org.id

    user = User(
        org_id=org.id,
        email=email,
        password_hash=hash_password(body.password),
        name=body.org_name or email,
        role="owner",
        email_verified=False,
    )
    db.add(user)
    db.flush()  # get user.id

    plain, token_hash = new_token()
    auth_token = AuthToken(
        user_id=user.id,
        type="verify",
        token_hash=token_hash,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
    )
    db.add(auth_token)
    db.commit()
    audit.record(db, "auth.register", user=user)

    link = f"{settings.app_base_url}/auth/verify?token={plain}"
    sent = email_sender.send(email, "Verifica", link)
    dev_link = None if settings.is_prod else sent

    return {"dev_link": dev_link}


@router.post("/verify")
def verify(body: VerifyRequest, db: Session = Depends(get_db)):
    token_hash = hash_token(body.token)
    auth_token = (
        db.query(AuthToken)
        .filter(
            AuthToken.type == "verify",
            AuthToken.token_hash == token_hash,
            AuthToken.used_at.is_(None),
            AuthToken.expires_at > datetime.now(timezone.utc),
        )
        .first()
    )
    if auth_token is None:
        raise HTTPException(status_code=400, detail="Collegamento non valido o scaduto")

    user = db.get(User, auth_token.user_id)
    if user is None:
        raise HTTPException(status_code=400, detail="Utente non trovato")

    user.email_verified = True
    auth_token.used_at = datetime.now(timezone.utc)
    db.commit()

    return {"ok": True}


def _aware(dt: datetime | None) -> datetime | None:
    return dt.replace(tzinfo=timezone.utc) if dt is not None and dt.tzinfo is None else dt


BAD_CREDENTIALS = ("Credenziali non valide. Dopo {n} tentativi errati consecutivi l'accesso viene bloccato "
                   "per {m} minuti.")


@router.post("/login")
def login(body: LoginRequest, response: Response, db: Session = Depends(get_db)):
    from app.security.notice import current_notice
    email = body.email.lower()
    notice = current_notice()
    if notice and notice["require_accept"] and body.notice_version != notice["version"]:
        raise HTTPException(status_code=422, detail="Per accedere occorre accettare le condizioni d'uso.")
    user = db.query(User).filter(User.email == email).first()
    bad = BAD_CREDENTIALS.format(n=settings.login_max_attempts, m=settings.login_lock_minutes)
    now = datetime.now(timezone.utc)

    if user is None:
        dummy_verify()  # constant-time: do the bcrypt work anyway
        audit.record(db, "auth.login", outcome="fail", email=email, detail={"reason": "utente sconosciuto"})
        raise HTTPException(status_code=401, detail=bad)
    locked = _aware(user.locked_until)
    if locked is not None and locked > now:
        # stesso messaggio delle credenziali errate: non rivela se l'account esiste o è bloccato
        dummy_verify()
        audit.record(db, "auth.login", outcome="fail", user=user, detail={"reason": "account bloccato"})
        raise HTTPException(status_code=401, detail=bad)
    if not verify_password(body.password, user.password_hash):
        user.failed_logins = (user.failed_logins or 0) + 1
        lock = user.failed_logins >= settings.login_max_attempts
        if lock:
            user.locked_until, user.failed_logins = now + timedelta(minutes=settings.login_lock_minutes), 0
        db.commit()
        audit.record(db, "auth.login", outcome="fail", user=user, detail={"reason": "password errata"})
        if lock:
            audit.record(db, "auth.locked", outcome="fail", user=user,
                         detail={"minutes": settings.login_lock_minutes, "attempts": settings.login_max_attempts})
        raise HTTPException(status_code=401, detail=bad)
    if not user.email_verified:
        audit.record(db, "auth.login", outcome="fail", user=user, detail={"reason": "e-mail non verificata"})
        raise HTTPException(status_code=403, detail="E-mail non verificata: controlla la tua casella di posta.")
    user.failed_logins, user.locked_until = 0, None

    plain, token_hash = new_token()
    sess = DbSession(
        user_id=user.id,
        token_hash=token_hash,
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.session_ttl_days),
    )
    db.add(sess)
    db.commit()

    response.set_cookie(
        settings.session_cookie_name,
        plain,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        max_age=settings.session_ttl_days * 86400,
    )
    audit.record(db, "auth.login", user=user,
                 detail={"notice_version": body.notice_version} if notice and body.notice_version else None)
    return {"ok": True}


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    raw = request.cookies.get(settings.session_cookie_name)
    if raw:
        token_hash = hash_token(raw)
        sess = db.query(DbSession).filter(DbSession.token_hash == token_hash).first()
        if sess:
            user = db.get(User, sess.user_id)
            db.delete(sess)
            db.commit()
            audit.record(db, "auth.logout", user=user)

    response.delete_cookie(settings.session_cookie_name)
    return {"ok": True}


@router.get("/me")
def me(ctx: AuthCtx = Depends(get_current_user), db: Session = Depends(get_db)):
    org = db.get(Organization, ctx.org_id)
    if org is None:
        raise HTTPException(status_code=500, detail="Organizzazione non trovata")
    return {
        "user": {
            "id": ctx.user.id,
            "email": ctx.user.email,
            "name": ctx.user.name,
            "role": ctx.user.role,
        },
        "org": {
            "id": org.id,
            "name": org.name,
        },
    }


@router.post("/password-reset/request")
def password_reset_request(
    body: PasswordResetRequestRequest,
    db: Session = Depends(get_db),
    email_sender: EmailSender = Depends(get_email_sender),
):
    email = body.email.lower()
    user = db.query(User).filter(User.email == email).first()

    dev_link = None
    if user is not None:
        plain, token_hash = new_token()
        auth_token = AuthToken(
            user_id=user.id,
            type="reset",
            token_hash=token_hash,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
        )
        db.add(auth_token)
        db.commit()

        link = f"{settings.app_base_url}/auth/reset?token={plain}"
        sent = email_sender.send(email, "Reset password", link)
        dev_link = None if settings.is_prod else sent

    return {"dev_link": dev_link}


@router.post("/accept-invite")
def accept_invite(body: AcceptInvite, response: Response, db: Session = Depends(get_db)):
    token_hash = hash_token(body.token)
    invitation = (
        db.query(Invitation)
        .filter(
            Invitation.token_hash == token_hash,
            Invitation.status == "pending",
            Invitation.expires_at > datetime.now(timezone.utc),
        )
        .first()
    )
    if invitation is None:
        raise HTTPException(status_code=400, detail="Invito non valido, scaduto o già usato")

    # Guard: globally unique email
    existing = db.query(User).filter(User.email == invitation.email).first()
    if existing is not None:
        raise HTTPException(status_code=409, detail="E-mail già registrata")

    user = User(
        org_id=invitation.org_id,
        email=invitation.email,
        password_hash=hash_password(body.password),
        name=body.name,
        role=invitation.role,
        email_verified=True,
    )
    db.add(user)
    db.flush()  # get user.id

    invitation.status = "accepted"

    plain, token_hash_sess = new_token()
    sess = DbSession(
        user_id=user.id,
        token_hash=token_hash_sess,
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.session_ttl_days),
    )
    db.add(sess)
    db.commit()
    audit.record(db, "auth.accept_invite", user=user, detail={"role": user.role})

    response.set_cookie(
        settings.session_cookie_name,
        plain,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        max_age=settings.session_ttl_days * 86400,
    )

    return {"ok": True}


@router.post("/password-reset/confirm")
def password_reset_confirm(body: PasswordResetConfirmRequest, db: Session = Depends(get_db)):
    token_hash = hash_token(body.token)
    auth_token = (
        db.query(AuthToken)
        .filter(
            AuthToken.type == "reset",
            AuthToken.token_hash == token_hash,
            AuthToken.used_at.is_(None),
            AuthToken.expires_at > datetime.now(timezone.utc),
        )
        .first()
    )
    if auth_token is None:
        raise HTTPException(status_code=400, detail="Collegamento non valido o scaduto")

    user = db.get(User, auth_token.user_id)
    if user is None:
        raise HTTPException(status_code=400, detail="Utente non trovato")

    user.password_hash = hash_password(body.new_password)
    user.failed_logins, user.locked_until = 0, None      # la reimpostazione sblocca l'account
    auth_token.used_at = datetime.now(timezone.utc)

    # Invalidate all sessions
    db.query(DbSession).filter(DbSession.user_id == user.id).delete()

    db.commit()
    audit.record(db, "auth.password_reset", user=user)

    return {"ok": True}
