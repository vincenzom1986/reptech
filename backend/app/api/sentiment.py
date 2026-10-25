"""Endpoint + job in background per l'arricchimento del sentiment mancante."""
import threading

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.ai.errors import AiUnavailableError
from app.ai.models import resolve_default_model
from app.ai.sentiment import SentimentScorer, get_sentiment_scorer
from app.api.analytics import _require_project
from app.ai.policy import require_ai_enabled
from app.ai.usage import ai_context
from app.api.deps import AuthCtx, get_current_user
from app.db import get_db
from app.metrics import graph_cache
from app.metrics import sentiment_rules, sentiment_student
from app.models.mention import Mention

router = APIRouter(tags=["sentiment"])

_BATCH = 20
_JOBS: dict[int, dict] = {}          # {project_id: {status, total, done, failed[, stop_reason]}}
_LOCK = threading.Lock()
_SESSION_FACTORY = None              # i test lo puntano al loro engine


def _session_factory():
    if _SESSION_FACTORY is not None:
        return _SESSION_FACTORY
    from app.db import SessionLocal
    return SessionLocal


def _spawn(target) -> None:          # seam: i test lo rendono inline/no-op
    threading.Thread(target=target, daemon=True).start()


def _target_filter(q, project_id: int, include_rules: bool = False):
    """Righe da votare: senza voto (e, per l'AI, anche col solo voto di base a regole)."""
    missing = (or_(Mention.sentiment.is_(None), Mention.sentiment_source == "rules")
               if include_rules else Mention.sentiment.is_(None))
    return q.filter(Mention.project_id == project_id,
                    missing,
                    Mention.text.isnot(None),
                    Mention.spam.isnot(True),
                    Mention.is_duplicate.isnot(True))


def sentiment_target_query(db: Session, project_id: int, *cols):
    """Righe senza sentiment nell'ordine in cui il job le manda all'LLM a lotti di `_BATCH`:
    stessa selezione per il job vero e per la stima del costo."""
    return _target_filter(db.query(*cols), project_id, include_rules=True).order_by(Mention.id)


def _after_mutation(project_id: int) -> None:
    """A fine job il sentiment e' cambiato IN-PLACE (count invariato): si svuotano le cache e si
    ricostruisce lo store giornaliero con force=True (il marker count-based non se ne accorge)."""
    graph_cache.panels.clear()
    graph_cache.brand_ids.clear()
    graph_cache.clear()
    try:
        from app.metrics.daily_store import rebuild_metrics_daily
        fresh = _session_factory()()
        try:
            rebuild_metrics_daily(fresh, project_id, force=True)
        finally:
            fresh.close()
    except Exception:
        pass  # best-effort: il prossimo ingest/self-heal ricostruisce


def _run_job(project_id: int, scorer: SentimentScorer, org_id: int | None,
             user_id: int | None = None) -> None:
    # gira in un thread: la ContextVar dell'endpoint non arriva qui → contesto impostato nel worker
    with ai_context("sentiment", project_id=project_id, user_id=user_id):
        _run_job_body(project_id, scorer, org_id)


def _run_job_body(project_id: int, scorer: SentimentScorer, org_id: int | None) -> None:
    job = _JOBS[project_id]
    db = None
    try:
        db = _session_factory()()
        while True:
            rows = (sentiment_target_query(db, project_id, Mention.id, Mention.text)
                    .limit(_BATCH).offset(job["failed"]).all())
            if not rows:
                break
            scores = None
            try:
                scores = scorer.score([t for _, t in rows], db=db, org_id=org_id)
            except AiUnavailableError as exc:
                # AI spenta/tetto/chiave tolta a metà: ci si ferma puliti, i batch già fatti
                # restano salvati e quelli rimasti NON sono «falliti» (si riprendono dopo)
                job["status"], job["stop_reason"] = "stopped", exc.code
                break
            except Exception:
                scores = None
            if scores is None:
                job["failed"] += len(rows)
                continue
            for (mid, _), s in zip(rows, scores):
                db.query(Mention).filter(Mention.id == mid).update({"sentiment": s, "sentiment_source": "llm"})
            db.commit()
            job["done"] += len(rows)
        if job["status"] != "stopped":
            job["status"] = "done"
    except Exception:
        if db is not None:
            db.rollback()
        job["status"] = "error"
    finally:
        if db is not None:
            db.close()
        _after_mutation(project_id)


