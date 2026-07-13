# Stima età autori — Fase 1 (euristica per-autore) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Stimare la fascia d'età dell'autore (`estimated_age_band` + `age_confidence`) con un motore euristico deterministico per-autore (canale + segnali linguistici), zero costo, presentata come stima di cluster dietro coverage gate + copy etico.

**Architecture:** Motore puro `app/metrics/age.py` (prior-di-canale + voto keyword) → colonne denormalizzate su `Mention` → job opt-in in background (riusa lo scheletro del sentiment, worker DETERMINISTICO, per-autore, solo sottoinsieme social) → pannello Dashboard (mirror `gender_breakdown` pura+SQL) dietro `CoveragePanel`. Migrazione additiva + backfill idempotente.

**Tech Stack:** FastAPI + SQLAlchemy 2.0 + Alembic, React+TS+Vite+Tailwind+shadcn/ui, pytest + vitest.

## Global Constraints

- **Zero costo / zero LLM:** Fase 1 è puramente euristica. NIENTE `resolve_default_model`, niente 409, niente Fake/DI scorer nel job (worker deterministico). Nessuna dipendenza nuova (solo stdlib `re`/`collections`).
- **Per-autore:** una stima per `author_handle` distinto (canale dominante + testo aggregato); tutti i post dell'autore ereditano la stessa `(band, confidence)`.
- **Solo social:** i canali news (WEB/PRINT/WORDPRESS/BLOG/RSS/…) → banda `None` (non persone). Il job target filtra `lower(channel) IN SOCIAL_CHANNELS`. Il coverage gate (known/total<15%) nasconde i dataset news-heavy.
- **Schema additivo:** 2 colonne nullable (`estimated_age_band` Text, `age_confidence` Float) + 1 migrazione. Nessuna modifica a colonne esistenti. NON in `FIELD_TYPES`, mai in export/MentionOut.
- **Parità:** `age_breakdown` pura == `sql_age_breakdown` (round 3 decimali su avg_confidence assorbe ULP). Smoke Postgres.
- **Bande:** `"18-24" / "25-34" / "35-44" / "45-54" / "55+" / None`.
- **Etica:** presentazione come "stima di cluster, non dato certo del singolo"; confidenza media mostrata.
- **Migrazione:** `down_revision = "m3c4d5e6f7a8"` (head corrente).
- **Commit trailer (due `-m`):** `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

## File Structure

- `app/metrics/age.py` — motore euristico puro (nuovo).
- `app/models/mention.py` — 2 colonne.
- `app/metrics/insights.py` — `age_breakdown(rows)` pura.
- `app/metrics/sql_summary.py` — `sql_age_breakdown` + wiring in `_audience_breakdowns`/`_empty_audience_breakdowns`.
- `app/api/age.py` — job + endpoint (nuovo); router in `app/main.py`.
- `app/migrations_support.py` — `backfill_estimated_age`.
- `alembic/versions/n4d5e6f7a8b9_estimated_age.py` — migrazione.
- `frontend/src/api.ts` — tipi + `startAgeEstimate`/`getAgeStatus` + `age_breakdown` nell'audience type.
- `frontend/src/components/AgeEstimateCard.tsx` — trigger (nuovo).
- `frontend/src/components/dashboard/AudienceDetails.tsx` — monta `CoveragePanel` età.
- test backend/frontend come da task.

---

### Task 1: Motore euristico `app/metrics/age.py` (puro)

**Files:**
- Create: `app/metrics/age.py`
- Test: `backend/tests/test_age.py` (create)

**Interfaces:**
- Produces:
  - `SOCIAL_CHANNELS: set[str]` (canali lowercase con prior; usato dal job target).
  - `estimate_age(channel: str | None, text: str | None) -> tuple[str | None, float]`
  - `estimate_age_for_author(rows) -> tuple[str | None, float]` (rows: iterable di `(channel, text)`).

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/test_age.py
from app.metrics.age import estimate_age, estimate_age_for_author, SOCIAL_CHANNELS


def test_channel_prior_only():
    # solo canale, nessuna keyword → banda del prior, conf = peso base
    assert estimate_age("TikTok", "ciao a tutti") == ("18-24", 0.55)
    assert estimate_age("LinkedIn", "nuovo ruolo") == ("35-44", 0.45)
    assert estimate_age("facebook", "buongiorno") == ("45-54", 0.45)


def test_news_and_unknown_channel_none():
    assert estimate_age("WEB", "articolo di cronaca") == (None, 0.0)
    assert estimate_age(None, "senza canale") == (None, 0.0)
    assert estimate_age("PRINT", "testata") == (None, 0.0)


def test_linguistic_signal_overrides_prior():
    # canale twitter (prior 25-34) ma keyword 'pensione'/'nipoti' → 55+ vince
    band, conf = estimate_age("Twitter", "finalmente in pensione, gioco coi nipoti")
    assert band == "55+" and conf >= 0.5


def test_linguistic_signal_agrees_boosts():
    # tiktok (18-24) + 'maturità' (18-24) concordano → conf più alta del solo prior
    band, conf = estimate_age("TikTok", "ansia da maturità raga")
    assert band == "18-24" and conf > 0.55


def test_no_signal_none():
    # canale news + nessuna keyword → None
    assert estimate_age("WEB", "nessun segnale utile qui") == (None, 0.0)


def test_estimate_for_author_dominant_channel_and_pooled_text():
    rows = [("Instagram", "foto vacanza"), ("Instagram", "mutuo appena preso"), ("WEB", "")]
    band, conf = estimate_age_for_author(rows)
    # canale dominante Instagram (25-34) + 'mutuo' (25-34) → 25-34
    assert band == "25-34" and conf > 0.0


def test_social_channels_set():
    assert "tiktok" in SOCIAL_CHANNELS and "linkedin" in SOCIAL_CHANNELS
    assert "web" not in SOCIAL_CHANNELS
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && .venv/bin/python -m pytest tests/test_age.py -q`
Expected: FAIL con `ModuleNotFoundError: app.metrics.age`.

