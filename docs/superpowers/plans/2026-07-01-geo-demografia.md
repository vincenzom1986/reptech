# Geo + Demografia — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Due pannelli Dashboard (Geo=paese, Demografia=genere) dalle colonne `country`/`gender`, con breakdown normalizzato + gate di copertura (sotto 15% → "dato insufficiente"). Nessuna migrazione/LLM/inferenza.

**Architecture:** Helper puri `normalize_country`/`normalize_gender` + `country_breakdown`/`gender_breakdown` (pure, shape `{items,known,total}`) + mirror SQL byte-identico (GROUP BY colonna piana → normalizza in Python); esposti nel summary; frontend `CoveragePanel` (gate 15%) che riusa `RankedBarList` (+ nuova `caption`).

**Tech Stack:** FastAPI, SQLAlchemy, React+TS, pytest, vitest.

## Global Constraints
- **Parità pura==SQL byte-identica**: `sql_country_breakdown`/`sql_gender_breakdown` == `country_breakdown`/`gender_breakdown`. GROUP BY colonna piana (`Mention.country`/`gender`) → normalizza/ri-aggrega in Python con lo STESSO helper (come `sql_media_type_breakdown`).
- Shape breakdown = `{"items": [{"label","volume"}], "known": int, "total": int}`; `"(sconosciuto)"` ESCLUSO da `items` ma contato in `total` (non in `known`). `items` ordinati `(-volume, label)`; country troncato a `top_n=10` (default), gender no.
- Normalizzazione: `normalize_country` → trim; vuoto/"unknown"(case-ins)→`(sconosciuto)`. `normalize_gender` → M/MALE→M, F/FEMALE→F, ogni altro non-vuoto→Altro, vuoto/None→`(sconosciuto)`.
- **`gender` va aggiunto a `_MENTION_COLUMNS`** (in `app/api/analytics.py`) — altrimenti l'oracolo puro (`_fetch_rows`) non lo vede → parità impossibile. `country` è già presente.
- Shape ADDITIVA (2 chiavi nuove) → consumer pptx/excel/ask/digest intatti. Nessuna migrazione/dip.
- **`test_sql_summary_full_parity` non deve regredire** → `_oracle_full` aggiunge le 2 chiavi.
- Frontend: gate soglia **15%** in `CoveragePanel` (`pct = round(known/total*100)`, `pct<15` → "Dato insufficiente: solo N% dei post ha il dato."); `RankedBarList` guadagna `caption?` (i chiamanti Domini/Tipo-media non la passano → invariati). NIENTE component-test (no jsdom) → vitest+build.
- **SMOKE POSTGRES OBBLIGATORIO** (nuovo GROUP BY su country/gender): driver `postgresql+psycopg://` (psycopg v3, NON psycopg2), throwaway :5544.
- Verifica: backend `cd backend && .venv/bin/python -m pytest`; frontend `cd frontend && npx vitest run && npm run build`.
- Trailer commit ESATTO: `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

## File Structure
- `backend/app/metrics/insights.py` — helper + breakdown pure (Task 1).
- `backend/app/metrics/sql_summary.py` — mirror SQL + out dict (Task 1).
- `backend/app/api/analytics.py` — `_MENTION_COLUMNS += "gender"` (Task 1).
- `backend/tests/{test_geo_demografia.py (new), test_sql_summary.py (_oracle_full)}` (Task 1).
- `frontend/src/api.ts` + `RankedBarList.tsx` + `CoveragePanel.tsx (new)` + `Dashboard.tsx` (Task 2).

---

### Task 1: backend — breakdown country/gender (pure + SQL) + parità

**Files:**
- Modify: `backend/app/metrics/insights.py`
- Modify: `backend/app/metrics/sql_summary.py`
- Modify: `backend/app/api/analytics.py` (`_MENTION_COLUMNS`)
- Modify: `backend/tests/test_sql_summary.py` (`_oracle_full`)
- Test: `backend/tests/test_geo_demografia.py` (create)

**Interfaces:**
- Produces: `normalize_country(raw)`, `normalize_gender(raw)`, `country_breakdown(rows, top_n=10)`, `gender_breakdown(rows)` (shape `{items,known,total}`); `sql_country_breakdown(db,conds,top_n=10)`, `sql_gender_breakdown(db,conds)`; `summary["country_breakdown"]`/`["gender_breakdown"]`.

- [ ] **Step 1: test** — crea `backend/tests/test_geo_demografia.py`:
```python
from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.api.analytics import _fetch_rows
from app.metrics.insights import (normalize_country, normalize_gender,
                                  country_breakdown, gender_breakdown)
from app.metrics.sql_summary import sql_country_breakdown, sql_gender_breakdown, _summary_where
from app.models import Project, Mention


