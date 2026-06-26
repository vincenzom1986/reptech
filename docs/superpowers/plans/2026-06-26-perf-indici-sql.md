# Perf `/analytics/indices` lato SQL + stato caricamento — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ottimizzare `GET /analytics/indices` lato SQL (12s → ~2s su 57k, output identico) e correggere lo stato di caricamento delle card indice in Dashboard.

**Architecture:** Nuovo modulo `app/metrics/sql_indices.py` con query GROUP BY (componenti visibilità giornalieri + impatto reputazionale pesato in SQL) che producono lo stesso dict dell'endpoint attuale; le funzioni pure (`daily_visibility_components`/`visibility_index`/`reputational_impact_index`) restano intatte come oracolo dei test (e ancora usate da export/digest). Frontend: tre stati (caricamento/insufficiente/ok).

**Tech Stack:** FastAPI, SQLAlchemy 2.0 Core (`select`/`func`/`case`/`func.ln`), Postgres/SQLite, React+TS+Recharts, pytest/vitest.

## Global Constraints

- Backend test: `cd backend && .venv/bin/python -m pytest` (bare `python` NON in PATH). Frontend: `cd frontend && npx vitest run`; build `npm run build` (tsc strict + vite, pulita).
- **Output JSON di `/analytics/indices` IDENTICO** all'attuale: `{visibility:{value,series,weights,basis,delta}, reputational_impact:{value,series,coverage,fallbacks,delta}, insufficient_data}`.
- Principio (#4): **SQL aggrega grezzo; Python formatta identico** — `round()` finali in Python (così differenze di ultima cifra di `ln` tra Postgres/SQLite non divergono). In SQL solo count/sum/CASE/`ln`/group-by + confronti.
- **`ln` = log naturale** (come `log1p` del codice puro), NON `log` (base-10 in SQLite/PG). Usare `func.ln(1 + coalesce(author_followers, 0))`.
- Giorno UTC via `_utc_day_expr(db)` (esistente in `sql_summary.py`, dialect-aware). Filtro via `_summary_where(...)` (esistente).
- **Funzioni pure NON modificate** (oracolo + usate da `pptx.py`/`digest`). `sql_indices` è additivo; unico cambio endpoint = la chiamata.
- Empty (0 righe nella finestra) → stesso dict vuoto di oggi (reputational `fallbacks=[]`, coverage 0.0, delta None, insufficient_data True). "Righe presenti ma nessuna con sentiment" → reputational `fallbacks=["nessuna mention con sentiment"]` (come `reputational_impact_index`).
- Parità testata SQLite (unit, campo-per-campo + intero dict) + Postgres reale (e2e) + tempo prima/dopo.
- Conventional Commits + trailer `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

---

### Task 1: Modulo `sql_indices` + componenti visibilità

**Files:**
- Create: `backend/app/metrics/sql_indices.py`
- Test: `backend/tests/test_sql_indices.py`

**Interfaces:**
- Consumes: `app.metrics.sql_summary._summary_where`, `_utc_day_expr`; `app.models.Mention`; SQLAlchemy `select/func`.
- Produces: `visibility_components(db, conds) -> list[dict]` (chiavi `date/reach/volume/audience/amplification`), identico a `daily_visibility_components`.

- [ ] **Step 1: Write the failing test**

`backend/tests/test_sql_indices.py`:
```python
from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.models import Mention, Project
from app.metrics.aggregate import daily_visibility_components
from app.metrics.sql_summary import _summary_where
from app.metrics.sql_indices import visibility_components


def _seed(db_engine):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P"); s.add(p); s.flush()
        s.add_all([
            Mention(project_id=p.id, channel="x", sentiment=1.0, reach=100, author_followers=50, shares=4,
                    published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)),
            Mention(project_id=p.id, channel="x", sentiment=-1.0, reach=50, author_followers=0, shares=0,
                    published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)),
            Mention(project_id=p.id, channel="x", sentiment=0.0, reach=None, engagement=7.0, author_followers=None, shares=2,
                    published_at=datetime(2026, 5, 2, tzinfo=timezone.utc)),
            Mention(project_id=p.id, channel="x", sentiment=None, reach=10, author_followers=10,
                    published_at=datetime(2026, 5, 3, tzinfo=timezone.utc)),
        ])
        s.commit(); return p.id


def _session(db_engine):
    return sessionmaker(bind=db_engine)()


