"""Conservazione, estrazione e cancellazione dei dati (RNF-PRIV-OBB-004).

- Politica per progetto (`RetentionPolicy`): mesi di conservazione dei contenuti social e delle
  interazioni digitali (post degli utenti e degli enti) e degli articoli di stampa; NULL = per tutta
  la durata del contratto. Il tipo di contenuto è quello di RepTech (`core.sources.source_type_of`
  sul canale: le testate sono "news", tutto il resto è social) — valutato sul canale e non su
  `mention_enrichment`, così vale anche per le righe non ancora arricchite.
- Scadenza: la data del contenuto (`published_at`) è anteriore a «adesso − N mesi». I contenuti
  senza data non scadono (non si può stabilire da quando sono conservati).
- `purge_ids` è il nucleo unico della cancellazione (scadenza e richiesta del Supervisor): elimina le
  mention e TUTTE le righe che ne dipendono in un'unica transazione, poi ricalcola duplicati,
  aggregato giornaliero, interlocuzioni (risposte, esiti e reiterazioni non restano appese a righe
  cancellate) e svuota le cache dei pannelli.
- Job giornaliero: `scheduler_loop` (thread avviato da `main.py` se `RETENTION_SCHEDULER_ENABLED`),
  una sessione per progetto: l'errore di un progetto non blocca gli altri.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import date, datetime, time as dtime, timedelta, timezone
from typing import Callable, Iterable, Iterator

from dateutil.relativedelta import relativedelta
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models import (Interlocution, Mention, MentionBrand, MentionEnrichment, MentionEntity, MentionPrediction,
                        MentionTheme, Project, RetentionPolicy)
from app.reptech.core.sources import NEWS_CHANNELS, source_type_of

logger = logging.getLogger(__name__)

MIN_MONTHS, MAX_MONTHS = 1, 120
KINDS = ("all", "social", "news")
KIND_LABEL = {"social": "Contenuti social e interazioni digitali", "news": "Articoli di stampa"}
FIELD_LABEL = {"social_months": "Contenuti social e interazioni digitali – mesi",
               "news_months": "Articoli di stampa – mesi"}
CHUNK = 500                        # id per istruzione IN (limite parametri SQLite: 999)
RUN_EVERY = timedelta(hours=24)    # una cancellazione per scadenza al giorno per progetto
CHECK_EVERY_SECONDS = 3600.0       # il thread controlla ogni ora quali progetti sono "dovuti"
FIRST_RUN_DELAY_SECONDS = 60.0     # primo controllo poco dopo l'avvio


class RetentionError(ValueError):
    """Valore non valido: il messaggio è già in italiano, pronto per il 422."""


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def validate_months(field: str, value) -> int | None:
    """Intero tra 1 e 120, oppure vuoto (None/"") = per tutta la durata del contratto."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if isinstance(value, bool):
        ok = False
    elif isinstance(value, int):
        ok = True
    elif isinstance(value, float) and value.is_integer():
        value, ok = int(value), True
    elif isinstance(value, str) and value.strip().isdigit():
        value, ok = int(value.strip()), True
    else:
        ok = False
    if not ok or not (MIN_MONTHS <= value <= MAX_MONTHS):
        raise RetentionError(f"«{FIELD_LABEL.get(field, field)}»: inserire un numero intero tra {MIN_MONTHS} e "
                             f"{MAX_MONTHS}, oppure lasciare vuoto (conservazione per tutta la durata del contratto).")
    return value


def cutoff(now: datetime, months: int) -> datetime:
    """Istante prima del quale un contenuto è scaduto: adesso meno N mesi di calendario."""
    return now - relativedelta(months=months)