- [ ] **Step 3: Implement `app/metrics/age.py`**

```python
from __future__ import annotations
import re
from collections import Counter

_BANDS = ["18-24", "25-34", "35-44", "45-54", "55+"]

# canale (lowercase) -> (banda, peso base). I canali news NON compaiono → prior None.
_CHANNEL_PRIOR: dict[str, tuple[str, float]] = {
    "tiktok": ("18-24", 0.55),
    "instagram": ("25-34", 0.45),
    "reddit": ("25-34", 0.40),
    "twitter": ("25-34", 0.35),
    "x": ("25-34", 0.35),
    "bluesky": ("25-34", 0.35),
    "youtube": ("25-34", 0.30),
    "vk": ("25-34", 0.30),
    "linkedin": ("35-44", 0.45),
    "facebook": ("45-54", 0.45),
}
SOCIAL_CHANNELS: set[str] = set(_CHANNEL_PRIOR)

# keyword (IT, lowercase, word-boundary) -> banda votata. Peso fisso per match.
_KEYWORDS: dict[str, set[str]] = {
    "18-24": {"maturità", "liceo", "erasmus", "matricola", "superiori", "cringe", "raga"},
    "25-34": {"mutuo", "laurea", "tesi", "primo lavoro", "coinquilino", "coinquilina", "tirocinio"},
    "35-44": {"figli", "asilo", "nido", "pediatra", "materna", "mio figlio", "mia figlia"},
    "55+": {"pensione", "nipoti", "nipotini", "previdenza", "badante"},
}
_KW_WEIGHT = 0.5

# regex word-boundary precompilate per keyword (unicode-aware)
_KW_RE: dict[str, list[re.Pattern]] = {
    band: [re.compile(r"(?<!\w)" + re.escape(kw) + r"(?!\w)", re.IGNORECASE) for kw in kws]
    for band, kws in _KEYWORDS.items()
}


def estimate_age(channel: str | None, text: str | None) -> tuple[str | None, float]:
    """(banda, confidenza) da UN canale + testo. None se news/ignoto e nessuna keyword."""
    ch = (channel or "").strip().lower()
    prior = _CHANNEL_PRIOR.get(ch)
    nt = text or ""
    votes = {b: 0.0 for b in _BANDS}
    n_kw = 0
    for band, patterns in _KW_RE.items():
        for p in patterns:
            if p.search(nt):
                votes[band] += _KW_WEIGHT
                n_kw += 1
    if n_kw == 0:
        # nessun segnale linguistico: vale solo il prior di canale
        if prior is None:
            return None, 0.0
        return prior[0], round(prior[1], 2)
    if prior is not None:
        votes[prior[0]] += prior[1]
    total = sum(votes.values())
    # argmax deterministico: primo max scorrendo _BANDS (giovane su parità)
    band = max(_BANDS, key=lambda b: votes[b]) if total > 0 else None
    if band is None or votes[band] <= 0:
        return None, 0.0
    conf = round(min(0.9, max(0.2, votes[band] / total)), 2)
    return band, conf


def estimate_age_for_author(rows) -> tuple[str | None, float]:
    """rows: iterable di (channel, text). Canale dominante + testo aggregato (cap 5000)."""
    channels = [(c or "").strip().lower() for c, _ in rows if c]
    dominant = Counter(channels).most_common(1)[0][0] if channels else None
    text = " ".join(t for _, t in rows if t)[:5000]
    return estimate_age(dominant, text)
```

NB `max(_BANDS, key=lambda b: votes[b])` restituisce il PRIMO massimo nell'ordine di `_BANDS` (giovane→vecchio) → tie-break deterministico verso la banda più giovane.

- [ ] **Step 4: Run test to verify it passes**