def test_normalize_country():
    assert normalize_country(None) == "(sconosciuto)"
    assert normalize_country("") == "(sconosciuto)"
    assert normalize_country("Unknown") == "(sconosciuto)"
    assert normalize_country("unknown") == "(sconosciuto)"
    assert normalize_country("  Italy  ") == "Italy"


def test_normalize_gender():
    assert normalize_gender(None) == "(sconosciuto)"
    assert normalize_gender("") == "(sconosciuto)"
    assert normalize_gender("M") == "M"
    assert normalize_gender("male") == "M"
    assert normalize_gender("F") == "F"
    assert normalize_gender("FEMALE") == "F"
    assert normalize_gender("OTHER") == "Altro"
    assert normalize_gender("nonbinary") == "Altro"


def _dict_rows():
    return [
        {"country": "Italy", "gender": "M"},
        {"country": "Italy", "gender": "F"},
        {"country": "United States", "gender": "OTHER"},
        {"country": "Unknown", "gender": None},   # (sconosciuto) su entrambi
        {"country": None, "gender": "MALE"},       # country sconosciuto, gender M
    ]


def test_country_breakdown_pure():
    b = country_breakdown(_dict_rows())
    assert b["total"] == 5
    assert b["known"] == 3
    assert b["items"] == [{"label": "Italy", "volume": 2}, {"label": "United States", "volume": 1}]


def test_gender_breakdown_pure():
    b = gender_breakdown(_dict_rows())
    assert b["total"] == 5
    assert b["known"] == 4
    # ordinamento (-volume, label): M=2, poi tie 1 su label asc → Altro < F
    assert b["items"] == [{"label": "M", "volume": 2}, {"label": "Altro", "volume": 1}, {"label": "F", "volume": 1}]


def _seed(db_engine, org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="GD", org_id=org_id); s.add(p); s.flush()
        data = [("Italy", "M"), ("Italy", "F"), ("United States", "OTHER"), ("Unknown", None), (None, "MALE")]
        for i, (c, g) in enumerate(data):
            s.add(Mention(project_id=p.id, text="x", channel="tw", country=c, gender=g,
                          published_at=datetime(2026, 1, 7, 12, i, tzinfo=timezone.utc)))
        s.commit()
        return p.id