def test_visibility_components_parity(db_engine):
    pid = _seed(db_engine)
    db = _session(db_engine)
    from app.api.analytics import _fetch_rows
    rows = _fetch_rows(db, pid, None, None, None)
    oracle = daily_visibility_components(rows)
    got = visibility_components(db, _summary_where(pid, None, None, None))
    assert got == oracle
    db.close()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && .venv/bin/python -m pytest tests/test_sql_indices.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.metrics.sql_indices'`.

- [ ] **Step 3: Implement `visibility_components`**

`backend/app/metrics/sql_indices.py`:
```python
from __future__ import annotations

from datetime import date, datetime, time, timezone

from sqlalchemy import and_, case, func, select
from sqlalchemy.orm import Session

from app.metrics.sql_summary import _summary_where, _utc_day_expr
from app.models import Mention


def visibility_components(db: Session, conds: list) -> list[dict]:
    day = _utc_day_expr(db)
    rows = db.execute(
        select(
            day.label("day"),
            func.coalesce(func.sum(func.coalesce(Mention.reach, 0)), 0).label("reach"),
            func.count().label("vol"),
            func.coalesce(func.sum(func.coalesce(Mention.author_followers, 0)), 0).label("aud"),
            func.coalesce(func.sum(func.coalesce(Mention.shares, 0)), 0).label("amp"),
        ).where(*conds, Mention.published_at.isnot(None)).group_by(day)
    ).all()
    return sorted(
        ({"date": r.day, "reach": float(r.reach), "volume": int(r.vol),
          "audience": float(r.aud), "amplification": float(r.amp)} for r in rows),
        key=lambda d: d["date"],
    )
```
NB: `daily_visibility_components` (oracolo) usa `_num` (None→0.0) e include solo righe con un giorno (`published_at` non-null), ordinate per giorno; i tipi sono `reach`/`audience`/`amplification` float, `volume` int — qui combaciano.

- [ ] **Step 4: Run test to verify it passes**

Run: `cd backend && .venv/bin/python -m pytest tests/test_sql_indices.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/metrics/sql_indices.py backend/tests/test_sql_indices.py
git commit -m "feat(perf): sql_indices — componenti visibilità via SQL (parità)"
```

---

### Task 2: Impatto reputazionale in SQL

**Files:**
- Modify: `backend/app/metrics/sql_indices.py`
- Test: `backend/tests/test_sql_indices.py`

**Interfaces:**
- Consumes: `_summary_where`/`_utc_day_expr`; `Mention`.
- Produces: `reputational(db, conds, config) -> dict` (chiavi `value/series/coverage/fallbacks`), identico a `reputational_impact_index`.

- [ ] **Step 1: Write the failing test**

Appendi a `backend/tests/test_sql_indices.py`:
```python
def _rep_oracle(db, pid, frm, to, ch, config):
    from app.api.analytics import _fetch_rows
    from app.metrics.indices import reputational_impact_index
    return reputational_impact_index(_fetch_rows(db, pid, frm, to, ch), config)


def test_reputational_parity_default(db_engine):
    pid = _seed(db_engine)
    db = _session(db_engine)
    from app.metrics.indices import DEFAULT_INDEX_CONFIG
    from app.metrics.sql_indices import reputational
    conds = _summary_where(pid, None, None, None)
    assert reputational(db, conds, DEFAULT_INDEX_CONFIG) == _rep_oracle(db, pid, None, None, None, DEFAULT_INDEX_CONFIG)
    db.close()


def test_reputational_parity_no_authority_no_engagement(db_engine):
    pid = _seed(db_engine)
    db = _session(db_engine)
    from app.metrics.sql_indices import reputational
    cfg = {"use_engagement_fallback": False, "authority_weighting": False}
    conds = _summary_where(pid, None, None, None)
    assert reputational(db, conds, cfg) == _rep_oracle(db, pid, None, None, None, cfg)
    db.close()


def test_reputational_no_sentiment_rows(db_engine):
    from sqlalchemy.orm import sessionmaker
    from app.models import Mention, Project
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="NS"); s.add(p); s.flush()
        s.add(Mention(project_id=p.id, channel="x", sentiment=None, reach=10,
                      published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)))
        s.commit(); pid = p.id
    from app.metrics.indices import DEFAULT_INDEX_CONFIG
    from app.metrics.sql_indices import reputational
    db = _session(db_engine)
    got = reputational(db, _summary_where(pid, None, None, None), DEFAULT_INDEX_CONFIG)
    assert got == _rep_oracle(db, pid, None, None, None, DEFAULT_INDEX_CONFIG)
    assert got["fallbacks"] == ["nessuna mention con sentiment"]
    db.close()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && .venv/bin/python -m pytest tests/test_sql_indices.py::test_reputational_parity_default -v`
