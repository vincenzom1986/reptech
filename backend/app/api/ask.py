from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import distinct, func, select
from sqlalchemy.orm import Session

from app.ai.ask import AskGenerator, LiteLLMAskGenerator, build_qa_context
from app.ai.errors import AiUnavailableError
from app.api.analytics import _fetch_rows, _get_or_seed_config, _require_project, _resolve_brand_ids
from app.ai.policy import require_ai_enabled
from app.ai.usage import ai_context
from app.api.deps import get_current_user, AuthCtx
from app.api.themes import _latest_taxonomy
from app.db import get_db
from app.metrics.brands import brand_comparison
from app.models import Mention

router = APIRouter(tags=["ask"])


class AskRequest(BaseModel):
    question: str
    model: str | None = None


def get_ask_generator() -> AskGenerator:
    return LiteLLMAskGenerator()


def _clamp_date(value: object, date_min: str | None, date_max: str | None) -> str | None:
    if not value:
        return None
    try:
        s = date.fromisoformat(str(value)[:10]).isoformat()
    except ValueError:
        return None
    if date_min and s < date_min[:10]:
        s = date_min[:10]
    if date_max and s > date_max[:10]:
        s = date_max[:10]
    return s


def validate_filter(raw: dict, channels: list[str], date_min: str | None,
                    date_max: str | None, fallback: dict) -> dict:
    ch = raw.get("channel")
    channel = next((c for c in channels if c and c.lower() == str(ch).lower()), None) if ch else None
    frm = _clamp_date(raw.get("from"), date_min, date_max)
    to = _clamp_date(raw.get("to"), date_min, date_max)
    if frm and to and frm > to:
        frm, to = None, None
    if frm is None and to is None and channel is None:
        return {"from": fallback.get("from"), "to": fallback.get("to"), "channel": fallback.get("channel")}
    return {"from": frm, "to": to, "channel": channel}


def _validate_brands(raw: object) -> list[str]:
    if not isinstance(raw, list):
        return []
    seen: set[str] = set()
    out: list[str] = []
    for b in raw:
        if not isinstance(b, str):
            continue
        s = b.strip()
        if not s or s.lower() in seen:
            continue
        seen.add(s.lower())
        out.append(s)
        if len(out) >= 6:
            break
    return out


def _project_channels(db: Session, project_id: int) -> list[str]:
    rows = db.execute(
        select(distinct(Mention.channel)).where(Mention.project_id == project_id, Mention.channel.is_not(None))
    ).all()
    return [r[0] for r in rows if r[0]]


def _date_range(db: Session, project_id: int) -> tuple[str | None, str | None]:
    r = db.execute(
        select(func.min(Mention.published_at), func.max(Mention.published_at)).where(Mention.project_id == project_id)
    ).first()
    mn_dt = r[0] if r and r[0] else None
    mx_dt = r[1] if r and r[1] else None
    if mn_dt is not None and mn_dt.tzinfo is not None:
        mn_dt = mn_dt.replace(tzinfo=None)
    if mx_dt is not None and mx_dt.tzinfo is not None:
        mx_dt = mx_dt.replace(tzinfo=None)
    mn = mn_dt.isoformat() if mn_dt is not None else None
    mx = mx_dt.isoformat() if mx_dt is not None else None
    return mn, mx


def select_ask_inputs(db: Session, project_id: int,
                      brand: str | None) -> tuple[list[int] | None, list[str], str | None, str | None]:
    """(id del brand, canali, data min, data max) per la 1ª chiamata: azione vera e stima."""
    ids = _resolve_brand_ids(db, project_id, brand)
    channels = _project_channels(db, project_id)
    date_min, date_max = _date_range(db, project_id)
    return ids, channels, date_min, date_max


def build_ask_context(db: Session, project_id: int, rows: list[dict],
                      brands: list[str]) -> tuple[dict, dict | None]:
    """Fatti pre-calcolati della 2ª chiamata (+ confronto brand se ≥2): azione vera e stima."""
    config = _get_or_seed_config(db, project_id).config
    tax_row = _latest_taxonomy(db, project_id)
    qa_context = build_qa_context(rows, config, tax_row.themes if tax_row else None)
    comparison = brand_comparison(rows, brands) if len(brands) >= 2 else None
    if comparison:
        qa_context["brand_comparison"] = comparison
    return qa_context, comparison


@router.post("/projects/{project_id}/ask")
def ask(
    project_id: int,
    payload: AskRequest,
    frm: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    channel: str | None = Query(None),
    brand: str | None = Query(None),
    db: Session = Depends(get_db),
    generator: AskGenerator = Depends(get_ask_generator),
    ctx: AuthCtx = Depends(get_current_user),
    _ai: AuthCtx = Depends(require_ai_enabled),
) -> dict:
    _require_project(db, project_id, ctx)
    ids, channels, date_min, date_max = select_ask_inputs(db, project_id, brand)
    try:
        with ai_context("ask", project_id=project_id, user_id=ctx.user.id):
            raw = generator.extract_filter(payload.question, channels, date_min, date_max,
                                           model=payload.model, db=db, org_id=ctx.org_id)
    except AiUnavailableError:
        raise
    except Exception:
        raise HTTPException(status_code=502, detail="Estrazione filtro non riuscita (LLM non disponibile o errore).")
    used = validate_filter(raw, channels, date_min, date_max, {"from": frm, "to": to, "channel": channel})
    if ids is not None:
        used["brand"] = brand
    brands = _validate_brands(raw.get("brands", []))
    rows = _fetch_rows(db, project_id, used["from"], used["to"], used["channel"], ids=ids)
    if not rows:
        return {"answer": "Nessun dato per il periodo/filtro selezionato.", "used_filter": used,
                "caveats": ["Nessuna mention nel periodo/canale richiesto."], "comparison": None}
    qa_context, comparison = build_ask_context(db, project_id, rows, brands)
    try:
        with ai_context("ask", project_id=project_id, user_id=ctx.user.id):
            answer = generator.answer(payload.question, qa_context, model=payload.model,
                                      db=db, org_id=ctx.org_id)
    except AiUnavailableError:
        raise
    except Exception:
        raise HTTPException(status_code=502, detail="Risposta non riuscita (LLM non disponibile o errore).")
    return {"answer": answer, "used_filter": used, "caveats": [], "comparison": comparison}