def test_geo_demo_parity(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    with sessionmaker(bind=db_engine)() as db:
        conds = _summary_where(pid, None, None, None)
        rows = _fetch_rows(db, pid, None, None, None)
        assert sql_country_breakdown(db, conds) == country_breakdown(rows)
        assert sql_gender_breakdown(db, conds) == gender_breakdown(rows)
```

- [ ] **Step 2: esegui → falliscono**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest tests/test_geo_demografia.py -q`
Expected: FAIL — funzioni non esistenti; il parity test fallisce anche perché `_fetch_rows` non ritorna `gender`.

- [ ] **Step 3: helper + breakdown pure** — in `backend/app/metrics/insights.py`, vicino a `domain_breakdown`/`media_type_breakdown`, aggiungi:
```python
def normalize_country(raw: str | None) -> str:
    s = (raw or "").strip()
    if not s or s.lower() == "unknown":
        return "(sconosciuto)"
    return s


_GENDER_MAP = {"M": "M", "MALE": "M", "F": "F", "FEMALE": "F", "OTHER": "Altro"}


def normalize_gender(raw: str | None) -> str:
    s = (raw or "").strip().upper()
    if not s:
        return "(sconosciuto)"
    return _GENDER_MAP.get(s, "Altro")


def country_breakdown(rows, top_n: int = 10):
    c: dict[str, int] = {}
    total = len(rows)
    known = 0
    for r in rows:
        cat = normalize_country(r.get("country"))
        if cat == "(sconosciuto)":
            continue
        known += 1
        c[cat] = c.get(cat, 0) + 1
    items = sorted(({"label": k, "volume": v} for k, v in c.items()),
                   key=lambda x: (-x["volume"], x["label"]))[:top_n]
    return {"items": items, "known": known, "total": total}


def gender_breakdown(rows):
    c: dict[str, int] = {}
    total = len(rows)
    known = 0
    for r in rows:
        cat = normalize_gender(r.get("gender"))
        if cat == "(sconosciuto)":
            continue
        known += 1
        c[cat] = c.get(cat, 0) + 1
    items = sorted(({"label": k, "volume": v} for k, v in c.items()),
                   key=lambda x: (-x["volume"], x["label"]))
    return {"items": items, "known": known, "total": total}
```

- [ ] **Step 4: mirror SQL** — in `backend/app/metrics/sql_summary.py`, vicino a `sql_media_type_breakdown`, aggiungi (importa `normalize_country, normalize_gender` da `app.metrics.insights` — il file importa già `normalize_media_type` da lì):
```python
def sql_country_breakdown(db: Session, conds: list, top_n: int = 10) -> dict:
    rows = db.execute(
        select(Mention.country, func.count().label("vol")).where(*conds).group_by(Mention.country)
    ).all()
    c: dict[str, int] = {}
    total = 0
    known = 0
    for country, vol in rows:
        v = int(vol)
        total += v
        cat = normalize_country(country)
        if cat == "(sconosciuto)":
            continue
        known += v
        c[cat] = c.get(cat, 0) + v
    items = sorted(({"label": k, "volume": v} for k, v in c.items()),
                   key=lambda x: (-x["volume"], x["label"]))[:top_n]
    return {"items": items, "known": known, "total": total}


def sql_gender_breakdown(db: Session, conds: list) -> dict:
    rows = db.execute(
        select(Mention.gender, func.count().label("vol")).where(*conds).group_by(Mention.gender)
    ).all()
    c: dict[str, int] = {}
    total = 0
    known = 0
    for gender, vol in rows:
        v = int(vol)
        total += v
        cat = normalize_gender(gender)
        if cat == "(sconosciuto)":
            continue
        known += v
        c[cat] = c.get(cat, 0) + v
    items = sorted(({"label": k, "volume": v} for k, v in c.items()),
                   key=lambda x: (-x["volume"], x["label"]))
    return {"items": items, "known": known, "total": total}
```
(Verifica: se l'import di `normalize_media_type` in cima a `sql_summary.py` è `from app.metrics.insights import normalize_media_type`, estendilo a `from app.metrics.insights import normalize_media_type, normalize_country, normalize_gender`.)

- [ ] **Step 5: esporre nel summary** — in `sql_summary`, nel dict `out`, dopo `"media_type_breakdown": sql_media_type_breakdown(db, conds),` aggiungi:
```python
        "country_breakdown": sql_country_breakdown(db, conds),
        "gender_breakdown": sql_gender_breakdown(db, conds),
```

- [ ] **Step 6: `gender` in `_MENTION_COLUMNS`** — in `backend/app/api/analytics.py`, nella tupla `_MENTION_COLUMNS`, aggiungi `"gender"` (es. dopo `"domain"`):
```python
    "influencer_score", "domain", "gender", "is_duplicate",
```

- [ ] **Step 7: allineare l'oracolo di parità** — in `backend/tests/test_sql_summary.py::_oracle_full`:
  1. Aggiungi `country_breakdown, gender_breakdown` all'import da `app.metrics.insights`.
  2. Dopo `s["media_type_breakdown"] = media_type_breakdown(rows)` aggiungi:
```python
    s["country_breakdown"] = country_breakdown(rows)
    s["gender_breakdown"] = gender_breakdown(rows)
```

- [ ] **Step 8: esegui i test → passano**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest tests/test_geo_demografia.py tests/test_sql_summary.py -q`
Expected: PASS (nuovi + full_parity verde con le 2 chiavi).

- [ ] **Step 9: suite backend intera → verde**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest -q`
Expected: PASS.

- [ ] **Step 10: Commit**
```bash
cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight
git add backend/app/metrics/insights.py backend/app/metrics/sql_summary.py backend/app/api/analytics.py backend/tests/test_geo_demografia.py backend/tests/test_sql_summary.py
git commit -m "$(printf 'feat(analytics): breakdown geo (country) + demografia (gender) con copertura\n\nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>')"
```

---

### Task 2: frontend — tipi + RankedBarList.caption + CoveragePanel + Dashboard

**Files:**
- Modify: `frontend/src/api.ts`
- Modify: `frontend/src/components/dashboard/RankedBarList.tsx`
- Create: `frontend/src/components/dashboard/CoveragePanel.tsx`
- Modify: `frontend/src/components/dashboard/Dashboard.tsx`

**Interfaces:**
- Consumes: `summary.country_breakdown`/`gender_breakdown` (Task 1) di tipo `{items:{label,volume}[]; known; total}`.

- [ ] **Step 1: tipi** — in `frontend/src/api.ts`:
  1. Aggiungi (vicino agli altri tipi analytics):
```ts
export interface BreakdownItem { label: string; volume: number }
export interface CoverageBreakdown { items: BreakdownItem[]; known: number; total: number }
```
  2. In `AnalyticsSummary`, dopo `media_type_breakdown: { media_type: string; volume: number }[];`, aggiungi:
```ts
  country_breakdown: CoverageBreakdown;
  gender_breakdown: CoverageBreakdown;
```

- [ ] **Step 2: `RankedBarList.caption`** — in `frontend/src/components/dashboard/RankedBarList.tsx`:
  1. Firma: aggiungi `caption?: string`:
```tsx
export function RankedBarList({ title, hint, items, caption }: {
  title: string; hint: string; items: { label: string; volume: number }[]; caption?: string;
}) {
```
  2. Subito DOPO il blocco `{rest > 0 && (... )}` (il bottone "Mostra altri"), prima di `</CardContent>`, aggiungi:
```tsx
        {caption && <p className="mt-2 text-xs text-muted-foreground">{caption}</p>}
```

- [ ] **Step 3: `CoveragePanel`** — crea `frontend/src/components/dashboard/CoveragePanel.tsx`:
```tsx
import { CoverageBreakdown } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { InfoHint } from "./InfoHint";
import { RankedBarList } from "./RankedBarList";

export function CoveragePanel({ title, hint, breakdown, threshold = 15 }: {
  title: string; hint: string; breakdown: CoverageBreakdown; threshold?: number;
}) {
  const { items, known, total } = breakdown;
  const pct = total ? Math.round((known / total) * 100) : 0;
  if (pct < threshold) {
    return (
      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="flex items-center gap-1.5 text-sm font-medium">{title}<InfoHint text={hint} /></CardTitle>
        </CardHeader>
        <CardContent>
          <p className="text-sm text-muted-foreground">Dato insufficiente: solo {pct}% dei post ha il dato.</p>
        </CardContent>
      </Card>
    );
  }
  return <RankedBarList title={title} hint={hint} items={items} caption={`Copertura: ${pct}% dei post · "(sconosciuto)" escluso`} />;
}
```

- [ ] **Step 4: Dashboard** — in `frontend/src/components/dashboard/Dashboard.tsx`:
  1. Aggiungi l'import (accanto a `import { RankedBarList } from "./RankedBarList";`):
```tsx
import { CoveragePanel } from "./CoveragePanel";
```
  2. Subito DOPO il `</div>` che chiude la griglia Domini/Tipo media (la riga `</div>` dopo i due `<RankedBarList .../>`), aggiungi:
```tsx
      <div className="grid gap-4 md:grid-cols-2">
        <CoveragePanel title="Geo · Paese"
          hint="Paese dichiarato degli autori (dai metadati). Barre = n° post per paese; '(sconosciuto)' escluso. Sotto il 15% di copertura il dato è considerato non rappresentativo."
          breakdown={summary.country_breakdown} />
        <CoveragePanel title="Demografia · Genere"
          hint="Genere dichiarato degli autori (dai metadati). Barre = n° post per genere; '(sconosciuto)' escluso. Sotto il 15% di copertura il dato è considerato non rappresentativo."
          breakdown={summary.gender_breakdown} />
      </div>
```

- [ ] **Step 5: vitest + build**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/frontend && npx vitest run && npm run build`
Expected: test esistenti verdi + build OK (tsc: `CoverageBreakdown`, `CoveragePanel`, `RankedBarList.caption` tipati). (Nessun component-test: no jsdom.)

- [ ] **Step 6: Commit**
```bash
cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight
git add frontend/src/api.ts frontend/src/components/dashboard/RankedBarList.tsx frontend/src/components/dashboard/CoveragePanel.tsx frontend/src/components/dashboard/Dashboard.tsx
git commit -m "$(printf 'feat(dashboard): pannelli Geo e Demografia con gate di copertura\n\nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>')"
```

---

## Self-Review (compilata)
**Spec coverage:** helper+breakdown pure → Task 1 Step 3; mirror SQL → Step 4; summary keys → Step 5; `gender` in `_MENTION_COLUMNS` → Step 6; oracolo → Step 7; tipi → Task 2 Step 1; caption → Step 2; CoveragePanel (gate 15%) → Step 3; Dashboard → Step 4. Smoke Postgres nella verifica pre-merge.

**Placeholder scan:** ogni step ha codice completo e comandi con output atteso. Nessun TBD.

**Type consistency:** shape `{items:[{label,volume}],known,total}` identica su pura, SQL e frontend (`CoverageBreakdown`); `normalize_country`/`normalize_gender` condivisi pura↔SQL; `RankedBarList` accetta `items:{label,volume}[]` (già così per Domini/Tipo-media) + `caption?`; `CoveragePanel` passa `breakdown.items` a `RankedBarList`.

**Rischi:** (a) parità: SQL somma i conteggi del GROUP BY (raw) e normalizza in Python con lo stesso helper della pura; `total` (pura `len(rows)`) == `Σ vol` (SQL) sullo stesso insieme filtrato → byte-identico; **smoke Postgres obbligatorio** (nuovo GROUP BY). (b) `gender` in `_MENTION_COLUMNS` è indispensabile per l'oracolo (senza, `r.get("gender")`=None→tutti (sconosciuto)→parità fallisce); additivo per gli altri consumer di `_fetch_rows`. (c) `full_parity` non regredisce solo con l'update di `_oracle_full` (Step 7). (d) gate: `total==0`→`pct=0`<15→"insufficiente" (nessuna div-per-zero). (e) `RankedBarList.caption` è opzionale → Domini/Tipo-media (che non la passano) invariati.