def _db_dt(db: Session, dt: datetime) -> datetime:
    """Datetime da confrontare con le colonne: SQLite conserva datetime naive UTC."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).replace(tzinfo=None) if db.bind.dialect.name == "sqlite" else dt


def _iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt.isoformat(timespec="seconds")


def is_news():
    """Stessa regola di `source_type_of`: il canale (senza spazi, minuscolo) è una testata."""
    return func.lower(func.trim(func.coalesce(Mention.channel, ""))).in_(sorted(NEWS_CHANNELS))


def kind_clause(kind: str):
    if kind == "news":
        return is_news()
    if kind == "social":
        return ~is_news()
    return None


# --- selezione dei contenuti -----------------------------------------------------------------

@dataclass(frozen=True)
class ContentFilter:
    """Filtri dell'estrazione e della cancellazione su richiesta."""
    kind: str = "all"                       # all | social | news
    date_from: date | None = None           # compresa
    date_to: date | None = None             # compresa
    entity: str | None = None               # chiave dell'ente (citato o autore)

    def validate(self) -> None:
        if self.kind not in KINDS:
            raise RetentionError("Tipo di contenuto non valido: usare «social», «news» o «all».")
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise RetentionError("La data iniziale non può essere successiva alla data finale.")

    def as_dict(self) -> dict:
        return {"kind": self.kind, "date_from": self.date_from.isoformat() if self.date_from else None,
                "date_to": self.date_to.isoformat() if self.date_to else None, "entity": self.entity or None}


def _entity_clause(project_id: int, key: str):
    """Contenuti che riguardano l'ente: lo citano (esplicita o implicita), ne sono il bersaglio o
    ne sono l'autore (post dell'account dell'ente)."""
    cited = select(MentionEntity.mention_id).where(MentionEntity.project_id == project_id,
                                                   MentionEntity.entity_key == key)
    enr = select(MentionEnrichment.mention_id).where(
        MentionEnrichment.project_id == project_id,
        or_(MentionEnrichment.target_entity == key, MentionEnrichment.author_entity == key))
    return or_(Mention.id.in_(cited), Mention.id.in_(enr))


def filter_query(db: Session, project_id: int, f: ContentFilter):
    q = db.query(Mention.id).filter(Mention.project_id == project_id)
    kc = kind_clause(f.kind)
    if kc is not None:
        q = q.filter(kc)
    if f.date_from:
        q = q.filter(Mention.published_at >= _db_dt(db, datetime.combine(f.date_from, dtime.min)))
    if f.date_to:
        q = q.filter(Mention.published_at < _db_dt(db, datetime.combine(f.date_to + timedelta(days=1), dtime.min)))
    if f.entity:
        q = q.filter(_entity_clause(project_id, f.entity))
    return q


def count_by_kind(db: Session, q) -> dict[str, int]:
    """{social, news, total} dei contenuti selezionati da `q` (query di Mention.id)."""
    sub = q.subquery()
    news = (db.query(func.count(Mention.id)).filter(Mention.id.in_(select(sub.c.id)), is_news()).scalar() or 0)
    total = db.query(func.count()).select_from(sub).scalar() or 0
    return {"social": total - news, "news": news, "total": total}


def matching(db: Session, project_id: int, f: ContentFilter) -> dict[str, int]:
    return count_by_kind(db, filter_query(db, project_id, f))


def expired_query(db: Session, project_id: int, kind: str, months: int, now: datetime):
    return (db.query(Mention.id).filter(Mention.project_id == project_id, kind_clause(kind),
                                        Mention.published_at.isnot(None),
                                        Mention.published_at < _db_dt(db, cutoff(now, months))))


def preview(db: Session, project_id: int, social_months: int | None, news_months: int | None,
            now: datetime | None = None) -> dict:
    """Quanti contenuti la politica cancellerebbe adesso."""
    now = now or now_utc()
    out = {}
    for kind, months in (("social", social_months), ("news", news_months)):
        if months is None:
            out[kind] = {"months": None, "cutoff": None, "count": 0}
        else:
            n = expired_query(db, project_id, kind, months, now).count()
            out[kind] = {"months": months, "cutoff": _iso(cutoff(now, months)), "count": n}
    out["total"] = out["social"]["count"] + out["news"]["count"]
    return out


# --- nucleo della cancellazione ------------------------------------------------------------------

def _chunks(ids: list[int], n: int = CHUNK) -> Iterator[list[int]]:
    for i in range(0, len(ids), n):
        yield ids[i:i + n]


# tempi di intervento, di risoluzione dichiarata dall'ente e di conferma dell'utente: derivano da risposta,
# esito e intervento; se uno di quei contenuti è cancellato si azzerano tutti (li ricalcola `after_purge`)
_NO_TIMES = {Interlocution.intervention_mention_id: None, Interlocution.intervention_at: None,
             Interlocution.intervention_minutes: None, Interlocution.entity_resolution_minutes: None,
             Interlocution.user_confirmation_minutes: None}