Run: `cd backend && .venv/bin/python -m pytest tests/test_age.py -q`
Expected: PASS (7 passed).

- [ ] **Step 5: Commit**

```bash
git add backend/app/metrics/age.py backend/tests/test_age.py
git commit -m "feat(age): motore euristico puro stima età (prior canale + voto keyword)" \
  -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

### Task 2: Colonne + breakdown pura/SQL + wiring audience

**Files:**
- Modify: `app/models/mention.py`
- Modify: `app/metrics/insights.py`
- Modify: `app/metrics/sql_summary.py`
- Test: `backend/tests/test_age_breakdown.py` (create)

**Interfaces:**
- Consumes: nulla di nuovo (le colonne le legge da `Mention`).
- Produces:
  - `Mention.estimated_age_band: Mapped[str|None]`, `Mention.age_confidence: Mapped[float|None]`.
  - `age_breakdown(rows) -> dict` in `insights.py`.
  - `sql_age_breakdown(db, conds) -> dict` in `sql_summary.py`; chiave `"age_breakdown"` in `_audience_breakdowns`/`_empty_audience_breakdowns`.
  - Shape: `{"items": [{"label": band, "volume": int}], "known": int, "total": int, "avg_confidence": float|None}`.

- [ ] **Step 1: Add the model columns**

In `app/models/mention.py`, accanto a `gender` (dopo la riga `gender: Mapped[...]`):

```python
    # Stima di cluster della fascia d'età dell'autore (euristica per-autore, Fase 1).
    # Derivata, NON in FIELD_TYPES, mai un dato certo del singolo.
    estimated_age_band: Mapped[str | None] = mapped_column(Text, default=None)
    age_confidence: Mapped[float | None] = mapped_column(Float, default=None)
```
(`Text` e `Float` sono già importati nel file.)

- [ ] **Step 2: Write the failing parity test**

```python
# backend/tests/test_age_breakdown.py
from sqlalchemy.orm import sessionmaker
from sqlalchemy import select
from app.models import Mention, Project
from app.metrics.insights import age_breakdown
from app.metrics.sql_summary import sql_age_breakdown


def _seed(db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="P", org_id=db_org_id); s.add(p); s.flush()
        s.add_all([
            Mention(project_id=p.id, author_handle="@a", channel="TikTok",
                    estimated_age_band="18-24", age_confidence=0.55),
            Mention(project_id=p.id, author_handle="@a", channel="TikTok",
                    estimated_age_band="18-24", age_confidence=0.55),
            Mention(project_id=p.id, author_handle="@b", channel="LinkedIn",
                    estimated_age_band="35-44", age_confidence=0.45),
            Mention(project_id=p.id, author_handle="@n", channel="WEB",
                    estimated_age_band=None, age_confidence=None),  # news → non stimato
        ])
        s.commit(); return p.id


def test_age_breakdown_pure():
    rows = [
        {"estimated_age_band": "18-24", "age_confidence": 0.55},
        {"estimated_age_band": "18-24", "age_confidence": 0.55},
        {"estimated_age_band": "35-44", "age_confidence": 0.45},
        {"estimated_age_band": None, "age_confidence": None},
    ]
    b = age_breakdown(rows)
    assert b["total"] == 4 and b["known"] == 3
    assert b["items"] == [{"label": "18-24", "volume": 2}, {"label": "35-44", "volume": 1}]
    assert b["avg_confidence"] == round((0.55 + 0.55 + 0.45) / 3, 3)