Expected: FAIL — `ImportError: cannot import name 'reputational'`.

- [ ] **Step 3: Implement `reputational`**

Aggiungi in fondo a `backend/app/metrics/sql_indices.py`:
```python
def reputational(db: Session, conds: list, config: dict) -> dict:
    use_engagement = config.get("use_engagement_fallback", True)
    authority_on = config.get("authority_weighting", True)

    total = db.execute(select(func.count()).where(*conds)).scalar_one()
    sent_conds = [*conds, Mention.sentiment.isnot(None)]
    n_sent = db.execute(select(func.count()).where(*sent_conds)).scalar_one()
    coverage = round(n_sent / total, 4) if total else 0.0
    if n_sent == 0:
        return {"value": 0.0, "series": [], "coverage": coverage,
                "fallbacks": ["nessuna mention con sentiment"]}

    # max_log_follower = MAX(ln(1+follower)) sulle righe con sentiment
    max_logf = db.execute(
        select(func.max(func.ln(1 + func.coalesce(Mention.author_followers, 0)))).where(*sent_conds)
    ).scalar() or 0.0

    # base = reach → (engagement se abilitato) → 1.0   (espressioni costruite secondo i flag, noti a build-time)
    if use_engagement:
        base = case((Mention.reach.isnot(None), Mention.reach),
                    (Mention.engagement.isnot(None), Mention.engagement), else_=1.0)
    else:
        base = case((Mention.reach.isnot(None), Mention.reach), else_=1.0)

    if authority_on and max_logf > 0:
        auth_raw = 0.5 + func.ln(1 + func.coalesce(Mention.author_followers, 0)) / max_logf
        authority = case((auth_raw < 0.5, 0.5), (auth_raw > 1.5, 1.5), else_=auth_raw)
    else:
        authority = 1.0

    weight = base * authority
    day = _utc_day_expr(db)

    agg = db.execute(
        select(func.sum(Mention.sentiment * weight).label("num"), func.sum(weight).label("den"))
        .where(*sent_conds)
    ).one()

    perday = db.execute(
        select(day.label("day"),
               func.sum(Mention.sentiment * weight).label("n"),
               func.sum(weight).label("d"))
        .where(*sent_conds, Mention.published_at.isnot(None)).group_by(day)
    ).all()

    # engagement-fallback count: righe con sentiment, reach NULL, engagement non-NULL — solo se use_engagement
    eng_fb = 0
    if use_engagement:
        eng_fb = db.execute(
            select(func.count()).where(*sent_conds, Mention.reach.is_(None), Mention.engagement.isnot(None))
        ).scalar_one()

    num = float(agg.num or 0.0)
    den = float(agg.den or 0.0)
    value = round(100.0 * num / den, 2) if den else 0.0
    series = [
        {"date": r.day, "value": round(100.0 * float(r.n) / float(r.d), 2) if r.d else 0.0}
        for r in sorted(perday, key=lambda x: x.day)
    ]
    fallbacks: list[str] = []
    if eng_fb:
        fallbacks.append(f"engagement usato come peso per {eng_fb} mention senza reach")
    if authority_on and max_logf <= 0:
        fallbacks.append("authority neutra: nessun dato follower")
    return {"value": value, "series": series, "coverage": coverage, "fallbacks": fallbacks}
```
NB parità: `base`/authority/`weight`/`num`/`den`/serie replicano `reputational_impact_index` (`app/metrics/indices.py`); il conteggio `eng_fb` (engagement-fallback) conta le righe con `reach IS NULL AND engagement IS NOT NULL` **solo se `use_engagement`** (altrimenti 0, come la pura che incrementa `engagement_fallbacks` solo nel ramo `use_engagement`). I `round` sono in Python.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && .venv/bin/python -m pytest tests/test_sql_indices.py -v`
Expected: PASS (componenti + 3 reputazionali).

- [ ] **Step 5: Commit**

```bash
git add backend/app/metrics/sql_indices.py backend/tests/test_sql_indices.py
git commit -m "feat(perf): impatto reputazionale via SQL (peso/authority/ln, parità)"
```

---

### Task 3: Assembla `sql_indices` + delta + collega l'endpoint

**Files:**
- Modify: `backend/app/metrics/sql_indices.py`, `backend/app/api/analytics.py`
- Test: `backend/tests/test_sql_indices.py`

**Interfaces:**
- Consumes: `visibility_components`/`reputational` (Task 1-2); `app.metrics.indices.visibility_index`; `app.metrics.insights.previous_window`.
- Produces: `sql_indices(db, project_id, frm, to, channel, config) -> dict` (stesso dict dell'endpoint attuale); `analytics_indices` lo usa.

- [ ] **Step 1: Write the failing test (parità sull'INTERO dict)**

Appendi a `backend/tests/test_sql_indices.py`:
```python
def _full_oracle(db, pid, frm, to, ch, config):
    # replica esatta del corpo attuale di analytics_indices
    from app.api.analytics import _fetch_rows
    from app.metrics.aggregate import daily_visibility_components
    from app.metrics.indices import visibility_index, reputational_impact_index
    from app.metrics.insights import previous_window
    rows = _fetch_rows(db, pid, frm, to, ch)
    if not rows:
        return {
            "visibility": {"value": 0.0, "series": [], "weights": config["visibility_weights"],
                           "basis": "min-max giornaliero nel periodo", "delta": None},
            "reputational_impact": {"value": 0.0, "series": [], "coverage": 0.0, "fallbacks": [], "delta": None},
            "insufficient_data": True,
        }
    components = daily_visibility_components(rows)
    vis = visibility_index(components, config["visibility_weights"])
    vis["weights"] = config["visibility_weights"]; vis["basis"] = "min-max giornaliero nel periodo"
    rep = reputational_impact_index(rows, config)
    vis_delta = rep_delta = None
    days = [r["published_at"][:10] for r in rows if r.get("published_at")]
    eff_start = frm or (min(days) if days else None)
    eff_end = to or (max(days) if days else None)
    if eff_start and eff_end:
        pf, pt = previous_window(eff_start, eff_end)
        prev = _fetch_rows(db, pid, pf, pt, ch)
        if prev:
            pc = daily_visibility_components(prev)
            if pc:
                vis_delta = round(vis["value"] - visibility_index(pc, config["visibility_weights"])["value"], 1)
            rep_delta = round(rep["value"] - reputational_impact_index(prev, config)["value"], 1)
    vis["delta"] = vis_delta; rep["delta"] = rep_delta
    return {"visibility": vis, "reputational_impact": rep, "insufficient_data": len(components) < 2}


