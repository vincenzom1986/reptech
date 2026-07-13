# Stima età — Fase 2 (affinamento LLM top-N) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Un LLM affina la stima età dei top-N autori social per interazioni, sovrascrivendo l'euristica (Fase 1) con `age_source='llm'`; opt-in, bounded, con guardia che impedisce all'euristica di ri-sovrascrivere le righe già affinate.

**Architecture:** Colonna `age_source` distingue heuristic/llm. `AgeEstimator` LLM (Protocol/LiteLLM/Fake/DI, mirror `sentiment.py`) stima per-autore da profilo (testo+canale). Job funnel (`age_llm.py`, mirror job sentiment LLM) seleziona i top-N autori per `SUM(_INTERACTIONS)`, li manda all'LLM a batch, sovrascrive tutte le loro righe social. Il job euristico Fase 1 esclude gli autori con righe `'llm'`. Il pannello mostra `llm_count`.

**Tech Stack:** FastAPI + SQLAlchemy 2.0 + Alembic + LiteLLM, React+TS, pytest + vitest.

## Global Constraints

- **Per-autore** (come Fase 1): 1 stima per autore, tutte le sue righe social ereditano `(band, conf, source)`.
- **Funnel = top-N per interazioni** (`_INTERACTIONS` ibrido di `sql_summary.py`), `age_source ≠ 'llm'`, N default 200 override `?top_n=`.
- **LLM indipendente**: profilo = testo aggregato (cap 600) + canale; NON riceve il prior euristico.
- **Costo/errori**: batch `_BATCH=10` autori/chiamata; **pre-flight `resolve_default_model`→409** se org senza chiave; batch fallito → `failed`, continua (paging `offset(failed)`); DI Fake nei test (no LLM reale).
- **Guardia autore**: il job euristico Fase 1 esclude gli autori con QUALSIASI riga `age_source='llm'` (subquery `NOT IN`, con `author_handle IS NOT NULL` nella subquery per evitare il trap NOT-IN-NULL). Trade-off accettato: nuovi post di un autore già-`'llm'` restano NULL finché non si ri-affina.
- **age_source** labeling: Fase 1 (job + backfill) scrive `'heuristic'`; Fase 2 scrive `'llm'`. Colonna additiva, NON in FIELD_TYPES/export.
- **Parità** `age_breakdown` pura==SQL (incluso `llm_count`).
- **Etica**: cluster + confidenza + gate 15% invariati; `llm_count` = trasparenza AI.
- **Migrazione**: `down_revision = "n4d5e6f7a8b9"`.
- **Commit trailer (due `-m`):** `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

## File Structure

- `app/models/mention.py` — colonna `age_source`.
- `alembic/versions/o5e6f7a8b9c0_age_source.py` — migrazione + label 'heuristic' esistenti.
- `app/api/age.py` — Fase 1 job: `age_source='heuristic'` + guardia autore.
- `app/migrations_support.py` — `backfill_estimated_age` setta `age_source='heuristic'`.
- `app/metrics/insights.py` + `sql_summary.py` — `llm_count` in age_breakdown.
- `app/ai/age_estimator.py` — estimator LLM (nuovo).
- `app/api/age_llm.py` — funnel job + endpoint (nuovo); router in `main.py`.
- `frontend/src/api.ts` — `AgeRefineStatus` + funcs + `llm_count` nel type.
- `frontend/src/components/AgeRefineCard.tsx` — trigger (nuovo); mount in `App.tsx`.
- `frontend/src/components/dashboard/AudienceDetails.tsx` — hint "· N validati con AI".
- test backend/frontend + conftest reset.

---

### Task 1: Colonna `age_source` + migrazione + labeling Fase 1 + guardia autore

**Files:**
- Modify: `app/models/mention.py`, `app/api/age.py`, `app/migrations_support.py`
- Create: `alembic/versions/o5e6f7a8b9c0_age_source.py`
- Test: `backend/tests/test_age_source.py` (create)

**Interfaces:**
- Produces: `Mention.age_source: Mapped[str|None]`; Fase 1 job/backfill scrivono `'heuristic'`; job euristico esclude autori con riga `'llm'`.

- [ ] **Step 1: Add the model column**

In `app/models/mention.py`, dopo `age_confidence`:
```python
    # 'heuristic' (Fase 1) | 'llm' (Fase 2 affinato dall'AI) | None. Il funnel LLM salta i 'llm';
    # il job euristico non tocca gli autori con righe 'llm'. Derivata, NON in FIELD_TYPES.
    age_source: Mapped[str | None] = mapped_column(Text, default=None)
```

- [ ] **Step 2: Write the failing test**

```python
# backend/tests/test_age_source.py
from sqlalchemy.orm import sessionmaker
from app.models import Mention, Project
from app.api import age as age_api


def _p(db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="P", org_id=db_org_id); s.add(p); s.flush(); return p.id