@router.post("/projects/{project_id}/sentiment/enrich", status_code=202)
def start_enrich(project_id: int, db: Session = Depends(get_db),
                 scorer: SentimentScorer = Depends(get_sentiment_scorer),
                 ctx: AuthCtx = Depends(get_current_user),
                 _ai: AuthCtx = Depends(require_ai_enabled)) -> dict:
    _require_project(db, project_id, ctx)
    # Pre-flight: org senza chiavi LLM → AiUnavailableError(no_provider) → 409 chiaro
    # (handler globale in main.py) PRIMA di registrare il job; altrimenti il job
    # partirebbe e finirebbe "done" con done=0/failed=N senza indicare la causa.
    resolve_default_model(db, ctx.org_id)
    with _LOCK:
        if _JOBS.get(project_id, {}).get("status") == "running":
            raise HTTPException(status_code=409, detail="Arricchimento gia' in corso")
        total = _target_filter(db.query(func.count(Mention.id)), project_id, include_rules=True).scalar() or 0
        _JOBS[project_id] = {"status": "running", "total": total, "done": 0, "failed": 0}
    try:
        uid = ctx.user.id
        _spawn(lambda: _run_job(project_id, scorer, ctx.org_id, uid))
    except Exception:
        # Thread.start() può fallire (es. risorse esaurite): senza questo il job
        # resterebbe "running" per sempre → tutti i POST futuri 409 fino al riavvio.
        _JOBS[project_id]["status"] = "error"
        raise HTTPException(status_code=500, detail="Avvio del job non riuscito")
    return {"total": total}


@router.get("/projects/{project_id}/sentiment/enrich/status")
def enrich_status(project_id: int, db: Session = Depends(get_db),
                  ctx: AuthCtx = Depends(get_current_user)) -> dict:
    _require_project(db, project_id, ctx)
    remaining = _target_filter(db.query(func.count(Mention.id)), project_id).scalar() or 0
    basic = (db.query(func.count(Mention.id))
             .filter(Mention.project_id == project_id, Mention.sentiment_source == "rules").scalar() or 0)
    job = _JOBS.get(project_id)
    extra = {"rules_count": basic}
    if job is None:
        return {"status": "idle", "total": 0, "done": 0, "failed": 0, "remaining": remaining, **extra}
    return {**job, "stop_reason": job.get("stop_reason"), "remaining": remaining, **extra}


# ---------------------------------------------------------------- F4: voto gratuito a regole

_RULES_BATCH = 1000


def _run_rules_job(project_id: int) -> None:
    job = _JOBS[project_id]
    db = None
    try:
        db = _session_factory()()
        last = 0
        while True:
            rows = (_target_filter(db.query(Mention.id, Mention.text), project_id)
                    .filter(Mention.id > last).order_by(Mention.id).limit(_RULES_BATCH).all())
            if not rows:
                break
            db.bulk_update_mappings(Mention, [
                {"id": mid, "sentiment": sentiment_rules.score_text(text), "sentiment_source": "rules"}
                for mid, text in rows])
            db.commit()
            job["done"] += len(rows)
            last = rows[-1][0]
        job["status"] = "done"
    except Exception:
        if db is not None:
            db.rollback()
        job["status"] = "error"
    finally:
        if db is not None:
            db.close()
        _after_mutation(project_id)


def _start_job(db: Session, project_id: int, total: int, mode: str, target) -> None:
    with _LOCK:
        if _JOBS.get(project_id, {}).get("status") == "running":
            raise HTTPException(status_code=409, detail="Arricchimento gia' in corso")
        _JOBS[project_id] = {"status": "running", "total": total, "done": 0, "failed": 0, "mode": mode}
    try:
        _spawn(target)
    except Exception:
        _JOBS[project_id]["status"] = "error"
        raise HTTPException(status_code=500, detail="Avvio del job non riuscito")


@router.post("/projects/{project_id}/sentiment/rules", status_code=202)
def start_rules(project_id: int, db: Session = Depends(get_db),
                ctx: AuthCtx = Depends(get_current_user)) -> dict:
    """Voto di base GRATUITO (dizionario): nessuna AI, solo dove il voto manca."""
    _require_project(db, project_id, ctx)
    total = _target_filter(db.query(func.count(Mention.id)), project_id).scalar() or 0
    _start_job(db, project_id, total, "rules", lambda: _run_rules_job(project_id))
    return {"total": total}


# ---------------------------------------------------------------- F5: maestro e allievo

STUDENT_SAMPLE = 400
_STUDENT_CHARS = 300          # = testo che il maestro vede (_MAX_TEXT_CHARS)


def _student_filter(q, project_id: int):
    """Righe che l'allievo puo' votare: senza voto oppure col solo voto di base a regole."""
    return q.filter(Mention.project_id == project_id,
                    Mention.text.isnot(None),
                    Mention.spam.isnot(True),
                    Mention.is_duplicate.isnot(True),
                    or_(Mention.sentiment.is_(None), Mention.sentiment_source == "rules"))


def student_target_count(db: Session, project_id: int) -> int:
    return _student_filter(db.query(func.count(Mention.id)), project_id).scalar() or 0