def purge_ids(db: Session, project_id: int, ids: Iterable[int]) -> dict[str, int]:
    """Cancella le mention `ids` del progetto e le righe che ne dipendono, in UNA transazione.

    Interlocuzioni: quelle aperte da un contenuto cancellato si eliminano (e le reiterazioni che le
    citano perdono il riferimento); quelle la cui risposta, esito o intervento è cancellato restano, senza
    risposta/esito e senza i tre tempi, finché `after_purge` non ricostruisce la tabella. Ordine figli → padri: valido su
    Postgres (FK applicate) e su SQLite (FK non applicate, nessuna riga orfana)."""
    ids = sorted({int(i) for i in ids})
    counts = {"mentions": 0, "interlocutions": 0, "enrichments": 0, "entities": 0, "predictions": 0,
              "themes": 0, "brands": 0}
    if not ids:
        return counts
    try:
        for part in _chunks(ids):
            il_ids = [i for (i,) in db.query(Interlocution.id).filter(Interlocution.project_id == project_id,
                                                                       Interlocution.mention_id.in_(part))]
            for il_part in _chunks(il_ids):
                db.query(Interlocution).filter(Interlocution.project_id == project_id,
                                               Interlocution.reiteration_of.in_(il_part)
                                               ).update({Interlocution.reiteration_of: None,
                                                         Interlocution.reiteration_same_topic: False},
                                                        synchronize_session=False)
                counts["interlocutions"] += db.query(Interlocution).filter(Interlocution.id.in_(il_part)).delete(
                    synchronize_session=False)
            db.query(Interlocution).filter(Interlocution.response_mention_id.in_(part)).update(
                {Interlocution.response_mention_id: None, Interlocution.response_at: None,
                 Interlocution.response_minutes: None, Interlocution.match_method: "none",
                 Interlocution.outcome: None, Interlocution.outcome_mention_id: None, Interlocution.outcome_at: None,
                 Interlocution.resolution_minutes: None, Interlocution.private_handoff: False, **_NO_TIMES},
                synchronize_session=False)
            db.query(Interlocution).filter(Interlocution.outcome_mention_id.in_(part)).update(
                {Interlocution.outcome: None, Interlocution.outcome_mention_id: None, Interlocution.outcome_at: None,
                 Interlocution.resolution_minutes: None, Interlocution.private_handoff: False, **_NO_TIMES},
                synchronize_session=False)
            db.query(Interlocution).filter(Interlocution.intervention_mention_id.in_(part)).update(
                _NO_TIMES, synchronize_session=False)
            for key, model in (("predictions", MentionPrediction), ("enrichments", MentionEnrichment),
                               ("entities", MentionEntity), ("themes", MentionTheme), ("brands", MentionBrand)):
                counts[key] += db.query(model).filter(model.mention_id.in_(part)).delete(synchronize_session=False)
            counts["mentions"] += db.query(Mention).filter(Mention.project_id == project_id,
                                                           Mention.id.in_(part)).delete(synchronize_session=False)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return counts


def after_purge(db: Session, project: Project) -> None:
    """Ricalcoli dopo una cancellazione: ciò che dipende dall'insieme delle righe rimaste."""
    pid = project.id
    from app.metrics.dedup import recompute_duplicates_full
    recompute_duplicates_full(db, pid)            # un cluster di duplicati può scendere sotto soglia
    from app.metrics.daily_store import rebuild_metrics_daily
    rebuild_metrics_daily(db, pid, force=True)
    if project.kind == "reptech":
        from app.reptech.interlocutions import run_interlocutions
        run_interlocutions(db, pid)               # risposte, esiti e reiterazioni sulle righe rimaste
        from app.reptech.topic_model import enqueue_run
        enqueue_run(db, pid, requested_by="conservazione dati")   # topic generali senza i contenuti cancellati
    # temi e brand materializzati: il marker (conteggio mention) è ora stantio → rebuild pigro
    from app.reptech.pipeline import _clear_caches
    _clear_caches()
    from app.metrics import warmer
    warmer.enqueue(pid, "retention")


class ProjectBusy(RuntimeError):
    """Arricchimento o job sui modelli in corso sullo stesso progetto."""