def test_heuristic_job_sets_source_heuristic(client, db_engine, db_org_id, monkeypatch):
    pid = _p(db_engine, db_org_id)
    S = sessionmaker(bind=db_engine)
    with S() as s:
        s.add(Mention(project_id=pid, author_handle="@a", channel="TikTok", text="raga maturità"))
        s.commit()
    monkeypatch.setattr(age_api, "_spawn", lambda t: t())
    monkeypatch.setattr(age_api, "_SESSION_FACTORY", sessionmaker(bind=db_engine))
    client.post(f"/projects/{pid}/age/estimate")
    with S() as s:
        m = s.query(Mention).filter(Mention.author_handle == "@a").first()
        assert m.estimated_age_band == "18-24" and m.age_source == "heuristic"


def test_heuristic_job_skips_llm_authors(client, db_engine, db_org_id, monkeypatch):
    pid = _p(db_engine, db_org_id)
    S = sessionmaker(bind=db_engine)
    with S() as s:
        # autore già affinato dall'AI: 1 riga 'llm' (band 25-34) + 1 riga nuova NULL
        s.add(Mention(project_id=pid, author_handle="@ai", channel="Instagram", text="post vecchio",
                      estimated_age_band="25-34", age_confidence=0.8, age_source="llm"))
        s.add(Mention(project_id=pid, author_handle="@ai", channel="TikTok", text="raga",
                      estimated_age_band=None))
        s.commit()
    monkeypatch.setattr(age_api, "_spawn", lambda t: t())
    monkeypatch.setattr(age_api, "_SESSION_FACTORY", sessionmaker(bind=db_engine))
    client.post(f"/projects/{pid}/age/estimate")
    with S() as s:
        bands = {(m.estimated_age_band, m.age_source) for m in
                 s.query(Mention).filter(Mention.author_handle == "@ai").all()}
    # la riga 'llm' NON è sovrascritta; l'autore è saltato → la riga NULL resta NULL
    assert ("25-34", "llm") in bands
    assert all(src != "heuristic" for _, src in bands)
```

- [ ] **Step 3: Run test to verify it fails**

Run: `cd backend && .venv/bin/python -m pytest tests/test_age_source.py -q`
Expected: FAIL (`age_source` non esiste / job non lo setta / non salta gli 'llm').

- [ ] **Step 4: Fase 1 job — set 'heuristic' + guardia autore**

In `app/api/age.py`: aggiungere `select` all'import sqlalchemy:
```python
from sqlalchemy import func, select
```
Sostituire `_target_filter` con (aggiunge l'esclusione autori-`'llm'`):
```python
def _target_filter(q, project_id: int):
    llm_authors = select(Mention.author_handle).where(
        Mention.project_id == project_id,
        Mention.age_source == "llm",
        Mention.author_handle.isnot(None))
    return q.filter(Mention.project_id == project_id,
                    Mention.author_handle.isnot(None),
                    Mention.estimated_age_band.is_(None),
                    func.lower(Mention.channel).in_(SOCIAL_CHANNELS),
                    Mention.spam.isnot(True),
                    Mention.is_duplicate.isnot(True),
                    Mention.author_handle.notin_(llm_authors))
```
Nel `_run_job`, la UPDATE aggiunge `age_source`:
```python
                db.query(Mention).filter(Mention.id.in_(ids[i:i + _UPDATE_CHUNK])).update(
                    {"estimated_age_band": band, "age_confidence": conf,
                     "age_source": "heuristic"}, synchronize_session=False)
```

- [ ] **Step 5: Backfill — set 'heuristic'**

In `app/migrations_support.py::backfill_estimated_age`, la UPDATE:
```python
            conn.execute(text("UPDATE mentions SET estimated_age_band=:b, age_confidence=:c, "
                              "age_source=:s WHERE id=:i"),
                         {"b": band, "c": conf, "s": "heuristic" if band is not None else None, "i": mid})
