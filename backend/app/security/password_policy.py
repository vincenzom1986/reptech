"""Regole delle password delle utenze locali di amministrazione (RNF-SEC-OBB-003).

Lunghezza minima, quattro classi di caratteri, ultime N password non riutilizzabili, cambio alla
prima assegnazione e al massimo ogni `password_max_age_days` giorni, con preavviso. Le password non
compaiono mai nei messaggi di errore né nei log. Con `password_policy_strict` spento (sviluppo, test)
resta solo la registrazione dello storico.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.config import settings
from app.models import PasswordHistory, User
from app.security.passwords import hash_password, verify_password


class PasswordPolicyError(ValueError):
    pass


def _aware(dt: datetime | None) -> datetime | None:
    return dt.replace(tzinfo=timezone.utc) if dt is not None and dt.tzinfo is None else dt


def rules() -> dict:
    return {"strict": settings.password_policy_strict, "min_length": settings.password_min_length,
            "history": settings.password_history, "max_age_days": settings.password_max_age_days}


def problems(pw: str) -> list[str]:
    """Regole non rispettate dalla password, in italiano; lista vuota = accettabile."""
    if not settings.password_policy_strict:
        return []
    out = []
    if len(pw) < settings.password_min_length:
        out.append(f"almeno {settings.password_min_length} caratteri")
    if not any(c.islower() for c in pw):
        out.append("una lettera minuscola")
    if not any(c.isupper() for c in pw):
        out.append("una lettera maiuscola")
    if not any(c.isdigit() for c in pw):
        out.append("una cifra")
    if not any(not c.isalnum() and not c.isspace() for c in pw):
        out.append("un carattere speciale (ad esempio @ ! # $ %)")
    return out


def _reused(db: Session, user: User, pw: str) -> bool:
    if settings.password_history <= 0 or user.id is None:
        return False
    olds = [user.password_hash] + [h for (h,) in db.query(PasswordHistory.password_hash)
                                   .filter(PasswordHistory.user_id == user.id)
                                   .order_by(PasswordHistory.id.desc()).limit(settings.password_history)]
    for h in olds[:settings.password_history]:
        try:
            if h and verify_password(pw, h):
                return True
        except ValueError:      # hash non verificabile (utenza federata, dato di prova)
            continue
    return False


def set_password(db: Session, user: User, pw: str, *, assigned: bool = False) -> None:
    """Valida e imposta la password (senza commit). `assigned`: scelta da un altro (invito, bootstrap),
    quindi da cambiare al primo accesso."""
    bad = problems(pw)
    if bad:
        raise PasswordPolicyError("La password deve contenere: " + ", ".join(bad) + ".")
    if settings.password_policy_strict and _reused(db, user, pw):
        raise PasswordPolicyError(f"La password coincide con una delle ultime {settings.password_history}: "
                                  "scegline una diversa.")
    new_hash = hash_password(pw)
    user.password_hash = new_hash
    user.password_changed_at = datetime.now(timezone.utc)
    user.must_change_password = assigned
    user.expiry_notified_at = None
    if user.id is None:
        db.add(user)
        db.flush()
    db.add(PasswordHistory(user_id=user.id, password_hash=new_hash))
    db.flush()
    keep = [i for (i,) in db.query(PasswordHistory.id).filter(PasswordHistory.user_id == user.id)
            .order_by(PasswordHistory.id.desc()).limit(max(settings.password_history, 1))]
    db.query(PasswordHistory).filter(PasswordHistory.user_id == user.id,
                                     PasswordHistory.id.notin_(keep)).delete(synchronize_session=False)


def status(user: User, now: datetime | None = None) -> dict:
    """Stato della password per l'interfaccia: da cambiare subito, scadenza, preavviso."""
    if not settings.password_policy_strict or (user.source or "local") != "local":
        return {"must_change": False, "expires_at": None, "days_left": None, "warn": False}
    now = now or datetime.now(timezone.utc)
    changed = _aware(user.password_changed_at) or _aware(user.created_at) or now
    expires = changed + timedelta(days=settings.password_max_age_days)
    days = (expires - now).days
    expired = expires <= now
    return {"must_change": bool(user.must_change_password) or expired,
            "expires_at": expires.strftime("%Y-%m-%dT%H:%M:%SZ"), "days_left": max(days, 0),
            "warn": not expired and days <= settings.password_expiry_notice_days}


def notify_expiring(db: Session, sender) -> int:
    """Preavviso automatico via e-mail dell'approssimarsi della scadenza: una volta per password."""
    sent = 0
    for u in db.query(User).filter(User.source == "local", User.active.is_(True)).all():
        st = status(u)
        if st["warn"] and u.expiry_notified_at is None:
            sender.send(u.email, "RepTech: la password sta per scadere",
                        f"La password della tua utenza scade tra {st['days_left']} giorni "
                        f"(massimo {settings.password_max_age_days} giorni dall'ultimo cambio).\n"
                        f"Cambiala da: {settings.app_base_url}")
            u.expiry_notified_at = datetime.now(timezone.utc)
            sent += 1
    db.commit()
    return sent