def test_age_breakdown_parity_pure_vs_sql(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    db = sessionmaker(bind=db_engine)()
    conds = [Mention.project_id == pid]
    sql = sql_age_breakdown(db, conds)
    rows = [{"estimated_age_band": m.estimated_age_band, "age_confidence": m.age_confidence}
            for m in db.execute(select(Mention).where(Mention.project_id == pid)).scalars()]
    pure = age_breakdown(rows)
    assert sql == pure
    db.close()
```

- [ ] **Step 3: Run test to verify it fails**

Run: `cd backend && .venv/bin/python -m pytest tests/test_age_breakdown.py -q`
Expected: FAIL con `ImportError` (`age_breakdown` / `sql_age_breakdown` non esistono).

- [ ] **Step 4: Implement `age_breakdown` (pura)**

In `app/metrics/insights.py`, dopo `gender_breakdown`:

```python
def age_breakdown(rows):
    c: dict[str, int] = {}
    total = len(rows)
    known = 0
    conf_sum = 0.0
    for r in rows:
        band = r.get("estimated_age_band")
        if band is None:
            continue
        known += 1
        c[band] = c.get(band, 0) + 1
        conf_sum += float(r.get("age_confidence") or 0.0)
    items = sorted(({"label": k, "volume": v} for k, v in c.items()),
                   key=lambda x: (-x["volume"], x["label"]))
    return {"items": items, "known": known, "total": total,
            "avg_confidence": round(conf_sum / known, 3) if known else None}
```

- [ ] **Step 5: Implement `sql_age_breakdown` + wiring**

In `app/metrics/sql_summary.py`, dopo `sql_gender_breakdown`:

```python
def sql_age_breakdown(db: Session, conds: list) -> dict:
    rows = db.execute(
        select(Mention.estimated_age_band, func.count().label("vol"),
               func.sum(Mention.age_confidence).label("csum"))
        .where(*conds).group_by(Mention.estimated_age_band)
    ).all()
    c: dict[str, int] = {}
    total = 0
    known = 0
    conf_sum = 0.0
    for band, vol, csum in rows:
        v = int(vol)
        total += v
        if band is None:
            continue
        known += v
        c[band] = c.get(band, 0) + v
        conf_sum += float(csum or 0.0)
    items = sorted(({"label": k, "volume": v} for k, v in c.items()),
                   key=lambda x: (-x["volume"], x["label"]))
    return {"items": items, "known": known, "total": total,
            "avg_confidence": round(conf_sum / known, 3) if known else None}
```

In `_empty_audience_breakdowns()` aggiungere la chiave:
```python
        "age_breakdown": {"items": [], "known": 0, "total": 0, "avg_confidence": None},
```
In `_audience_breakdowns(...)` aggiungere:
```python
        "age_breakdown": sql_age_breakdown(db, conds),
```

- [ ] **Step 6: Run test to verify it passes**

Run: `cd backend && .venv/bin/python -m pytest tests/test_age_breakdown.py -q`
Expected: PASS (2 passed).

- [ ] **Step 7: Commit**

```bash
git add backend/app/models/mention.py backend/app/metrics/insights.py backend/app/metrics/sql_summary.py backend/tests/test_age_breakdown.py
git commit -m "feat(age): colonne estimated_age_band/age_confidence + age_breakdown pura+SQL nell'audience" \
  -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

### Task 3: Job + endpoint `app/api/age.py`

**Files:**
- Create: `app/api/age.py`
- Modify: `app/main.py` (registra il router)
- Test: `backend/tests/test_age_api.py` (create)

**Interfaces:**
- Consumes: `estimate_age_for_author`, `SOCIAL_CHANNELS` (Task 1); colonne (Task 2).
- Produces: `POST /projects/{id}/age/estimate` (202 `{total}`), `GET /projects/{id}/age/status` (`{status,total,done,remaining}`). Router `age.router`. Seam `_spawn`, `_session_factory`, `_JOBS`.

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/test_age_api.py
from sqlalchemy.orm import sessionmaker
from app.models import Mention, Project
from app.api import age as age_api


def _seed(db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="P", org_id=db_org_id); s.add(p); s.flush()
        s.add_all([
            Mention(project_id=p.id, author_handle="@teen", channel="TikTok", text="ansia maturità"),
            Mention(project_id=p.id, author_handle="@teen", channel="TikTok", text="raga che ansia"),
            Mention(project_id=p.id, author_handle="@pro", channel="LinkedIn", text="nuovo incarico"),
            Mention(project_id=p.id, author_handle="@news", channel="WEB", text="cronaca del giorno"),
        ])
        s.commit(); return p.id


def test_estimate_per_author_social_only(client, db_engine, db_org_id, monkeypatch):
    pid = _seed(db_engine, db_org_id)
    # seam come il job sentiment: _spawn inline (sincrono) + _SESSION_FACTORY sul test engine
    monkeypatch.setattr(age_api, "_spawn", lambda target: target())
    monkeypatch.setattr(age_api, "_SESSION_FACTORY", sessionmaker(bind=db_engine))
    r = client.post(f"/projects/{pid}/age/estimate")
    assert r.status_code == 202
    assert r.json()["total"] == 2  # 2 autori social distinti (@teen, @pro); @news escluso
    db = sessionmaker(bind=db_engine)()
    bands = {m.author_handle: m.estimated_age_band for m in
             db.query(Mention).filter(Mention.project_id == pid).all()}
    assert bands["@teen"] == "18-24"          # entrambi i post del teen coerenti
    assert bands["@pro"] == "35-44"
    assert bands["@news"] is None             # canale news → non stimato
    db.close()
    st = client.get(f"/projects/{pid}/age/status").json()
    assert st["status"] == "done" and st["done"] == 2 and st["remaining"] == 0


def test_status_before_run(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    st = client.get(f"/projects/{pid}/age/status").json()
    assert st["status"] == "idle" and st["remaining"] == 2
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && .venv/bin/python -m pytest tests/test_age_api.py -q`
Expected: FAIL (route 404 / modulo assente).

- [ ] **Step 3: Implement `app/api/age.py`**

```python
import threading

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session, sessionmaker

from app.api.analytics import _require_project
from app.api.deps import AuthCtx, get_current_user
from app.db import get_db
from app.metrics import graph_cache
from app.metrics.age import SOCIAL_CHANNELS, estimate_age_for_author
from app.models import Mention

router = APIRouter()

_JOBS: dict[int, dict] = {}
_LOCK = threading.Lock()
_SESSION_FACTORY = None              # i test lo puntano al loro engine (pattern sentiment)
_UPDATE_CHUNK = 1000


def _session_factory():
    if _SESSION_FACTORY is not None:
        return _SESSION_FACTORY
    from app.db import SessionLocal
    return SessionLocal


def _spawn(target) -> None:  # seam: i test lo rendono inline/no-op
    threading.Thread(target=target, daemon=True).start()


def _target_filter(q, project_id: int):
    return q.filter(Mention.project_id == project_id,
                    Mention.author_handle.isnot(None),
                    Mention.estimated_age_band.is_(None),
                    func.lower(Mention.channel).in_(SOCIAL_CHANNELS),
                    Mention.spam.isnot(True),
                    Mention.is_duplicate.isnot(True))


def _run_job(project_id: int) -> None:
    job = _JOBS[project_id]
    db = None
    try:
        db = _session_factory()()
        rows = _target_filter(
            db.query(Mention.id, Mention.author_handle, Mention.channel, Mention.text),
            project_id).all()
        by_author: dict[str, list] = {}
        for mid, author, channel, text in rows:
            by_author.setdefault(author, []).append((mid, channel, text))
        job["total"] = len(by_author)
        for author, arows in by_author.items():
            band, conf = estimate_age_for_author([(c, t) for _, c, t in arows])
            ids = [mid for mid, _, _ in arows]
            for i in range(0, len(ids), _UPDATE_CHUNK):
                db.query(Mention).filter(Mention.id.in_(ids[i:i + _UPDATE_CHUNK])).update(
                    {"estimated_age_band": band, "age_confidence": conf},
                    synchronize_session=False)
            db.commit()
            job["done"] += 1
        job["status"] = "done"
    except Exception:
        if db is not None:
            db.rollback()
        job["status"] = "error"
    finally:
        if db is not None:
            db.close()
        graph_cache.panels.clear()
        graph_cache.brand_ids.clear()
        graph_cache.clear()
        graph_cache.exec_summary.clear()
        try:
            from app.metrics.daily_store import rebuild_metrics_daily
            fresh = _session_factory()()
            try:
                rebuild_metrics_daily(fresh, project_id, force=True)
            finally:
                fresh.close()
        except Exception:
            pass


def _remaining(db: Session, project_id: int) -> int:
    return _target_filter(
        db.query(func.count(func.distinct(Mention.author_handle))), project_id).scalar() or 0


@router.post("/projects/{project_id}/age/estimate", status_code=202)
def start_estimate(project_id: int, db: Session = Depends(get_db),
                   ctx: AuthCtx = Depends(get_current_user)) -> dict:
    _require_project(db, project_id, ctx)
    with _LOCK:
        if _JOBS.get(project_id, {}).get("status") == "running":
            raise HTTPException(status_code=409, detail="Stima già in corso")
        total = _remaining(db, project_id)
        _JOBS[project_id] = {"status": "running", "total": total, "done": 0}
    try:
        _spawn(lambda: _run_job(project_id))
    except Exception:
        _JOBS[project_id]["status"] = "error"
        raise HTTPException(status_code=500, detail="Avvio del job non riuscito")
    return {"total": total}


@router.get("/projects/{project_id}/age/status")
def estimate_status(project_id: int, db: Session = Depends(get_db),
                    ctx: AuthCtx = Depends(get_current_user)) -> dict:
    _require_project(db, project_id, ctx)
    job = _JOBS.get(project_id)
    remaining = _remaining(db, project_id)
    if job is None:
        return {"status": "idle", "total": 0, "done": 0, "remaining": remaining}
    return {"status": job["status"], "total": job["total"], "done": job["done"],
            "remaining": remaining}
```

- [ ] **Step 4: Register the router + conftest reset**

In `app/main.py`, vicino agli altri `app.include_router(...)` (es. dopo `sentiment`):
```python
from app.api import age
app.include_router(age.router)
```

In `backend/tests/conftest.py`, nel fixture `client`, accanto al reset del sentiment
(`_sentiment_api._JOBS.clear()` / `_SESSION_FACTORY = None`), aggiungere il reset dell'età
(evita pollution cross-test dei `_JOBS` per pid riusati):
```python
    from app.api import age as _age_api
    _age_api._JOBS.clear()
    _age_api._SESSION_FACTORY = None
```

- [ ] **Step 5: Run test to verify it passes**

Run: `cd backend && .venv/bin/python -m pytest tests/test_age_api.py -q`
Expected: PASS (2 passed).

- [ ] **Step 6: Full suite (SQLite) — no regression**

Run: `cd backend && .venv/bin/python -m pytest -p no:cacheprovider 2>&1 | grep -iE "passed|failed" | tail -2`
Expected: `N passed`, 0 failed.

- [ ] **Step 7: Commit**

```bash
git add backend/app/api/age.py backend/app/main.py backend/tests/test_age_api.py
git commit -m "feat(age): job opt-in stima età per-autore (worker deterministico) + endpoint estimate/status" \
  -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

### Task 4: Migrazione + backfill + smoke Postgres

**Files:**
- Modify: `app/migrations_support.py`
- Create: `alembic/versions/n4d5e6f7a8b9_estimated_age.py`
- Test: `backend/tests/test_dedup_backfill.py` (add one test)

**Interfaces:**
- Consumes: `estimate_age_for_author` (Task 1).
- Produces: `backfill_estimated_age(conn) -> int`; migrazione `n4d5e6f7a8b9`.

- [ ] **Step 1: Write the failing backfill test**

Aggiungere in `backend/tests/test_dedup_backfill.py`:

```python
def test_backfill_estimated_age_per_author_social_only():
    from app.migrations_support import backfill_estimated_age
    e = _engine()
    with e.begin() as c:
        c.execute(text("INSERT INTO organizations (name) VALUES ('O')"))
        c.execute(text("INSERT INTO projects (name, org_id) VALUES ('P', 1)"))
        for _ in range(2):
            c.execute(text("INSERT INTO mentions (project_id, author_handle, channel, text) "
                           "VALUES (1,'@teen','TikTok','ansia maturità raga')"))
        c.execute(text("INSERT INTO mentions (project_id, author_handle, channel, text) "
                       "VALUES (1,'@news','WEB','cronaca')"))
    with e.begin() as c:
        n1 = backfill_estimated_age(c)
    with e.connect() as c:
        teen = c.execute(text("SELECT DISTINCT estimated_age_band FROM mentions WHERE author_handle='@teen'")).fetchall()
        news = c.execute(text("SELECT estimated_age_band FROM mentions WHERE author_handle='@news'")).scalar()
    assert n1 == 2                      # 2 righe del teen aggiornate
    assert [r[0] for r in teen] == ["18-24"]
    assert news is None                 # canale news → non stimato
    with e.begin() as c:
        n2 = backfill_estimated_age(c)  # idempotente (ricalcolo deterministico)
    assert n2 == 2
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && .venv/bin/python -m pytest tests/test_dedup_backfill.py::test_backfill_estimated_age_per_author_social_only -q`
Expected: FAIL con `ImportError: cannot import name 'backfill_estimated_age'`.

- [ ] **Step 3: Implement `backfill_estimated_age`**

In `app/migrations_support.py` (dopo `backfill_dup_cluster_key`):

```python
def backfill_estimated_age(conn) -> int:
    """Popola estimated_age_band/age_confidence per gli autori sui canali social (per-autore,
    canale dominante + testo aggregato). Idempotente (ricalcolo deterministico). Ritorna righe aggiornate."""
    from app.metrics.age import SOCIAL_CHANNELS, estimate_age_for_author
    rows = conn.execute(text(
        "SELECT id, project_id, author_handle, channel, text FROM mentions "
        "WHERE author_handle IS NOT NULL AND LOWER(channel) IN :ch "
        "AND spam IS NOT TRUE AND is_duplicate IS NOT TRUE"
    ).bindparams(bindparam("ch", expanding=True)), {"ch": tuple(SOCIAL_CHANNELS)}).fetchall()
    by_author: dict[tuple, list] = {}
    for mid, pid, author, channel, txt in rows:
        by_author.setdefault((pid, author), []).append((mid, channel, txt))
    n = 0
    for _, arows in by_author.items():
        band, conf = estimate_age_for_author([(c, t) for _, c, t in arows])
        for mid, _, _ in arows:
            conn.execute(text("UPDATE mentions SET estimated_age_band=:b, age_confidence=:c WHERE id=:i"),
                         {"b": band, "c": conf, "i": mid})
            n += 1
    return n
```
Assicurarsi che `bindparam` sia importato in `migrations_support.py`: `from sqlalchemy import text, bindparam` (aggiungere `bindparam` se manca).

- [ ] **Step 4: Run test to verify it passes**

Run: `cd backend && .venv/bin/python -m pytest tests/test_dedup_backfill.py -q`
Expected: PASS.

- [ ] **Step 5: Create the migration**

Create `alembic/versions/n4d5e6f7a8b9_estimated_age.py`:

```python
"""estimated_age_band + age_confidence + backfill

Revision ID: n4d5e6f7a8b9
Revises: m3c4d5e6f7a8
Create Date: 2026-07-13

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "n4d5e6f7a8b9"
down_revision: Union[str, Sequence[str], None] = "m3c4d5e6f7a8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("mentions", sa.Column("estimated_age_band", sa.Text(), nullable=True))
    op.add_column("mentions", sa.Column("age_confidence", sa.Float(), nullable=True))
    from app.migrations_support import backfill_estimated_age
    backfill_estimated_age(op.get_bind())


def downgrade() -> None:
    op.drop_column("mentions", "age_confidence")
    op.drop_column("mentions", "estimated_age_band")
```

- [ ] **Step 6: Single head + full suite (SQLite)**

Run: `cd backend && .venv/bin/alembic heads` → singolo head `n4d5e6f7a8b9 (head)`.
Run: `cd backend && .venv/bin/python -m pytest -p no:cacheprovider 2>&1 | grep -iE "passed|failed" | tail -2` → 0 failed.

- [ ] **Step 7: Smoke Postgres (throwaway :5544)**

```bash
docker rm -f ri-citest-db 2>/dev/null; \
docker run -d --name ri-citest-db -e POSTGRES_PASSWORD=pg -e POSTGRES_USER=postgres \
  -e POSTGRES_DB=citest -p 5544:5432 postgres:16 >/dev/null
until docker exec ri-citest-db pg_isready -U postgres -d citest >/dev/null 2>&1; do sleep 1; done
cd backend && TEST_DATABASE_URL="postgresql+psycopg://postgres:pg@127.0.0.1:5544/citest" \
  .venv/bin/python -m pytest -p no:cacheprovider 2>&1 | grep -iE "passed|failed" | tail -2
docker exec ri-citest-db psql -U postgres -c "CREATE DATABASE mig" >/dev/null
DATABASE_URL="postgresql+psycopg://postgres:pg@127.0.0.1:5544/mig" .venv/bin/alembic upgrade head
docker rm -f ri-citest-db
```
Expected: suite verde su Postgres; `alembic upgrade head` → `n4d5e6f7a8b9`. NB `LOWER(channel) IN :ch` con `expanding=True` è Postgres-safe (verificare che il tuple non vuoto).

- [ ] **Step 8: Commit**

```bash
git add backend/app/migrations_support.py backend/alembic/versions/n4d5e6f7a8b9_estimated_age.py backend/tests/test_dedup_backfill.py
git commit -m "feat(age): migrazione estimated_age/age_confidence + backfill per-autore idempotente" \
  -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

### Task 5: Frontend — card trigger + pannello età

**Files:**
- Modify: `frontend/src/api.ts`
- Create: `frontend/src/components/AgeEstimateCard.tsx`
- Modify: `frontend/src/App.tsx` (monta la card in Dati)
- Modify: `frontend/src/components/dashboard/AudienceDetails.tsx` (CoveragePanel età)
- Test: `frontend/src/api.test.ts` (add)

**Interfaces:**
- Consumes: endpoint Task 3; `age_breakdown` nell'audience (Task 2).
- Produces: `AgeStatus` type, `startAgeEstimate`/`getAgeStatus`, `AgeEstimateCard`, CoveragePanel età.

- [ ] **Step 1: Write the failing api test**

Aggiungere in `frontend/src/api.test.ts` (mockando `apiFetch`/fetch come gli altri test):

```typescript
it("startAgeEstimate posts to age/estimate", async () => {
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify({ total: 3 }), { status: 202 }));
  const { startAgeEstimate } = await import("./api");
  const r = await startAgeEstimate(42);
  expect(r.total).toBe(3);
  expect(spy).toHaveBeenCalledWith(expect.stringContaining("/projects/42/age/estimate"), expect.objectContaining({ method: "POST" }));
  spy.mockRestore();
});
```
(Adeguare al modo con cui `api.test.ts` mocka già `fetch`/`apiFetch` per `startSentimentEnrich`.)

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend && npx vitest run src/api.test.ts` → FAIL (`startAgeEstimate` non esiste).