```

- [ ] **Step 6: Create the migration**

Create `alembic/versions/o5e6f7a8b9c0_age_source.py`:
```python
"""age_source column + label existing heuristic

Revision ID: o5e6f7a8b9c0
Revises: n4d5e6f7a8b9
Create Date: 2026-07-13

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "o5e6f7a8b9c0"
down_revision: Union[str, Sequence[str], None] = "n4d5e6f7a8b9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("mentions", sa.Column("age_source", sa.Text(), nullable=True))
    # le stime esistenti sono tutte euristiche (Fase 1): etichettale
    op.execute("UPDATE mentions SET age_source='heuristic' WHERE estimated_age_band IS NOT NULL")


def downgrade() -> None:
    op.drop_column("mentions", "age_source")
```

- [ ] **Step 7: Run test + single head + full suite**

Run: `cd backend && .venv/bin/python -m pytest tests/test_age_source.py -q` → PASS.
Run: `cd backend && .venv/bin/alembic heads` → singolo head `o5e6f7a8b9c0`.
Run: `cd backend && .venv/bin/python -m pytest -p no:cacheprovider 2>&1 | grep -iE "passed|failed|error" | tail -2` → 0 failed.

- [ ] **Step 8: Commit**

```bash
git add backend/app/models/mention.py backend/app/api/age.py backend/app/migrations_support.py backend/alembic/versions/o5e6f7a8b9c0_age_source.py backend/tests/test_age_source.py
git commit -m "feat(age): colonna age_source + Fase 1 etichetta 'heuristic' + guardia autori 'llm'" \
  -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

### Task 2: `llm_count` in age_breakdown (pura + SQL)

**Files:**
- Modify: `app/metrics/insights.py`, `app/metrics/sql_summary.py`
- Test: `backend/tests/test_age_breakdown.py` (add one test)

**Interfaces:**
- Produces: `age_breakdown`/`sql_age_breakdown` ritornano anche `"llm_count": int` (righe con `age_source='llm'`). `_empty_audience_breakdowns` default `"llm_count": 0`.

- [ ] **Step 1: Write the failing test**

Aggiungere in `backend/tests/test_age_breakdown.py`:
```python
def test_age_breakdown_llm_count_parity(db_engine, db_org_id):
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy import select
    from app.models import Mention, Project
    from app.metrics.insights import age_breakdown
    from app.metrics.sql_summary import sql_age_breakdown
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="P", org_id=db_org_id); s.add(p); s.flush(); pid = p.id
        s.add_all([
            Mention(project_id=pid, author_handle="@a", channel="TikTok",
                    estimated_age_band="18-24", age_confidence=0.9, age_source="llm"),
            Mention(project_id=pid, author_handle="@b", channel="LinkedIn",
                    estimated_age_band="35-44", age_confidence=0.45, age_source="heuristic"),
        ])
        s.commit()
    db = S()
    sql = sql_age_breakdown(db, [Mention.project_id == pid])
    rows = [{"estimated_age_band": m.estimated_age_band, "age_confidence": m.age_confidence,
             "age_source": m.age_source}
            for m in db.execute(select(Mention).where(Mention.project_id == pid)).scalars()]
    pure = age_breakdown(rows)
    assert sql["llm_count"] == 1 and pure["llm_count"] == 1
    assert sql == pure
    db.close()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && .venv/bin/python -m pytest tests/test_age_breakdown.py::test_age_breakdown_llm_count_parity -q`
Expected: FAIL (KeyError `llm_count`).

- [ ] **Step 3: Add `llm_count` to pure `age_breakdown`**

In `app/metrics/insights.py::age_breakdown`, aggiungere il conteggio e il campo return:
```python
def age_breakdown(rows):
    c: dict[str, int] = {}
    total = len(rows)
    known = 0
    conf_sum = 0.0
    llm_count = 0
    for r in rows:
        if r.get("age_source") == "llm":
            llm_count += 1
        band = r.get("estimated_age_band")
        if band is None:
            continue
        known += 1
        c[band] = c.get(band, 0) + 1
        conf_sum += float(r.get("age_confidence") or 0.0)
    items = sorted(({"label": k, "volume": v} for k, v in c.items()),
                   key=lambda x: (-x["volume"], x["label"]))
    return {"items": items, "known": known, "total": total,
            "avg_confidence": round(conf_sum / known, 3) if known else None,
            "llm_count": llm_count}
```

- [ ] **Step 4: Add `llm_count` to `sql_age_breakdown` + empty default**

In `app/metrics/sql_summary.py::sql_age_breakdown`, aggiungere l'aggregato (`case` è già importato nel file):
```python
def sql_age_breakdown(db: Session, conds: list) -> dict:
    rows = db.execute(
        select(Mention.estimated_age_band, func.count().label("vol"),
               func.sum(Mention.age_confidence).label("csum"),
               func.sum(case((Mention.age_source == "llm", 1), else_=0)).label("llm"))
        .where(*conds).group_by(Mention.estimated_age_band)
    ).all()
    c: dict[str, int] = {}
    total = 0
    known = 0
    conf_sum = 0.0
    llm_count = 0
    for band, vol, csum, llm in rows:
        v = int(vol)
        total += v
        llm_count += int(llm or 0)
        if band is None:
            continue
        known += v
        c[band] = c.get(band, 0) + v
        conf_sum += float(csum or 0.0)
    items = sorted(({"label": k, "volume": v} for k, v in c.items()),
                   key=lambda x: (-x["volume"], x["label"]))
    return {"items": items, "known": known, "total": total,
            "avg_confidence": round(conf_sum / known, 3) if known else None,
            "llm_count": llm_count}
```
In `_empty_audience_breakdowns()` la voce `age_breakdown`:
```python
        "age_breakdown": {"items": [], "known": 0, "total": 0, "avg_confidence": None, "llm_count": 0},
```

- [ ] **Step 5: Run test + full suite**

Run: `cd backend && .venv/bin/python -m pytest tests/test_age_breakdown.py -q` → PASS.
Run: `cd backend && .venv/bin/python -m pytest -p no:cacheprovider 2>&1 | grep -iE "passed|failed" | tail -2` → 0 failed (NB: se esiste un test-oracolo su summary/audience che asserisce la shape esatta di age_breakdown, aggiornarlo col nuovo campo `llm_count`).

- [ ] **Step 6: Commit**

```bash
git add backend/app/metrics/insights.py backend/app/metrics/sql_summary.py backend/tests/test_age_breakdown.py
git commit -m "feat(age): llm_count in age_breakdown (pura+SQL) — trasparenza AI-validato" \
  -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

### Task 3: Estimator LLM `app/ai/age_estimator.py`

**Files:**
- Create: `app/ai/age_estimator.py`
- Test: `backend/tests/test_age_estimator.py` (create)

**Interfaces:**
- Produces: `AgeEstimator` Protocol; `LiteLLMAgeEstimator` (`_parse`/`estimate`); `FakeAgeEstimator`; `get_age_estimator()`. `estimate(profiles, *, model, db, org_id) -> list[dict]|None` con `profiles=[{"channel","text"}]`, ritorno `[{"band","confidence"}]`.

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/test_age_estimator.py
from app.ai.age_estimator import LiteLLMAgeEstimator, FakeAgeEstimator, _BANDS


def test_parse_valid():
    out = '[{"band":"18-24","confidence":0.7},{"band":"55+","confidence":1.5}]'
    r = LiteLLMAgeEstimator._parse(out, 2)
    assert r == [{"band": "18-24", "confidence": 0.7}, {"band": "55+", "confidence": 1.0}]  # conf clamp


def test_parse_band_out_of_set_rejects_batch():
    assert LiteLLMAgeEstimator._parse('[{"band":"99-100","confidence":0.5}]', 1) is None


def test_parse_len_mismatch_and_garbage():
    assert LiteLLMAgeEstimator._parse('[{"band":"18-24","confidence":0.5}]', 2) is None
    assert LiteLLMAgeEstimator._parse('non-json', 1) is None
    assert LiteLLMAgeEstimator._parse('', 1) is None


def test_fake():
    f = FakeAgeEstimator(band="25-34", confidence=0.8)
    assert f.estimate([{"channel": "x", "text": "t"}] * 3) == [{"band": "25-34", "confidence": 0.8}] * 3
    assert FakeAgeEstimator(fail=True).estimate([{"channel": "x", "text": "t"}]) is None


def test_bands_constant():
    assert _BANDS == ["18-24", "25-34", "35-44", "45-54", "55+"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && .venv/bin/python -m pytest tests/test_age_estimator.py -q`
Expected: FAIL (`ModuleNotFoundError: app.ai.age_estimator`).

- [ ] **Step 3: Implement `app/ai/age_estimator.py`**

```python
"""Stima LLM della fascia d'età dell'autore (Fase 2, affinamento dei top-N per interazioni)."""
import json
import re
from typing import Protocol

from app.ingest.ai.llm import complete

_BANDS = ["18-24", "25-34", "35-44", "45-54", "55+"]
_MAX_TEXT_CHARS = 600


class AgeEstimator(Protocol):
    def estimate(self, profiles: list[dict], *, model: str | None = None,
                 db=None, org_id=None) -> list[dict] | None: ...


def _build_messages(profiles: list[dict]) -> list[dict]:
    lines = []
    for i, p in enumerate(profiles):
        ch = p.get("channel") or "?"
        txt = (p.get("text") or "")[:_MAX_TEXT_CHARS]
        lines.append(f"{i + 1}. [canale: {ch}] {txt}")
    system = ("Sei un analista di social listening. Per OGNI autore stima la fascia d'età più "
              f"probabile SOLO tra: {', '.join(_BANDS)}. È una stima di cluster basata su canale, "
              "slang, registro linguistico e temi di vita; NON inventare, non usare altre fasce. "
              f"Rispondi SOLO con un array JSON di {len(profiles)} oggetti "
              '{"band": "<una delle fasce>", "confidence": <0.0-1.0>}, nell\'ordine degli autori. '
              "Nessun altro testo.")
    return [{"role": "system", "content": system},
            {"role": "user", "content": "\n".join(lines)}]


class LiteLLMAgeEstimator:
    @staticmethod
    def _parse(out: str, n: int) -> list[dict] | None:
        m = re.search(r"\[.*\]", out or "", re.DOTALL)
        if not m:
            return None
        try:
            arr = json.loads(m.group(0))
        except json.JSONDecodeError:
            return None
        if not isinstance(arr, list) or len(arr) != n:
            return None
        res = []
        for it in arr:
            if not isinstance(it, dict) or it.get("band") not in _BANDS:
                return None
            try:
                conf = max(0.0, min(1.0, float(it.get("confidence"))))
            except (TypeError, ValueError):
                return None
            res.append({"band": it["band"], "confidence": conf})
        return res

    def estimate(self, profiles: list[dict], *, model: str | None = None,
                 db=None, org_id=None) -> list[dict] | None:
        out = complete(_build_messages(profiles), model=model, db=db, org_id=org_id)
        return self._parse(out, len(profiles))


class FakeAgeEstimator:
    def __init__(self, band: str = "25-34", confidence: float = 0.8, fail: bool = False):
        self.band, self.confidence, self.fail = band, confidence, fail

    def estimate(self, profiles, *, model=None, db=None, org_id=None):
        return None if self.fail else [{"band": self.band, "confidence": self.confidence}] * len(profiles)


def get_age_estimator() -> AgeEstimator:
    return LiteLLMAgeEstimator()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd backend && .venv/bin/python -m pytest tests/test_age_estimator.py -q` → PASS (5 passed).

- [ ] **Step 5: Commit**

```bash
git add backend/app/ai/age_estimator.py backend/tests/test_age_estimator.py
git commit -m "feat(age): AgeEstimator LLM (Protocol/LiteLLM/Fake/DI, _parse difensivo band+confidence)" \
  -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

### Task 4: Funnel job + endpoint `app/api/age_llm.py`

**Files:**
- Create: `app/api/age_llm.py`
- Modify: `app/main.py`, `backend/tests/conftest.py`
- Test: `backend/tests/test_age_llm_api.py` (create)

**Interfaces:**
- Consumes: `AgeEstimator`/`get_age_estimator` (Task 3), `_INTERACTIONS` (sql_summary), `SOCIAL_CHANNELS` (age.py), `resolve_default_model`.
- Produces: `POST /projects/{id}/age/refine?top_n=` (202 `{total}`), `GET /projects/{id}/age/refine/status` (`{status,total,done,failed,remaining}`).

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/test_age_llm_api.py
from sqlalchemy.orm import sessionmaker
from app.models import Mention, Project
from app.api import age_llm as age_llm_api
from app.ai.age_estimator import get_age_estimator, FakeAgeEstimator
from app.main import app


def _seed(db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="P", org_id=db_org_id); s.add(p); s.flush(); pid = p.id
        # @hi con molte interazioni, @lo con poche; @news non-social
        for _ in range(2):
            s.add(Mention(project_id=pid, author_handle="@hi", channel="TikTok", text="raga",
                          likes=500))
        s.add(Mention(project_id=pid, author_handle="@lo", channel="Instagram", text="foto", likes=1))
        s.add(Mention(project_id=pid, author_handle="@news", channel="WEB", text="cronaca", likes=999))
        s.commit(); return pid


def test_refine_top_n_by_interactions(client, db_engine, db_org_id, monkeypatch):
    pid = _seed(db_engine, db_org_id)
    app.dependency_overrides[get_age_estimator] = lambda: FakeAgeEstimator(band="45-54", confidence=0.9)
    monkeypatch.setattr(age_llm_api, "_spawn", lambda t: t())
    monkeypatch.setattr(age_llm_api, "_SESSION_FACTORY", sessionmaker(bind=db_engine))
    r = client.post(f"/projects/{pid}/age/refine?top_n=1")   # solo il top-1 autore
    assert r.status_code == 202 and r.json()["total"] == 1
    S = sessionmaker(bind=db_engine)
    with S() as s:
        hi = s.query(Mention).filter(Mention.author_handle == "@hi").all()
        lo = s.query(Mention).filter(Mention.author_handle == "@lo").first()
        news = s.query(Mention).filter(Mention.author_handle == "@news").first()
    assert all(m.estimated_age_band == "45-54" and m.age_source == "llm" for m in hi)  # top-1 affinato
    assert lo.age_source is None    # non nel top-1
    assert news.age_source is None  # non-social
    app.dependency_overrides.pop(get_age_estimator, None)


def test_refine_no_llm_key_409(raw_client, db_engine, db_org_id, monkeypatch, auth_org):
    pid = _seed(db_engine, db_org_id)
    raw_client.cookies.set("ri_session", auth_org["cookie"])
    # org senza ProviderKey e senza env → resolve_default_model solleva → 409 pre-flight
    r = raw_client.post(f"/projects/{pid}/age/refine")
    assert r.status_code == 409
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && .venv/bin/python -m pytest tests/test_age_llm_api.py -q`
Expected: FAIL (route 404 / modulo assente).

- [ ] **Step 3: Implement `app/api/age_llm.py`**

```python
import threading
from collections import Counter

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.ai.age_estimator import AgeEstimator, get_age_estimator
from app.ai.models import resolve_default_model
from app.api.analytics import _require_project
from app.api.deps import AuthCtx, get_current_user
from app.db import get_db
from app.metrics import graph_cache
from app.metrics.age import SOCIAL_CHANNELS
from app.metrics.sql_summary import _INTERACTIONS
from app.models import Mention

router = APIRouter()

_JOBS: dict[int, dict] = {}
_LOCK = threading.Lock()
_SESSION_FACTORY = None
_BATCH = 10
_UPDATE_CHUNK = 1000
_DEFAULT_TOP_N = 200
_TEXT_CAP = 600


def _session_factory():
    if _SESSION_FACTORY is not None:
        return _SESSION_FACTORY
    from app.db import SessionLocal
    return SessionLocal


def _spawn(target) -> None:
    threading.Thread(target=target, daemon=True).start()


def _eligible_authors_q(project_id: int):
    """Autori social non ancora 'llm' (con almeno una riga eleggibile), ordinabili per interazioni."""
    return (select(Mention.author_handle, func.sum(_INTERACTIONS).label("inter"))
            .where(Mention.project_id == project_id,
                   Mention.author_handle.isnot(None),
                   func.lower(Mention.channel).in_(SOCIAL_CHANNELS),
                   Mention.spam.isnot(True),
                   Mention.is_duplicate.isnot(True),
                   or_(Mention.age_source.is_(None), Mention.age_source != "llm"))
            .group_by(Mention.author_handle))


def _top_authors(db: Session, project_id: int, top_n: int) -> list[str]:
    q = _eligible_authors_q(project_id).order_by(func.sum(_INTERACTIONS).desc()).limit(top_n)
    return [a for (a, _) in db.execute(q).all()]


def _author_profile(db: Session, project_id: int, author: str) -> dict:
    rows = db.execute(select(Mention.channel, Mention.text).where(
        Mention.project_id == project_id, Mention.author_handle == author,
        func.lower(Mention.channel).in_(SOCIAL_CHANNELS),
        Mention.spam.isnot(True), Mention.is_duplicate.isnot(True))).all()
    channels = [(c or "").strip().lower() for c, _ in rows if c]
    dominant = Counter(channels).most_common(1)[0][0] if channels else None
    text = " ".join(t for _, t in rows if t)[:_TEXT_CAP]
    return {"channel": dominant, "text": text}


def _run_job(project_id: int, estimator: AgeEstimator, org_id, top_n: int) -> None:
    job = _JOBS[project_id]
    db = None
    try:
        db = _session_factory()()
        authors = _top_authors(db, project_id, top_n)
        job["total"] = len(authors)
        for i in range(0, len(authors), _BATCH):
            batch = authors[i:i + _BATCH]
            profiles = [_author_profile(db, project_id, a) for a in batch]
            try:
                out = estimator.estimate(profiles, db=db, org_id=org_id)
            except Exception:
                out = None
            if out is None:
                job["failed"] += len(batch)
                continue
            for author, res in zip(batch, out):
                ids = [mid for (mid,) in db.execute(select(Mention.id).where(
                    Mention.project_id == project_id, Mention.author_handle == author,
                    func.lower(Mention.channel).in_(SOCIAL_CHANNELS),
                    Mention.spam.isnot(True), Mention.is_duplicate.isnot(True))).all()]
                for j in range(0, len(ids), _UPDATE_CHUNK):
                    db.query(Mention).filter(Mention.id.in_(ids[j:j + _UPDATE_CHUNK])).update(
                        {"estimated_age_band": res["band"], "age_confidence": res["confidence"],
                         "age_source": "llm"}, synchronize_session=False)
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


def _remaining(db: Session, project_id: int) -> int:
    return db.execute(select(func.count()).select_from(_eligible_authors_q(project_id).subquery())).scalar() or 0


@router.post("/projects/{project_id}/age/refine", status_code=202)
def start_refine(project_id: int, top_n: int = Query(_DEFAULT_TOP_N, ge=1, le=2000),
                 db: Session = Depends(get_db),
                 estimator: AgeEstimator = Depends(get_age_estimator),
                 ctx: AuthCtx = Depends(get_current_user)) -> dict:
    _require_project(db, project_id, ctx)
    resolve_default_model(db, ctx.org_id)   # pre-flight: org senza chiave → 409 (handler globale)
    with _LOCK:
        if _JOBS.get(project_id, {}).get("status") == "running":
            raise HTTPException(status_code=409, detail="Affinamento già in corso")
        total = min(top_n, _remaining(db, project_id))
        _JOBS[project_id] = {"status": "running", "total": total, "done": 0, "failed": 0}
    try:
        _spawn(lambda: _run_job(project_id, estimator, ctx.org_id, top_n))
    except Exception:
        _JOBS[project_id]["status"] = "error"
        raise HTTPException(status_code=500, detail="Avvio del job non riuscito")
    return {"total": total}


@router.get("/projects/{project_id}/age/refine/status")
def refine_status(project_id: int, db: Session = Depends(get_db),
                  ctx: AuthCtx = Depends(get_current_user)) -> dict:
    _require_project(db, project_id, ctx)
    job = _JOBS.get(project_id)
    remaining = _remaining(db, project_id)
    if job is None:
        return {"status": "idle", "total": 0, "done": 0, "failed": 0, "remaining": remaining}
    return {"status": job["status"], "total": job["total"], "done": job["done"],
            "failed": job["failed"], "remaining": remaining}
```
NB filtro eleggibilità: `or_(age_source IS NULL, age_source <> 'llm')` = autori NON ancora affinati dall'AI (Postgres-safe; evita il trap `!= 'llm'` che escluderebbe i NULL).

- [ ] **Step 4: Register router + conftest**

In `app/main.py` (dopo `age`):
```python
from app.api import age_llm
app.include_router(age_llm.router)
```
In `backend/tests/conftest.py`, nel fixture `client`: DI Fake + reset job:
```python
    from app.ai.age_estimator import get_age_estimator
    app.dependency_overrides[get_age_estimator] = lambda: FakeAgeEstimator()
    from app.api import age_llm as _age_llm_api
    _age_llm_api._JOBS.clear()
    _age_llm_api._SESSION_FACTORY = None
```
(importare `FakeAgeEstimator` in cima al conftest accanto agli altri Fake).

- [ ] **Step 5: Run test + full suite**

Run: `cd backend && .venv/bin/python -m pytest tests/test_age_llm_api.py -q` → PASS.
Run: `cd backend && .venv/bin/python -m pytest -p no:cacheprovider 2>&1 | grep -iE "passed|failed" | tail -2` → 0 failed.

- [ ] **Step 6: Commit**

```bash
git add backend/app/api/age_llm.py backend/app/main.py backend/tests/conftest.py backend/tests/test_age_llm_api.py
git commit -m "feat(age): funnel job LLM top-N per interazioni (age_source='llm') + endpoint refine/status" \
  -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

- [ ] **Step 7: Smoke Postgres (controller)** — lasciato al controller: suite intera su :5544 + `alembic upgrade head` su DB vergine → `o5e6f7a8b9c0` (verifica SUM(_INTERACTIONS)+top-N+`IN`+`or_` age_source su Postgres).

---

### Task 5: Frontend — card affina + hint pannello

**Files:**
- Modify: `frontend/src/api.ts`, `frontend/src/App.tsx`, `frontend/src/components/dashboard/AudienceDetails.tsx`
- Create: `frontend/src/components/AgeRefineCard.tsx`
- Test: `frontend/src/api.test.ts` (add)

**Interfaces:**
- Consumes: endpoint Task 4; `age_breakdown.llm_count` (Task 2).
- Produces: `AgeRefineStatus` type, `startAgeRefine`/`getAgeRefineStatus`, `AgeRefineCard`, hint "· N validati con AI".

- [ ] **Step 1: Write the failing api test**

Aggiungere in `frontend/src/api.test.ts` (stile degli altri start*/get* — GUARDA come mockano):
```typescript
it("startAgeRefine posts to age/refine with top_n", async () => {
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify({ total: 5 }), { status: 202 }));
  const { startAgeRefine } = await import("./api");
  const r = await startAgeRefine(7, 50);
  expect(r.total).toBe(5);
  expect(spy).toHaveBeenCalledWith(expect.stringContaining("/projects/7/age/refine?top_n=50"), expect.objectContaining({ method: "POST" }));
  spy.mockRestore();
});
```

- [ ] **Step 2: Run to verify it fails**

Run: `cd frontend && npx vitest run src/api.test.ts` → FAIL (`startAgeRefine` non esiste).

- [ ] **Step 3: api.ts — types + funcs + llm_count**

```typescript
export interface AgeRefineStatus { status: "idle" | "running" | "done" | "error"; total: number; done: number; failed: number; remaining: number; }

export async function getAgeRefineStatus(projectId: number): Promise<AgeRefineStatus> {
  const r = await apiFetch(`/projects/${projectId}/age/refine/status`);
  if (!r.ok) throw new Error(`getAgeRefineStatus failed: ${r.status}`);
  return r.json();
}

export async function startAgeRefine(projectId: number, topN?: number): Promise<{ total: number }> {
  const q = topN != null ? `?top_n=${topN}` : "";
  const r = await apiFetch(`/projects/${projectId}/age/refine${q}`, { method: "POST" });
  if (!r.ok) throw new Error(`startAgeRefine failed: ${r.status}`);
  return r.json();
}
```
Nel type `age_breakdown` (audience), aggiungere `llm_count: number` al `& {...}` esistente:
```typescript
  age_breakdown: CoverageBreakdown & { avg_confidence: number | null; llm_count: number };
```

- [ ] **Step 4: Create `AgeRefineCard.tsx` (mirror AgeEstimateCard, LLM)**

```tsx
import { useCallback, useEffect, useRef, useState } from "react";
import { getAgeRefineStatus, startAgeRefine, AgeRefineStatus } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";

export function AgeRefineCard({ projectId, reloadKey = 0 }: { projectId: number; reloadKey?: number }) {
  const [st, setSt] = useState<AgeRefineStatus | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);
  const refresh = useCallback(() => {
    getAgeRefineStatus(projectId).then((s) => { setSt(s); setErr(null); }).catch(() => setErr("Stato non disponibile"));
  }, [projectId]);
  useEffect(() => { refresh(); }, [refresh, reloadKey]);
  useEffect(() => {
    if (st?.status === "running" && !timer.current) timer.current = setInterval(refresh, 2000);
    if (st?.status !== "running" && timer.current) { clearInterval(timer.current); timer.current = null; }
    return () => { if (timer.current) { clearInterval(timer.current); timer.current = null; } };
  }, [st?.status, refresh]);
  const start = async () => {
    setErr(null);
    try { await startAgeRefine(projectId); refresh(); }
    catch { setErr("Avvio non riuscito (job già in corso o chiave LLM mancante)"); }
  };
  if (!st) return err ? (
    <Card><CardHeader className="pb-2"><CardTitle className="text-sm font-medium">Affina età (AI)</CardTitle></CardHeader>
      <CardContent className="space-y-2 text-sm"><div className="text-neg">{err}</div>
        <Button size="sm" variant="outline" onClick={refresh}>Riprova</Button></CardContent></Card>
  ) : null;
  const done = st.done + st.failed;
  const pct = st.total > 0 ? Math.round((done / st.total) * 100) : 0;
  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-sm font-medium">Affina età (AI)</CardTitle></CardHeader>
      <CardContent className="space-y-2 text-sm">
        {st.status === "running" ? (
          <>
            <div>Affinamento AI… {done}/{st.total} autori</div>
            <div className="h-2 w-full rounded bg-muted"><div className="h-2 rounded bg-primary" style={{ width: `${pct}%` }} /></div>
          </>
        ) : (
          <>
            {st.status === "error" && <div className="text-neg">Ultimo tentativo non riuscito — puoi riprovare.</div>}
            <div className="text-muted-foreground">
              {st.remaining > 0
                ? `${st.remaining.toLocaleString("it-IT")} autori affinabili con AI`
                : "Nessun autore da affinare"}
            </div>
            {st.remaining > 0 && (
              <Button size="sm" onClick={start}>Affina età con AI (top 200)</Button>
            )}
            <div className="text-xs text-muted-foreground">Affina i più influenti con un LLM (costo). Il resto resta stima euristica.</div>
          </>
        )}
        {err && <div className="text-neg">{err}</div>}
      </CardContent>
    </Card>
  );
}
```

- [ ] **Step 5: Mount in App.tsx + panel hint**

In `App.tsx`, accanto a `<AgeEstimateCard ... />`:
```tsx
import { AgeRefineCard } from "@/components/AgeRefineCard";
...
                <AgeRefineCard projectId={projectId} reloadKey={reloadKey} />
```
In `AudienceDetails.tsx`, la CoveragePanel età: estendere l'hint con il conteggio AI:
```tsx
          hint={`Stima statistica basata su canale e linguaggio — non un dato certo del singolo${
            data.age_breakdown.avg_confidence != null ? ` · confidenza media ${Math.round(data.age_breakdown.avg_confidence * 100)}%` : ""}${
            data.age_breakdown.llm_count > 0 ? ` · ${data.age_breakdown.llm_count.toLocaleString("it-IT")} validati con AI` : ""}`}
```

- [ ] **Step 6: Run api test + build**

Run: `cd frontend && npx vitest run src/api.test.ts` → PASS.
Run: `cd frontend && npm run build` → build pulita (0 errori TS).

- [ ] **Step 7: Commit**

```bash
git add frontend/src/api.ts frontend/src/api.test.ts frontend/src/components/AgeRefineCard.tsx frontend/src/App.tsx frontend/src/components/dashboard/AudienceDetails.tsx
git commit -m "feat(age): card 'Affina età con AI' (top-N) in Dati + hint 'validati con AI' nel pannello" \
  -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Note per l'esecuzione

- **Smoke Postgres** (dopo Task 4/5): suite intera su :5544 + `alembic upgrade head` su DB vergine → `o5e6f7a8b9c0`; verificare `SUM(_INTERACTIONS)` + top-N `ORDER BY … LIMIT` + `or_(age_source IS NULL, != 'llm')` + `NOT IN` subquery del job euristico (SQLite lassista).
- **Nessuna nuova dip.** LiteLLM già presente. **Costo LLM reale solo in produzione** (i test usano `FakeAgeEstimator` via DI).
- **Deploy**: la migrazione etichetta le stime esistenti `'heuristic'` (veloce, UPDATE su righe già-stimate). Verifica live: `POST /age/refine?top_n=5` su proj 85 (social) con la chiave openrouter → i 5 autori più interagiti passano a `age_source='llm'`; pannello mostra "· N validati con AI".
