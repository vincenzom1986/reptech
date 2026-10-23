"""Help online (RNF-ACC-OBB-003) e controlli sui campi (RNF-ACC-OBB-005): lettura per tutti gli
utenti (secondo il ruolo), modifica solo per il RepTech Supervisor (admin/owner)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.analytics import _require_project
from app.api.deps import AuthCtx, get_current_user, require_role
from app.db import get_db
from app.help.defaults import AUDIENCE_LABEL, AUDIENCES, DEFAULTS, SECTION_LABEL, visible_audiences
from app.models import FieldRule, HelpEntry
from app.reptech import field_rules as fr
from app.security import audit

help_router = APIRouter(prefix="/help", tags=["help"])
rules_router = APIRouter(prefix="/projects/{project_id}/reptech/field-rules", tags=["reptech"])
SUPERVISOR = require_role("admin")


def _who(ctx: AuthCtx) -> str | None:
    return (ctx.user.name or ctx.user.email) if ctx.user else None


def _entries(db: Session, org_id: int, section: str, audiences) -> list[dict]:
    custom = {h.audience: h for h in db.query(HelpEntry).filter(HelpEntry.org_id == org_id, HelpEntry.section == section)}
    out = []
    for a in audiences:
        h, d = custom.get(a), DEFAULTS.get((section, a))
        if h is None and d is None:
            continue
        out.append({"audience": a, "audience_label": AUDIENCE_LABEL[a], "title": h.title if h else d["title"],
                    "body": h.body if h else d["body"], "customized": h is not None, "has_default": d is not None,
                    "updated_by": h.updated_by if h else None})
    return out


def _check_section(section: str) -> None:
    if section not in SECTION_LABEL:
        raise HTTPException(status_code=404, detail="Sezione sconosciuta")


@help_router.get("")
def help_index(db: Session = Depends(get_db), ctx: AuthCtx = Depends(get_current_user)) -> list[dict]:
    """Sezioni con almeno un testo visibile al ruolo dell'utente."""
    out = []
    for sec, label in SECTION_LABEL.items():
        entries = _entries(db, ctx.org_id, sec, visible_audiences(ctx.role))
        out.append({"section": sec, "label": label, "entries": len(entries)})
    return out


@help_router.get("/{section}")
def help_section(section: str, db: Session = Depends(get_db), ctx: AuthCtx = Depends(get_current_user)) -> dict:
    _check_section(section)
    return {"section": section, "label": SECTION_LABEL[section],
            "entries": _entries(db, ctx.org_id, section, visible_audiences(ctx.role)),
            "editable": ctx.role in ("admin", "owner")}


class HelpIn(BaseModel):
    title: str = Field(..., min_length=1, max_length=120)
    body: str = Field(..., min_length=1, max_length=10000)


@help_router.put("/{section}/{audience}")
def help_update(section: str, audience: str, body: HelpIn, db: Session = Depends(get_db),
                ctx: AuthCtx = Depends(SUPERVISOR)) -> dict:
    _check_section(section)
    if audience not in AUDIENCES:
        raise HTTPException(status_code=422, detail=f"Pubblico non valido: usare uno di {list(AUDIENCES)}")
    if not body.title.strip() or not body.body.strip():
        raise HTTPException(status_code=422, detail="Titolo e testo non possono essere vuoti")
    h = db.query(HelpEntry).filter_by(org_id=ctx.org_id, section=section, audience=audience).first()
    if h is None:
        h = HelpEntry(org_id=ctx.org_id, section=section, audience=audience, title="", body="")
        db.add(h)
    h.title, h.body, h.updated_by = body.title.strip(), body.body.strip(), _who(ctx)
    db.commit()
    audit.record(db, "config.help", user=ctx.user, detail={"section": section, "audience": audience, "action": "set"})
    return help_section(section, db, ctx)


@help_router.delete("/{section}/{audience}")
def help_reset(section: str, audience: str, db: Session = Depends(get_db), ctx: AuthCtx = Depends(SUPERVISOR)) -> dict:
    """Torna al testo predefinito (o rimuove un testo aggiunto dove non c'era un predefinito)."""
    _check_section(section)
    db.query(HelpEntry).filter_by(org_id=ctx.org_id, section=section, audience=audience).delete()
    db.commit()
    audit.record(db, "config.help", user=ctx.user, detail={"section": section, "audience": audience, "action": "reset"})
    return help_section(section, db, ctx)


# --- controlli sui campi -----------------------------------------------------------------------

def _rules_out(db: Session, project_id: int) -> list[dict]:
    custom = {r.field: r for r in db.query(FieldRule).filter(FieldRule.project_id == project_id)}
    return [{"field": f, "label": m["label"], "kind": m["kind"], "rule": custom[f].rule if f in custom else m["default"],
             "default": m["default"], "customized": f in custom,
             "updated_by": custom[f].updated_by if f in custom else None} for f, m in fr.FIELDS.items()]


@rules_router.get("")
def list_rules(project_id: int, db: Session = Depends(get_db), ctx: AuthCtx = Depends(get_current_user)) -> list[dict]:
    """Regole in vigore: servono anche al browser dell'utente per il controllo prima dell'invio."""
    _require_project(db, project_id, ctx)
    return _rules_out(db, project_id)


@rules_router.put("/{field}")
def update_rule(project_id: int, field: str, rule: dict, db: Session = Depends(get_db),
                ctx: AuthCtx = Depends(SUPERVISOR)) -> list[dict]:
    _require_project(db, project_id, ctx)
    try:
        clean = fr.validate_rule(field, rule)
    except fr.RuleError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    r = db.query(FieldRule).filter_by(project_id=project_id, field=field).first()
    if r is None:
        r = FieldRule(project_id=project_id, field=field, rule={})
        db.add(r)
    r.rule, r.updated_by = clean, _who(ctx)
    db.commit()
    audit.record(db, "config.field_rule", user=ctx.user,
                 detail={"project_id": project_id, "field": field, "rule": clean, "action": "set"})
    return _rules_out(db, project_id)


@rules_router.delete("/{field}")
def reset_rule(project_id: int, field: str, db: Session = Depends(get_db), ctx: AuthCtx = Depends(SUPERVISOR)) -> list[dict]:
    _require_project(db, project_id, ctx)
    if field not in fr.FIELDS:
        raise HTTPException(status_code=404, detail="Campo sconosciuto")
    db.query(FieldRule).filter_by(project_id=project_id, field=field).delete()
    db.commit()
    audit.record(db, "config.field_rule", user=ctx.user, detail={"project_id": project_id, "field": field, "action": "reset"})
    return _rules_out(db, project_id)