def exclusive(project_id: int, org_id: int | None, fn: Callable[[], dict]) -> dict:
    """Esegue `fn` nello slot dei job RepTech del progetto (mai insieme all'arricchimento, che
    riscrive le stesse righe). Un arricchimento richiesto nel frattempo parte subito dopo."""
    from app.api import reptech_jobs as rj
    with rj._LOCK:
        job = rj._JOBS.get(project_id)
        if job and job["status"] == "running":
            raise ProjectBusy("Arricchimento in corso sul progetto: riprovare tra qualche minuto.")
        job = {"status": "running", "stage": "retention", "kind": "retention", "total": 0, "done": 0, "failed": 0,
               "rerun": False, "error": None, "org_id": org_id}
        rj._JOBS[project_id] = job
    try:
        out = fn()
        job["status"] = "done"
        return out
    except Exception as exc:
        job["status"], job["error"] = "error", str(exc)[:300]
        raise
    finally:
        with rj._LOCK:
            rerun = job.get("rerun")
            backlog = bool(job.pop("rerun_backlog", False))      # «Ricalcola» chiesto nel frattempo (D15)
            job["rerun"] = False
        if rerun:
            rj.start_enrichment_background(project_id, org_id, backlog=backlog)


def delete_matching(db: Session, project: Project, ids: list[int], by_kind: dict[str, int]) -> dict:
    """Cancellazione su richiesta (o per scadenza) di un insieme di contenuti già selezionato;
    `by_kind` = {social, news, total} dello stesso insieme (calcolato in SQL dal chiamante)."""
    def work():
        rows = purge_ids(db, project.id, ids)
        if rows["mentions"]:
            after_purge(db, project)
        return {**by_kind, "rows": rows}
    return exclusive(project.id, project.org_id, work)


def _all_ids(db: Session, q) -> list[int]:
    return [i for (i,) in q.order_by(Mention.id)]


def apply_policy(db: Session, project: Project, policy: RetentionPolicy, now: datetime | None = None) -> dict:
    """Cancella i contenuti scaduti secondo la politica del progetto e registra l'esito."""
    now = now or now_utc()
    ids: list[int] = []
    by_kind = {"social": 0, "news": 0}
    detail: dict = {"project_id": project.id, "trigger": "scadenza"}
    for kind, months in (("social", policy.social_months), ("news", policy.news_months)):
        if months is not None:
            found = _all_ids(db, expired_query(db, project.id, kind, months, now))
            ids += found
            by_kind[kind] = len(found)
            detail[f"{kind}_months"] = months
            detail[f"cutoff_{kind}"] = _iso(cutoff(now, months))
    res = delete_matching(db, project, ids, {**by_kind, "total": len(ids)})
    result = {"at": _iso(now), "social": res["social"], "news": res["news"], "deleted": res["rows"]["mentions"],
              "status": "ok"}
    policy = db.get(RetentionPolicy, policy.id)
    policy.last_run_at, policy.last_run_result = now, result
    db.commit()
    if res["rows"]["mentions"]:
        from app.security import audit
        audit.record(db, "data.retention_purge", org_id=project.org_id,
                     detail={**detail, "social": res["social"], "news": res["news"], "rows": res["rows"]})
    return result


# --- job giornaliero -------------------------------------------------------------------------

def _aware(dt: datetime | None) -> datetime | None:
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def due_policies(db: Session, now: datetime) -> list[int]:
    """Id delle politiche con almeno un termine configurato e non eseguite nelle ultime 24 ore."""
    out = []
    for p in (db.query(RetentionPolicy)
              .filter(or_(RetentionPolicy.social_months.isnot(None), RetentionPolicy.news_months.isnot(None)))
              .order_by(RetentionPolicy.id)):
        last = _aware(p.last_run_at)
        if last is None or last + RUN_EVERY <= now:
            out.append(p.id)
    return out