- [ ] **Step 3: Add api.ts types + functions + audience field**

In `frontend/src/api.ts`:
```typescript
export interface AgeStatus { status: "idle" | "running" | "done" | "error"; total: number; done: number; remaining: number; }

export async function getAgeStatus(projectId: number): Promise<AgeStatus> {
  const r = await apiFetch(`/projects/${projectId}/age/status`);
  if (!r.ok) throw new Error(`getAgeStatus failed: ${r.status}`);
  return r.json();
}

export async function startAgeEstimate(projectId: number): Promise<{ total: number }> {
  const r = await apiFetch(`/projects/${projectId}/age/estimate`, { method: "POST" });
  if (!r.ok) throw new Error(`startAgeEstimate failed: ${r.status}`);
  return r.json();
}
```
Nel type dell'audience (dove ci sono `country_breakdown`/`gender_breakdown`), aggiungere:
```typescript
  age_breakdown: CoverageBreakdown & { avg_confidence: number | null };
```

- [ ] **Step 4: Create `AgeEstimateCard.tsx` (mirror di SentimentEnrichCard)**

```tsx
import { useCallback, useEffect, useRef, useState } from "react";
import { getAgeStatus, startAgeEstimate, AgeStatus } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";

export function AgeEstimateCard({ projectId, reloadKey = 0 }: { projectId: number; reloadKey?: number }) {
  const [st, setSt] = useState<AgeStatus | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);

  const refresh = useCallback(() => {
    getAgeStatus(projectId).then((s) => { setSt(s); setErr(null); })
      .catch(() => setErr("Stato non disponibile"));
  }, [projectId]);

  useEffect(() => { refresh(); }, [refresh, reloadKey]);
  useEffect(() => {
    if (st?.status === "running" && !timer.current) timer.current = setInterval(refresh, 2000);
    if (st?.status !== "running" && timer.current) { clearInterval(timer.current); timer.current = null; }
    return () => { if (timer.current) { clearInterval(timer.current); timer.current = null; } };
  }, [st?.status, refresh]);

  const start = async () => {
    setErr(null);
    try { await startAgeEstimate(projectId); refresh(); }
    catch { setErr("Avvio non riuscito (job già in corso)"); }
  };

  if (!st) return err ? (
    <Card><CardHeader className="pb-2"><CardTitle className="text-sm font-medium">Stima età (cluster)</CardTitle></CardHeader>
      <CardContent className="space-y-2 text-sm"><div className="text-neg">{err}</div>
        <Button size="sm" variant="outline" onClick={refresh}>Riprova</Button></CardContent></Card>
  ) : null;

  const pct = st.total > 0 ? Math.round((st.done / st.total) * 100) : 0;
  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-sm font-medium">Stima età (cluster)</CardTitle></CardHeader>
      <CardContent className="space-y-2 text-sm">
        {st.status === "running" ? (
          <>
            <div>Stima in corso… {st.done}/{st.total} autori</div>
            <div className="h-2 w-full rounded bg-muted"><div className="h-2 rounded bg-primary" style={{ width: `${pct}%` }} /></div>
          </>
        ) : (
          <>
            {st.status === "error" && <div className="text-neg">Ultimo tentativo non riuscito — puoi riprovare.</div>}
            <div className="text-muted-foreground">
              {st.remaining > 0
                ? `${st.remaining.toLocaleString("it-IT")} autori social senza stima età`
                : "Stima età calcolata per gli autori social"}
            </div>
            {st.remaining > 0 && (
              <Button size="sm" onClick={start}>Stima età autori ({st.remaining.toLocaleString("it-IT")})</Button>
            )}
            <div className="text-xs text-muted-foreground">Stima statistica di cluster (canale + linguaggio), non un dato certo del singolo.</div>
          </>
        )}
        {err && <div className="text-neg">{err}</div>}
      </CardContent>
    </Card>
  );
}
```