def test_sql_indices_full_parity(db_engine):
    from app.metrics.indices import DEFAULT_INDEX_CONFIG as C
    from app.metrics.sql_indices import sql_indices
    # dataset con finestra precedente per esercitare i delta
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="D"); s.add(p); s.flush()
        for d in (29, 30):  # finestra precedente
            s.add(Mention(project_id=p.id, channel="x", sentiment=-1.0, reach=10, author_followers=5,
                          published_at=datetime(2026, 4, d, tzinfo=timezone.utc)))
        for d in (1, 2, 3):  # finestra corrente
            s.add(Mention(project_id=p.id, channel="x", sentiment=1.0, reach=20, author_followers=8, shares=1,
                          published_at=datetime(2026, 5, d, tzinfo=timezone.utc)))
        s.commit(); pid = p.id
    db = _session(db_engine)
    for frm, to, ch in [(None, None, None), ("2026-05-01", "2026-05-03", None), ("2026-05-01", "2026-05-03", "x"),
                        ("2030-01-01", "2030-01-02", None)]:
        assert sql_indices(db, pid, frm, to, ch, C) == _full_oracle(db, pid, frm, to, ch, C)
    db.close()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && .venv/bin/python -m pytest tests/test_sql_indices.py::test_sql_indices_full_parity -v`
Expected: FAIL — `ImportError: cannot import name 'sql_indices'`.

- [ ] **Step 3: Implement `sql_indices`**

Aggiungi in cima a `sql_indices.py` gli import:
```python
from app.metrics.indices import visibility_index
from app.metrics.insights import previous_window
```
e in fondo:
```python
_EMPTY_REP = {"value": 0.0, "series": [], "coverage": 0.0, "fallbacks": [], "delta": None}