def run_due(session_factory, now: datetime | None = None) -> dict[int, dict]:
    """Applica le politiche dovute, una sessione per progetto (un errore non blocca gli altri)."""
    now = now or now_utc()
    with session_factory() as db:
        ids = due_policies(db, now)
    results: dict[int, dict] = {}
    for policy_id in ids:
        with session_factory() as db:
            policy = db.get(RetentionPolicy, policy_id)
            project = db.get(Project, policy.project_id) if policy else None
            if project is None:
                continue
            try:
                results[project.id] = apply_policy(db, project, policy, now)
            except ProjectBusy:
                results[project.id] = {"status": "busy"}      # riprova al prossimo controllo
            except Exception as exc:  # noqa: BLE001 — un progetto in errore non ferma gli altri
                logger.exception("conservazione dati: errore sul progetto %s", project.id)
                db.rollback()
                results[project.id] = {"status": "error", "error": str(exc)[:300]}
                try:
                    policy = db.get(RetentionPolicy, policy_id)
                    policy.last_run_result = {"at": _iso(now), "status": "error",
                                              "error": exc.__class__.__name__}
                    db.commit()
                    from app.security import audit
                    audit.record(db, "data.retention_purge", outcome="fail", org_id=project.org_id,
                                 detail={"project_id": project.id, "trigger": "scadenza",
                                         "error": exc.__class__.__name__})
                except Exception:  # noqa: BLE001
                    logger.exception("conservazione dati: esito non registrato per il progetto %s", project.id)
    return results


def scheduler_loop(session_factory, *, sleep: Callable[[float], None] = time.sleep,
                   clock: Callable[[], datetime] = now_utc, first_delay: float = FIRST_RUN_DELAY_SECONDS,
                   interval: float = CHECK_EVERY_SECONDS, max_cycles: int | None = None) -> int:
    """Ciclo del thread: primo controllo poco dopo l'avvio, poi ogni `interval` secondi; ogni progetto
    viene trattato al più una volta ogni 24 ore (`due_policies`). `sleep`/`clock` iniettabili (test)."""
    sleep(first_delay)
    cycles = 0
    while True:
        try:
            run_due(session_factory, clock())
        except Exception:  # noqa: BLE001
            logger.exception("conservazione dati: errore nel ciclo")
        cycles += 1
        if max_cycles is not None and cycles >= max_cycles:
            return cycles
        sleep(interval)


def start_scheduler() -> None:  # pragma: no cover — thread di servizio
    import threading

    from app.db import SessionLocal
    threading.Thread(target=lambda: scheduler_loop(SessionLocal), daemon=True, name="retention-scheduler").start()
    logger.info("scheduler conservazione dati avviato")


# --- estrazione CSV ----------------------------------------------------------------------------

EXPORT_COLUMNS = ["id", "data", "tipo", "canale", "dominio", "autore", "titolo", "testo", "url", "ente",
                  "nome_ente", "ruolo_autore", "sentiment", "score_sentiment", "topic", "tono", "interlocuzione",
                  "escluso"]


def export_rows(db: Session, project_id: int, ids: list[int], meta: dict[str, dict]) -> Iterator[list]:
    """Righe del CSV nell'ordine di `ids`, a blocchi (niente cursori aperti durante lo streaming)."""
    for part in _chunks(ids):
        rows = (db.query(Mention, MentionEnrichment)
                .outerjoin(MentionEnrichment, MentionEnrichment.mention_id == Mention.id)
                .filter(Mention.project_id == project_id, Mention.id.in_(part)).order_by(Mention.id).all())
        for m, e in rows:
            kind = "news" if source_type_of(m.channel) == "news" else "social"
            ent = e.target_entity if e else None
            yield [m.id, _iso(m.published_at), kind, m.channel, m.domain, m.author_handle or m.author_name,
                   m.title, m.text, m.url, ent, meta.get(ent, {}).get("name") if ent else None,
                   e.author_role if e else None, e.sentiment_class if e else None,
                   e.sentiment_score if e else None, e.topic_primary if e else None, e.tone if e else None,
                   ("sì" if e.is_interlocution else "no") if e and e.is_interlocution is not None else None,
                   e.excluded_reason if e else None]


def csv_stream(rows: Iterable[list]) -> Iterator[bytes]:
    """CSV UTF-8 con BOM e separatore «;» (come report e registro: si apre direttamente in Excel)."""
    import csv
    import io
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    buf.write("﻿")
    w.writerow(EXPORT_COLUMNS)
    n = 0
    for r in rows:
        w.writerow(["" if x is None else x for x in r])
        n += 1
        if n % CHUNK == 0:
            yield buf.getvalue().encode("utf-8")
            buf.seek(0)
            buf.truncate(0)
    tail = buf.getvalue()
    if tail:
        yield tail.encode("utf-8")