- [ ] **Step 5: Mount the card in Dati (`App.tsx`)**

Accanto a `<SentimentEnrichCard projectId={projectId} reloadKey={reloadKey} />` (App.tsx:115):
```tsx
import { AgeEstimateCard } from "@/components/AgeEstimateCard";
...
                <AgeEstimateCard projectId={projectId} reloadKey={reloadKey} />
```

- [ ] **Step 6: Mount the CoveragePanel età in `AudienceDetails.tsx`**

Accanto alla CoveragePanel Genere (dopo `breakdown={data.gender_breakdown} />`):
```tsx
        <CoveragePanel title="Fascia d'età · stima di cluster"
          hint={`Stima statistica basata su canale e linguaggio — non un dato certo del singolo${
            data.age_breakdown.avg_confidence != null ? ` · confidenza media ${Math.round(data.age_breakdown.avg_confidence * 100)}%` : ""}`}
          breakdown={data.age_breakdown} />
```

- [ ] **Step 7: Run api test + build**

Run: `cd frontend && npx vitest run src/api.test.ts` → PASS.
Run: `cd frontend && npm run build` → build pulita (nessun errore TS).

- [ ] **Step 8: Commit**

```bash
git add frontend/src/api.ts frontend/src/api.test.ts frontend/src/components/AgeEstimateCard.tsx frontend/src/App.tsx frontend/src/components/dashboard/AudienceDetails.tsx
git commit -m "feat(age): card trigger stima età in Dati + pannello Fascia d'età (CoveragePanel) con copy etico" \
  -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Note per l'esecuzione

- **Smoke Postgres obbligatorio** (Task 4): la colonna + `LOWER(channel) IN (expanding)` vanno provati su Postgres (SQLite lassista). Pre-merge, mai il DB reale.
- **Frontend**: nessun component-test (no jsdom) — solo `api.test.ts` + `npm run build`.
- **Ordine job invariato**: il job età fa clear cache + `rebuild_metrics_daily(force=True)` a fine (come sentiment) perché l'UPDATE è count-invariante.
- **Deploy**: la migrazione fa il backfill al 1° avvio (SOLO sottoinsieme social → veloce anche su 77k). Verifica live: bottone "Stima età autori" su un progetto social (es. 85/87) → banda coerente; pannello mostrato solo se copertura ≥15%.