def sql_indices(db: Session, project_id: int, frm: str | None, to: str | None,
                channel: str | None, config: dict) -> dict:
    weights = config["visibility_weights"]
    conds = _summary_where(project_id, frm, to, channel)
    total = db.execute(select(func.count()).where(*conds)).scalar_one()
    if total == 0:
        return {
            "visibility": {"value": 0.0, "series": [], "weights": weights,
                           "basis": "min-max giornaliero nel periodo", "delta": None},
            "reputational_impact": dict(_EMPTY_REP),
            "insufficient_data": True,
        }
    components = visibility_components(db, conds)
    vis = visibility_index(components, weights)
    vis["weights"] = weights
    vis["basis"] = "min-max giornaliero nel periodo"
    rep = reputational(db, conds, config)

    vis_delta = rep_delta = None
    eff_start = frm or (components[0]["date"] if components else None)
    eff_end = to or (components[-1]["date"] if components else None)
    if eff_start and eff_end:
        pf, pt = previous_window(eff_start, eff_end)
        prev_conds = _summary_where(project_id, pf, pt, channel)
        if db.execute(select(func.count()).where(*prev_conds)).scalar_one() > 0:
            prev_comps = visibility_components(db, prev_conds)
            if prev_comps:
                vis_delta = round(vis["value"] - visibility_index(prev_comps, weights)["value"], 1)
            rep_delta = round(rep["value"] - reputational(db, prev_conds, config)["value"], 1)
    vis["delta"] = vis_delta
    rep["delta"] = rep_delta
    return {"visibility": vis, "reputational_impact": rep, "insufficient_data": len(components) < 2}
```
NB: `eff_start/eff_end` da `components` (giorni con righe, ordinati) = `min/max` dei giorni delle righe come nella pura; il guard `prev count > 0` replica `if prev_rows:`.

- [ ] **Step 4: Collega l'endpoint**

In `backend/app/api/analytics.py`, importa in cima:
```python
from app.metrics.sql_indices import sql_indices
```
e sostituisci il corpo di `analytics_indices` (da `rows = _fetch_rows(...)` fino al `return`) con:
```python
    _require_project(db, project_id)
    config = _get_or_seed_config(db, project_id).config
    return sql_indices(db, project_id, frm, to, channel, config)
```
(Mantieni la firma/decoratore. Rimuovi dagli import di `analytics.py` SOLO i nomi che non sono più usati da NESSUN endpoint del file — verifica con `grep` per `daily_visibility_components`/`visibility_index`/`reputational_impact_index`/`previous_window`: se restano usati altrove lasciali; in caso di dubbio lasciali.)

- [ ] **Step 5: Run tests (parità + endpoint esistenti)**

Run: `cd backend && .venv/bin/python -m pytest tests/test_sql_indices.py tests/test_analytics_indices_api.py -v`
Expected: PASS (parità intera + i 5 test endpoint esistenti, che ora passano via SQL → non-regressione).

- [ ] **Step 6: Run the full backend suite**

Run: `cd backend && .venv/bin/python -m pytest -q`
Expected: tutto verde.

- [ ] **Step 7: Commit**

```bash
git add backend/app/metrics/sql_indices.py backend/app/api/analytics.py backend/tests/test_sql_indices.py
git commit -m "feat(perf): /analytics/indices usa sql_indices (GROUP BY) — output identico"
```

---

### Task 4: Frontend — stato caricamento indici

**Files:**
- Modify: `frontend/src/components/dashboard/Dashboard.tsx`

**Interfaces:**
- Consumes: `indices` (stato `IndicesResult | null`); `Skeleton` (`components/ui/skeleton`).
- Produces: tre stati di rendering per il blocco indici.

- [ ] **Step 1: Distingui caricamento / insufficiente / ok**

In `frontend/src/components/dashboard/Dashboard.tsx`, il blocco indici oggi è:
```tsx
        {indices && !indices.insufficient_data ? (
          <>
            <IndexCard ... />
            <IndexCard ... />
          </>
        ) : (
          <Card className="md:col-span-2"><CardContent ...>Indici: dati insufficienti (serve più di un giorno di dati).</CardContent></Card>
        )}
```
Sostituiscilo (mantenendo identiche le due `IndexCard` esistenti) con tre rami:
```tsx
        {indices === null ? (
          <>
            <Skeleton className="h-44 rounded-xl" />
            <Skeleton className="h-44 rounded-xl" />
          </>
        ) : !indices.insufficient_data ? (
          <>
            <IndexCard title="Indice di Visibilità" value={indices.visibility.value}
              series={indices.visibility.series} subtitle="0–100 · relativo nel periodo"
              delta={indices.visibility.delta} />
            <IndexCard title="Impatto Reputazionale" value={indices.reputational_impact.value}
              series={indices.reputational_impact.series}
              subtitle={`copertura sentiment ${(indices.reputational_impact.coverage * 100).toFixed(0)}%`}
              footnotes={indices.reputational_impact.fallbacks}
              delta={indices.reputational_impact.delta} />
          </>
        ) : (
          <Card className="md:col-span-2"><CardContent className="p-8 text-center text-sm text-muted-foreground">Indici: dati insufficienti (serve più di un giorno di dati).</CardContent></Card>
        )}