def student_sample(db: Session, project_id: int, n: int = STUDENT_SAMPLE) -> list[tuple[int, str]]:
    """Campione a passo regolare (stesso per stima e job): al massimo `n` righe (id, testo troncato)."""
    ids = [r[0] for r in _student_filter(db.query(Mention.id), project_id).order_by(Mention.id).all()]
    if not ids:
        return []
    chosen = [ids[int(i * len(ids) / n)] for i in range(n)] if len(ids) > n else ids   # distribuito su tutto il progetto
    rows = (db.query(Mention.id, func.substr(Mention.text, 1, _STUDENT_CHARS))
            .filter(Mention.id.in_(chosen)).order_by(Mention.id).all())
    return [(i, t) for i, t in rows if t and t.strip()]


def _run_student_job(project_id: int, scorer: SentimentScorer, org_id: int | None,
                     user_id: int | None) -> None:
    with ai_context("sentiment_student", project_id=project_id, user_id=user_id):
        _run_student_body(project_id, scorer, org_id)


def _run_student_body(project_id: int, scorer: SentimentScorer, org_id: int | None) -> None:
    job = _JOBS[project_id]
    db = None
    try:
        db = _session_factory()()
        sample = student_sample(db, project_id)
        # voti dell'AI gia' pagati in giri precedenti: servono ad addestrare, non si buttano
        taught: list[tuple[str, float]] = [
            (t, sc) for t, sc in db.query(func.substr(Mention.text, 1, _STUDENT_CHARS), Mention.sentiment)
            .filter(Mention.project_id == project_id, Mention.sentiment_source == "llm",
                    Mention.text.isnot(None), Mention.sentiment.isnot(None))
            .order_by(Mention.id).limit(1500).all() if t and t.strip()]
        # 1) il maestro (AI) vota il campione
        job["phase"], job["total"] = "teacher", len(sample)
        for start in range(0, len(sample), _BATCH):
            chunk = sample[start:start + _BATCH]
            try:
                scores = scorer.score([t for _, t in chunk], db=db, org_id=org_id)
            except AiUnavailableError as exc:
                job["status"], job["stop_reason"] = "stopped", exc.code
                break
            except Exception:
                scores = None
            if scores is None:
                job["failed"] += len(chunk)
                continue
            db.bulk_update_mappings(Mention, [
                {"id": mid, "sentiment": sc, "sentiment_source": "llm"}
                for (mid, _), sc in zip(chunk, scores)])
            db.commit()
            job["done"] += len(chunk)
            taught += [(t, sc) for (_, t), sc in zip(chunk, scores)]
        if job["status"] == "stopped":
            return
        # 2) l'allievo impara e viene messo alla prova su esempi che non ha visto
        job["phase"] = "training"
        model, val = sentiment_student.train_and_validate(taught)
        job["report"] = {"ok": val.ok, "reason": val.reason, "accuracy": val.accuracy,
                         "baseline": val.baseline, "n_train": val.n_train, "n_holdout": val.n_holdout,
                         "taught": len(taught)}
        # 3) solo se batte la risposta «tutti uguali» vota il resto
        if model is not None:
            job["phase"] = "applying"
            job["total"], job["done"], job["failed"] = student_target_count(db, project_id), 0, 0
            last = 0
            while True:
                rows = (_student_filter(db.query(Mention.id, func.substr(Mention.text, 1, _STUDENT_CHARS)),
                                        project_id)
                        .filter(Mention.id > last).order_by(Mention.id).limit(_RULES_BATCH).all())
                if not rows:
                    break
                db.bulk_update_mappings(Mention, [
                    {"id": mid, "sentiment": model.score(text), "sentiment_source": "student"}
                    for mid, text in rows])
                db.commit()
                job["done"] += len(rows)
                last = rows[-1][0]
        job["status"] = "done"
    except Exception:
        if db is not None:
            db.rollback()
        job["status"] = "error"
    finally:
        if db is not None:
            db.close()
        _after_mutation(project_id)


@router.post("/projects/{project_id}/sentiment/student", status_code=202)
def start_student(project_id: int, db: Session = Depends(get_db),
                  scorer: SentimentScorer = Depends(get_sentiment_scorer),
                  ctx: AuthCtx = Depends(get_current_user),
                  _ai: AuthCtx = Depends(require_ai_enabled)) -> dict:
    """«Maestro e allievo»: l'AI vota ~400 testi, un modello locale impara e vota il resto."""
    _require_project(db, project_id, ctx)
    resolve_default_model(db, ctx.org_id)          # 409 chiaro se l'org non ha chiavi
    total = student_target_count(db, project_id)
    if total < sentiment_student.MIN_EXAMPLES:
        raise HTTPException(status_code=422, detail="Troppo pochi testi da votare per addestrare un allievo")
    uid = ctx.user.id
    _start_job(db, project_id, total, "student", lambda: _run_student_job(project_id, scorer, ctx.org_id, uid))
    return {"total": total}
