from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.email import org_config as mail_config
from app.email.sender import EmailSender
from app.models import User
from app.models.auth import Invitation as InvitationModel
from app.schemas.orgs import InvitationCreate, MemberPatch
from app.security.tokens import new_token
from app.api.deps import AuthCtx, get_current_user, require_role


from app.security import audit
router = APIRouter(prefix="/orgs", tags=["orgs"])


def get_email_sender(db: Session = Depends(get_db), ctx: AuthCtx = Depends(get_current_user)) -> EmailSender:
    """Posta dell'organizzazione dell'invito («Posta in uscita»), altrimenti SMTP_* d'ambiente, altrimenti console."""
    return mail_config.sender_for_org(db, ctx.org_id)


# ---------------------------------------------------------------------------
# Invitations
# ---------------------------------------------------------------------------

@router.post("/invitations")
def create_invitation(
    body: InvitationCreate,
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(require_role("admin")),
    email_sender: EmailSender = Depends(get_email_sender),
):
    email = body.email.lower()

    # Guard: pending invite already exists for this email in this org
    existing_invite = (
        db.query(InvitationModel)
        .filter(
            InvitationModel.org_id == ctx.org_id,
            InvitationModel.email == email,
            InvitationModel.status == "pending",
        )
        .first()
    )
    if existing_invite is not None:
        raise HTTPException(status_code=409, detail="Esiste già un invito in attesa per questa e-mail")

    # Guard: user with that email already belongs to this org
    existing_user = (
        db.query(User)
        .filter(User.email == email, User.org_id == ctx.org_id)
        .first()
    )
    if existing_user is not None:
        raise HTTPException(status_code=409, detail="L'utente fa già parte dell'organizzazione")

    plain, token_hash = new_token()
    invitation = InvitationModel(
        org_id=ctx.org_id,
        email=email,
        role=body.role,
        token_hash=token_hash,
        status="pending",
        expires_at=datetime.now(timezone.utc) + timedelta(days=7),
    )
    db.add(invitation)
    db.commit()
    db.refresh(invitation)

    link = f"{settings.app_base_url}/auth/accept-invite?token={plain}"
    try:
        sent = email_sender.send(email, f"Invito a {mail_config.DEFAULT_FROM_NAME}", link)
    except Exception as exc:
        # l'invito non partito non deve restare «in attesa»: bloccherebbe un nuovo invito alla stessa e-mail
        db.delete(invitation)
        db.commit()
        audit.record(db, "org.invite", outcome="fail", user=ctx.user,
                     detail={"email": email, "role": body.role, "error": type(exc).__name__})
        raise HTTPException(status_code=502, detail=(
            f"Invito non inviato: {mail_config.describe_error(exc)} Controlla «Amministrazione › Posta in "
            "uscita» e riprova.")) from exc
    audit.record(db, "org.invite", user=ctx.user, detail={"email": email, "role": body.role})
    dev_link = None if settings.is_prod else sent

    return {"id": invitation.id, "dev_link": dev_link}


@router.get("/invitations")
def list_invitations(
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(require_role("admin")),
):
    invitations = (
        db.query(InvitationModel)
        .filter(InvitationModel.org_id == ctx.org_id)
        .all()
    )
    return [
        {
            "id": inv.id,
            "email": inv.email,
            "role": inv.role,
            "status": inv.status,
            "created_at": inv.created_at,
        }
        for inv in invitations
    ]


@router.delete("/invitations/{invitation_id}")
def revoke_invitation(
    invitation_id: int,
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(require_role("admin")),
):
    invitation = (
        db.query(InvitationModel)
        .filter(
            InvitationModel.id == invitation_id,
            InvitationModel.org_id == ctx.org_id,
        )
        .first()
    )
    if invitation is None:
        raise HTTPException(status_code=404, detail="Invito non trovato")

    invitation.status = "revoked"
    db.commit()
    audit.record(db, "org.invite_revoke", user=ctx.user, detail={"email": invitation.email})
    return {"ok": True}


# ---------------------------------------------------------------------------
# Members
# ---------------------------------------------------------------------------

@router.get("/members")
def list_members(
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(get_current_user),
):
    users = db.query(User).filter(User.org_id == ctx.org_id).all()
    return [
        {
            "id": u.id,
            "email": u.email,
            "name": u.name,
            "role": u.role,
            "email_verified": u.email_verified,
            "source": u.source or "local",
            "active": u.active is not False,
        }
        for u in users
    ]


def _count_owners(db: Session, org_id: int) -> int:
    return db.query(User).filter(User.org_id == org_id, User.role == "owner").count()


@router.patch("/members/{user_id}")
def patch_member(
    user_id: int,
    body: MemberPatch,
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(require_role("admin")),
):
    user = (
        db.query(User)
        .filter(User.id == user_id, User.org_id == ctx.org_id)
        .first()
    )
    if user is None:
        raise HTTPException(status_code=404, detail="Utente non trovato")

    if user.source == "bank":
        # RNF-ID-OBB-004: i ruoli degli utenti della Banca arrivano solo dal file dei ruoli
        raise HTTPException(status_code=400, detail="Il ruolo degli utenti della Banca è definito dal file dei "
                                                    "ruoli trasmesso dalla Banca e non si modifica da qui.")

    # Last-owner guard: cannot demote the only owner to a non-owner role
    if user.role == "owner" and body.role != "owner":
        if _count_owners(db, ctx.org_id) <= 1:
            raise HTTPException(
                status_code=400,
                detail="Non è possibile cambiare il ruolo dell'unico titolare dell'organizzazione",
            )

    old = user.role
    user.role = body.role
    db.commit()
    audit.record(db, "org.member_role", user=ctx.user,
                 detail={"member": user.email, "from": old, "to": body.role})
    return {"ok": True}


@router.delete("/members/{user_id}")
def remove_member(
    user_id: int,
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(require_role("admin")),
):
    user = (
        db.query(User)
        .filter(User.id == user_id, User.org_id == ctx.org_id)
        .first()
    )
    if user is None:
        raise HTTPException(status_code=404, detail="Utente non trovato")

    # Last-owner guard: cannot remove the only owner
    if user.role == "owner" and _count_owners(db, ctx.org_id) <= 1:
        raise HTTPException(
            status_code=400,
            detail="Non è possibile rimuovere l'unico titolare dell'organizzazione",
        )

    removed = {"member": user.email, "role": user.role}
    db.delete(user)
    db.commit()
    audit.record(db, "org.member_remove", user=ctx.user, detail=removed)
    return {"ok": True}