```
(`Skeleton` è già importato in `Dashboard.tsx`. Il contenitore resta `<div className="grid gap-4 md:grid-cols-2">`, così i due skeleton riempiono le due colonne.)

- [ ] **Step 2: Build**

Run: `cd frontend && npx vitest run && npm run build`
Expected: vitest verde (i 38 esistenti); build pulita. (Modifica di markup condizionale: l'aspetto si verifica nell'e2e.)

- [ ] **Step 3: Commit**

```bash
git add frontend/src/components/dashboard/Dashboard.tsx
git commit -m "fix(ux): stato di caricamento degli indici (skeleton, non 'dati insufficienti')"
```

---

### Task 5 (verifica): full-suite + build

**Files:** nessuno.

- [ ] **Step 1: Backend** — Run: `cd backend && .venv/bin/python -m pytest -q` → all green.
- [ ] **Step 2: Frontend** — Run: `cd frontend && npm test && npm run build` → all pass; build pulita.

---

### Task 6 (verifica e2e, manuale)

**Files:** nessuno.

- [ ] **Step 1:** Ricostruisci il backend di verifica col codice nuovo (porte alt 8002/5434 se 8001/5433 occupate); riavvia il dev frontend se serve.
- [ ] **Step 2: Parità su Postgres reale** — su project 9 ("Sanremo_Test", 57k): in una shell Python nel container, costruisci l'oracolo `_full_oracle`-equivalente (via `_fetch_rows` + funzioni pure) e confrontalo con `sql_indices(db, 9, None, None, None, config)` → **uguali** (cattura divergenze dialetto/`ln`).
- [ ] **Step 3: Tempo** — `time curl -s -o /dev/null -w "%{http_code} %{time_total}s\n" "http://localhost:8002/projects/9/analytics/indices"` → 200, atteso **da ~12s a ~2s**. Registra il numero.
- [ ] **Step 4: Browser** — apri la Dashboard: gli indici mostrano lo **skeleton** mentre caricano (non più "dati insufficienti"), poi le due card (Visibilità/Impatto con i marker max/min). Screenshot.

---

## Self-Review (compilata)

**Spec coverage:**
- §3 query 1 componenti visibilità → Task 1; query 2 reputazionale (peso/authority/`ln`/coverage/fallbacks) → Task 2; assemble + delta + endpoint → Task 3. ✓
- §4 stato caricamento (3 rami: skeleton/insufficiente/ok) → Task 4. ✓
- §5 test: parità SQLite unit (T1-3) + e2e Postgres + tempo (T6); frontend build + e2e. ✓
- §2 principio round-in-Python; §ln naturale (non log10) → nel codice di T2. ✓
- Empty vs no-sentiment distinti → Task 3 (`total==0` → `_EMPTY_REP`) + Task 2 (`n_sent==0` → "nessuna mention"). ✓

**Placeholder scan:** nessun TBD/TODO; codice completo in ogni step.

**Type consistency:** `visibility_components(db, conds)` (T1) e `reputational(db, conds, config)` (T2) assemblati da `sql_indices(db, project_id, frm, to, channel, config)` (T3); `_summary_where`/`_utc_day_expr` da `sql_summary`; `visibility_index`/`previous_window` importati in T3; chiavi prodotte = output endpoint attuale (oracolo `_full_oracle`). ✓

**Nota `eng_fb` (T2):** il conteggio engagement-fallback è una `select(count())` mirata, eseguita solo se `use_engagement` (altrimenti `eng_fb=0` in Python) → combacia con la pura (che incrementa `engagement_fallbacks` solo nel ramo `use_engagement`).

**Nota import `and_`:** in `sql_indices.py` l'import `from sqlalchemy import and_, case, func, select` include `and_` anche se dopo la semplificazione `eng_fb` non è più strettamente necessario — l'implementatore rimuova `and_` dall'import se non usato, per non lasciare un import morto (tsc/ruff lo segnalerebbe).
```
