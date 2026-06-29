# Qualità autori & impatto — Implementation Plan (mini-ondata 1+3)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Escludere gli autori placeholder anonimizzati dal ranking influencer/top-autori e collassare i post promo duplicati single-autore (toggle), senza toccare canali/volume dei post né l'amplificazione multi-autore.

**Architecture:** Esclusione placeholder fatta in Python post-fetch nelle due funzioni autore (parità + Postgres-safe). Colonna derivata `Mention.is_duplicate` popolata da `mark_duplicates` (pura) all'ingest + backfill; un toggle `exclude_duplicates` (default true) filtra `is_duplicate IS NOT TRUE` riusando identico il plumbing di `exclude_spam`.

**Tech Stack:** FastAPI + SQLAlchemy 2.0 + Alembic + Polars (backend), React + TS + Vite (frontend), pytest + vitest.

## Global Constraints
- Numeri SEMPRE dal backend, MAI dall'LLM.
- Ogni aggregazione modificata ha **parità pure/SQL** testata (oracolo = pura su `_fetch_rows`) **+ smoke su Postgres reale** (`localhost:5432`, perché SQLite NON cattura la severità del GROUP BY/funzioni — bug già visto).
- `exclude_duplicates` default **true**, condizione `is_duplicate IS NOT TRUE` (NULL = non-duplicato → tenuto).
- Perf ~57k: aggregare in SQL; placeholder/duplicati filtrati senza materializzare `raw`.
- Backend `cd backend && .venv/bin/python -m pytest`. Frontend `cd frontend && npx vitest run` + `npm run build`. Suite backend parte da 289 verde.
- Trailer ESATTO: `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

## File Structure
- `backend/app/metrics/dedup.py` (NUOVO) — `norm_text`, `mark_duplicates`, `recompute_duplicates`.
- `backend/app/ai/themes.py` — riusa `norm_text` da dedup (rimuove il `_norm_text` locale).
- `backend/app/metrics/insights.py` — `_PLACEHOLDER_HANDLES`/`is_placeholder_handle` + esclusione in `top_influencers`/`enriched_top_authors`.
- `backend/app/metrics/sql_summary.py` — esclusione placeholder (Python post-fetch) in `sql_top_influencers`/`enriched_top_authors` SQL; `exclude_duplicates` in `_summary_where`/`sql_summary`.
- `backend/app/metrics/sql_indices.py` — `exclude_duplicates` in `sql_indices`.
- `backend/app/api/analytics.py` — `exclude_duplicates` in `_fetch_rows`, `_MENTION_COLUMNS += is_duplicate`, endpoint.
- `backend/app/api/themes.py` — `exclude_duplicates` negli endpoint temi.
- `backend/app/api/ingest.py` — chiama `recompute_duplicates` dopo il commit del confirm.
- `backend/app/models/mention.py` — colonna `is_duplicate`.
- `backend/alembic/versions/<rev>.py` + `backend/app/migrations_support.py` — migrazione + backfill.
- `frontend/src/api.ts`, `frontend/src/components/dashboard/Filters.tsx` — toggle + filtro.

---

### Task 1: Esclusione autori placeholder

**Files:**
- Modify: `backend/app/metrics/insights.py` (`top_influencers`, `enriched_top_authors`)
- Modify: `backend/app/metrics/sql_summary.py` (`sql_top_influencers`, `enriched_top_authors`)
- Test: `backend/tests/test_placeholder_authors.py` (nuovo)

**Interfaces:**
- Produces: `is_placeholder_handle(h: str | None) -> bool`; `top_influencers`/`enriched_top_authors` (pure+SQL) NON includono gli handle placeholder.

- [ ] **Step 1: Test** — `backend/tests/test_placeholder_authors.py`:
```python
from datetime import datetime, timezone
from sqlalchemy.orm import sessionmaker
from app.models import Mention, Project
from app.metrics.insights import is_placeholder_handle, top_influencers, enriched_top_authors
from app.metrics.sql_summary import sql_summary
from app.metrics.indices import DEFAULT_INDEX_CONFIG
from app.api.analytics import _fetch_rows

def test_is_placeholder_handle():
    for h in ["Instagram User", "instagram user", "Facebook User", "Anonymous", "", None, "(sconosciuto)"]:
        assert is_placeholder_handle(h) is True
    for h in ["GibelliRoberto", "Cookist", "mario.rossi"]:
        assert is_placeholder_handle(h) is False

def _seed(db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="P", org_id=db_org_id); s.add(p); s.flush()
        s.add_all([
            Mention(project_id=p.id, author_handle="Instagram User", influencer_score=10, sentiment=1.0, reach=5, published_at=datetime(2026,5,1,tzinfo=timezone.utc)),
            Mention(project_id=p.id, author_handle="Cookist", influencer_score=90, sentiment=1.0, reach=5, published_at=datetime(2026,5,1,tzinfo=timezone.utc)),
            Mention(project_id=p.id, author_handle="GibelliRoberto", sentiment=-1.0, reach=5, published_at=datetime(2026,5,1,tzinfo=timezone.utc)),
        ]); s.commit(); return p.id

def test_placeholder_excluded_parity(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    db = sessionmaker(bind=db_engine)()
    rows = _fetch_rows(db, pid, None, None, None)
    got = sql_summary(db, pid, None, None, None, DEFAULT_INDEX_CONFIG)
    assert got["top_influencers"] == top_influencers(rows)
    assert got["top_authors_enriched"] == enriched_top_authors(rows)
    handles = [a["author_handle"] for a in got["top_authors_enriched"]]
    assert "Instagram User" not in handles  # placeholder escluso
    assert "GibelliRoberto" in handles
    db.close()
```
> NB: verificare il nome esatto della chiave summary per i top autori arricchiti (`top_authors_enriched`); adattare l'asserzione alla chiave reale.

- [ ] **Step 2: Run, expect FAIL** — `.venv/bin/python -m pytest tests/test_placeholder_authors.py -v`.

- [ ] **Step 3: insights.py** — aggiungere in cima alle funzioni autore:
```python
_PLACEHOLDER_HANDLES = {
    "instagram user", "facebook user", "twitter user", "x user", "linkedin user",
    "youtube user", "tiktok user", "reddit user", "pinterest user", "anonymous", "(sconosciuto)",
}

def is_placeholder_handle(h: str | None) -> bool:
    return (h or "").strip().lower() in _PLACEHOLDER_HANDLES or not (h or "").strip()
```
In `top_influencers`: nel loop, dopo aver letto `h`, `if is_placeholder_handle(h): continue`. In `enriched_top_authors`: idem, saltare le righe con handle placeholder prima di aggregarle.

- [ ] **Step 4: sql_summary.py** — in `sql_top_influencers` e `enriched_top_authors` (SQL): dopo il fetch dei gruppi, FILTRARE in Python i gruppi con `is_placeholder_handle(r.h)` (import `is_placeholder_handle` da insights) PRIMA di costruire/ordinare l'output. (Filtro in Python = parità garantita + nessun rischio GROUP BY Postgres.) Per `enriched_top_authors` SQL: aggiungere il check nel ciclo che costruisce `authors`.

- [ ] **Step 5: Run, expect PASS** — `.venv/bin/python -m pytest tests/test_placeholder_authors.py -v` + full suite verde.

- [ ] **Step 6: Smoke Postgres** — confermare che summary non rompa su Postgres reale:
```bash
cd backend && DATABASE_URL="postgresql+psycopg://postgres:postgres@localhost:5432/research_insight" .venv/bin/python -c "
from sqlalchemy import create_engine; from sqlalchemy.orm import Session
from app.metrics.sql_summary import sql_summary; from app.metrics.indices import DEFAULT_INDEX_CONFIG
e=create_engine('postgresql+psycopg://postgres:postgres@localhost:5432/research_insight')
with Session(e) as db:
    s=sql_summary(db,44,None,None,None,DEFAULT_INDEX_CONFIG)
    print('OK influencers', len(s['top_influencers']), '— no Instagram User:', all(a['author_handle']!='Instagram User' for a in s['top_influencers']))
"
```
Atteso: stampa OK + `no Instagram User: True`.

- [ ] **Step 7: Commit**
```bash
git add backend/app/metrics/insights.py backend/app/metrics/sql_summary.py backend/tests/test_placeholder_authors.py
git commit -m "feat(autori): escludi handle placeholder anonimizzati da influencer/top-autori"
```

---

### Task 2: Modulo dedup + colonna is_duplicate

**Files:**
- Create: `backend/app/metrics/dedup.py`
- Modify: `backend/app/ai/themes.py` (usa `norm_text` da dedup)
- Modify: `backend/app/models/mention.py` (colonna `is_duplicate`)
- Test: `backend/tests/test_dedup.py` (nuovo)

**Interfaces:**
- Produces: `norm_text(t) -> str`; `mark_duplicates(rows, min_cluster=5) -> set[int]` (ids da marcare duplicati); `Mention.is_duplicate: bool | None`.
- Consumes (da themes): il vecchio `_norm_text` viene sostituito da `norm_text` importato.

- [ ] **Step 1: Test** — `backend/tests/test_dedup.py`:
```python
from app.metrics.dedup import norm_text, mark_duplicates

def test_norm_text():
    assert norm_text("  Ciao  MONDO http://x.it @tag ") == "ciao mondo"

def test_single_author_cluster_marked_all_but_first():
    rows = [{"id": i, "author_handle": "promo", "text": "compra ora sconto"} for i in range(1, 8)]  # 7 copie
    dups = mark_duplicates(rows, min_cluster=5)
    assert dups == {2, 3, 4, 5, 6, 7}   # prima (id=1) tenuta

def test_below_threshold_not_marked():
    rows = [{"id": i, "author_handle": "a", "text": "uguale"} for i in range(1, 4)]  # 3 < 5
    assert mark_duplicates(rows, min_cluster=5) == set()

def test_multi_author_same_text_preserved():
    rows = [{"id": i, "author_handle": f"u{i}", "text": "RT virale uguale"} for i in range(1, 9)]  # 8 autori diversi
    assert mark_duplicates(rows, min_cluster=5) == set()

def test_empty_text_never_marked():
    rows = [{"id": i, "author_handle": "a", "text": ""} for i in range(1, 9)]
    assert mark_duplicates(rows, min_cluster=5) == set()
```

- [ ] **Step 2: Run, expect FAIL** — `.venv/bin/python -m pytest tests/test_dedup.py -v` (ImportError).

- [ ] **Step 3: dedup.py** — `backend/app/metrics/dedup.py`:
```python
from __future__ import annotations
import re

_NORM_RE = re.compile(r"\s+")
_URL_RE = re.compile(r"https?://\S+|@\w+")


def norm_text(t: str | None) -> str:
    t = _URL_RE.sub("", (t or "").lower())
    return _NORM_RE.sub(" ", t).strip()


def mark_duplicates(rows: list[dict], min_cluster: int = 5) -> set[int]:
    """Ids da marcare is_duplicate=True: per ogni cluster (author_handle, norm_text(text))
    con >= min_cluster copie, tutte tranne la prima (ordine per id). Testo vuoto: ignorato.
    Multi-autore con stesso testo → cluster distinti di size 1 → mai marcati."""
    clusters: dict[tuple, list[int]] = {}
    for r in rows:
        key_text = norm_text(r.get("text"))
        if not key_text:
            continue
        key = ((r.get("author_handle") or "").strip().lower(), key_text)
        clusters.setdefault(key, []).append(int(r["id"]))
    dup: set[int] = set()
    for ids in clusters.values():
        if len(ids) >= min_cluster:
            dup.update(sorted(ids)[1:])   # tieni la prima
    return dup
```

- [ ] **Step 4: themes.py riusa norm_text** — in `app/ai/themes.py` rimuovere `_NORM_RE`/`_URL_RE`/`_norm_text` locali e importare `from app.metrics.dedup import norm_text`; sostituire la chiamata `_norm_text(...)` con `norm_text(...)`.

- [ ] **Step 5: Model** — in `backend/app/models/mention.py`, dopo `post_type`:
```python
    is_duplicate: Mapped[bool | None] = mapped_column(Boolean, default=None)
```
(`Boolean` già importato dopo l'ondata precedente; aggiungerlo se assente.)

- [ ] **Step 6: Run, expect PASS** — `.venv/bin/python -m pytest tests/test_dedup.py tests/test_theme_sample_dedup.py -v` (i temi devono restare verdi col nuovo import) + full suite verde.

- [ ] **Step 7: Commit**
```bash
git add backend/app/metrics/dedup.py backend/app/ai/themes.py backend/app/models/mention.py backend/tests/test_dedup.py
git commit -m "feat(dedup): modulo dedup (norm_text+mark_duplicates) + colonna is_duplicate"
```

---

### Task 3: Ricalcolo ingest + migrazione/backfill

**Files:**
- Modify: `backend/app/metrics/dedup.py` (`recompute_duplicates`)
- Modify: `backend/app/api/ingest.py` (chiamata dopo il commit del confirm, ~riga 223)
- Create: `backend/alembic/versions/<rev>_is_duplicate.py`
- Modify: `backend/app/migrations_support.py` (`backfill_is_duplicate`)
- Test: `backend/tests/test_dedup_backfill.py` (nuovo)

**Interfaces:**
- Consumes: `mark_duplicates` (Task 2), colonna `is_duplicate` (Task 2).
- Produces: `recompute_duplicates(db, project_id) -> int`; `backfill_is_duplicate(conn) -> int`; migrazione `<rev>` (down_revision `2720445a84fe`).

- [ ] **Step 1: Test** — `backend/tests/test_dedup_backfill.py`:
```python
from sqlalchemy import create_engine, text
from app.db import Base
from app import models  # noqa: F401
from app.migrations_support import backfill_is_duplicate

def _engine():
    e = create_engine("sqlite://"); Base.metadata.create_all(e); return e

def test_backfill_marks_single_author_cluster_idempotent():
    e = _engine()
    with e.begin() as c:
        c.execute(text("INSERT INTO organizations (name) VALUES ('O')"))
        c.execute(text("INSERT INTO projects (name, org_id) VALUES ('P', 1)"))
        for i in range(6):  # 6 copie stesso autore+testo (>=5)
            c.execute(text("INSERT INTO mentions (project_id, author_handle, text) VALUES (1,'promo','compra ora')"))
        c.execute(text("INSERT INTO mentions (project_id, author_handle, text) VALUES (1,'tizio','altro testo')"))
    with e.begin() as c:
        n1 = backfill_is_duplicate(c)
    with e.connect() as c:
        dups = c.execute(text("SELECT count(*) FROM mentions WHERE is_duplicate IS TRUE")).scalar()
        kept = c.execute(text("SELECT count(*) FROM mentions WHERE is_duplicate IS NOT TRUE")).scalar()
    assert dups == 5 and kept == 2   # 6 copie → 5 duplicate + 1 tenuta; +1 testo unico
    with e.begin() as c:
        n2 = backfill_is_duplicate(c)
    assert n1 == 5 and n2 == 5   # idempotente nel RISULTATO (ricalcolo deterministico)
```

- [ ] **Step 2: Run, expect FAIL** — `.venv/bin/python -m pytest tests/test_dedup_backfill.py -v`.

- [ ] **Step 3: recompute_duplicates** — in `app/metrics/dedup.py`:
```python
def recompute_duplicates(db, project_id: int) -> int:
    """Ricalcola is_duplicate per tutte le mention del progetto. Ritorna n. marcate True."""
    from app.models import Mention
    rows = [{"id": m.id, "author_handle": m.author_handle, "text": m.text}
            for m in db.query(Mention.id, Mention.author_handle, Mention.text)
                       .filter(Mention.project_id == project_id).all()]
    dup = mark_duplicates(rows)
    db.query(Mention).filter(Mention.project_id == project_id).update(
        {Mention.is_duplicate: False}, synchronize_session=False)
    if dup:
        db.query(Mention).filter(Mention.id.in_(dup)).update(
            {Mention.is_duplicate: True}, synchronize_session=False)
    db.commit()
    return len(dup)
```

- [ ] **Step 4: backfill (raw SQL, SQLite/PG)** — in `app/migrations_support.py`:
```python
def backfill_is_duplicate(conn, min_cluster: int = 5) -> int:
    from app.metrics.dedup import mark_duplicates
    pids = [r[0] for r in conn.execute(text("SELECT id FROM projects")).fetchall()]
    total = 0
    conn.execute(text("UPDATE mentions SET is_duplicate = 0"))
    for pid in pids:
        rows = [{"id": r[0], "author_handle": r[1], "text": r[2]} for r in conn.execute(
            text("SELECT id, author_handle, text FROM mentions WHERE project_id=:p"), {"p": pid}).fetchall()]
        dup = mark_duplicates(rows, min_cluster=min_cluster)
        for mid in dup:
            conn.execute(text("UPDATE mentions SET is_duplicate = 1 WHERE id=:i"), {"i": mid})
        total += len(dup)
    return total
```

- [ ] **Step 5: Ingest confirm** — in `app/api/ingest.py`, nel confirm DOPO `db.commit()` (~riga 223), prima del return aggiungere:
```python
    from app.metrics.dedup import recompute_duplicates
    recompute_duplicates(db, project_id)
```

- [ ] **Step 6: Migrazione** — `.venv/bin/alembic revision -m "is_duplicate"` poi nel file:
```python
down_revision = "2720445a84fe"

def upgrade():
    op.add_column("mentions", sa.Column("is_duplicate", sa.Boolean(), nullable=True))
    from app.migrations_support import backfill_is_duplicate
    backfill_is_duplicate(op.get_bind())

def downgrade():
    op.drop_column("mentions", "is_duplicate")
```

- [ ] **Step 7: Run, expect PASS** — `.venv/bin/python -m pytest tests/test_dedup_backfill.py -v` + full suite verde.

- [ ] **Step 8: Commit**
```bash
git add backend/app/metrics/dedup.py backend/app/api/ingest.py backend/alembic/versions backend/app/migrations_support.py backend/tests/test_dedup_backfill.py
git commit -m "feat(dedup): ricalcolo is_duplicate all'ingest + migrazione/backfill"
```

---

### Task 4: Toggle exclude_duplicates (backend)

**Files:**
- Modify: `backend/app/metrics/sql_summary.py` (`_summary_where`, `sql_summary`), `backend/app/metrics/sql_indices.py` (`sql_indices`), `backend/app/api/analytics.py` (`_fetch_rows`, `_MENTION_COLUMNS`, endpoint), `backend/app/api/themes.py` (endpoint)
- Test: `backend/tests/test_exclude_duplicates.py` (nuovo)

**Interfaces:**
- Produces: `exclude_duplicates=True` in `_summary_where`/`_fetch_rows`/`sql_summary`/`sql_indices` + `exclude_duplicates: bool = Query(True)` negli endpoint; `is_duplicate` in `_MENTION_COLUMNS`.

- [ ] **Step 1: Test** — `backend/tests/test_exclude_duplicates.py`:
```python
from datetime import datetime, timezone
from sqlalchemy.orm import sessionmaker
from app.models import Mention, Project
from app.metrics.sql_summary import sql_summary
from app.metrics.indices import DEFAULT_INDEX_CONFIG

def _seed(db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="P", org_id=db_org_id); s.add(p); s.flush()
        s.add_all([
            Mention(project_id=p.id, channel="x", sentiment=1.0, is_duplicate=False, text="vero", published_at=datetime(2026,5,1,tzinfo=timezone.utc)),
            Mention(project_id=p.id, channel="x", sentiment=1.0, is_duplicate=True, text="promo", published_at=datetime(2026,5,1,tzinfo=timezone.utc)),
            Mention(project_id=p.id, channel="x", sentiment=0.0, is_duplicate=None, text="nullo", published_at=datetime(2026,5,1,tzinfo=timezone.utc)),
        ]); s.commit(); return p.id

def test_exclude_duplicates_default_drops_dup_keeps_null(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    db = sessionmaker(bind=db_engine)()
    on = sql_summary(db, pid, None, None, None, DEFAULT_INDEX_CONFIG, exclude_duplicates=True)
    off = sql_summary(db, pid, None, None, None, DEFAULT_INDEX_CONFIG, exclude_duplicates=False)
    assert on["total_mentions"] == 2   # duplicato escluso, NULL tenuto
    assert off["total_mentions"] == 3
    db.close()
```

- [ ] **Step 2: Run, expect FAIL** (TypeError unexpected kwarg).

- [ ] **Step 3: Thread come exclude_spam** — replica ESATTAMENTE il pattern già esistente di `exclude_spam` (è il modello):
  - `_summary_where(project_id, frm, to, channel, exclude_spam=True, exclude_duplicates=True)` → aggiunge `Mention.is_duplicate.isnot(True)` quando `exclude_duplicates`.
  - `sql_summary(..., exclude_spam=True, exclude_duplicates=True)` passa entrambi a `_summary_where`.
  - `sql_indices(..., exclude_spam=True, exclude_duplicates=True)` passa entrambi alle DUE `_summary_where` (current + prev).
  - `_fetch_rows(..., exclude_spam=True, exclude_duplicates=True)` aggiunge `stmt.where(Mention.is_duplicate.isnot(True))`; aggiungere `"is_duplicate"` a `_MENTION_COLUMNS`.
  - Endpoint `analytics_summary`/`analytics_wordcloud`/`analytics_indices` + temi `generate_themes`/`get_themes`(+prev)/`theme_mentions`: aggiungere `exclude_duplicates: bool = Query(True)` e propagarlo accanto a `exclude_spam`.
  - Mantenere i default a True per non rompere i ~289 test esistenti.

- [ ] **Step 4: Run, expect PASS** + full suite verde.

- [ ] **Step 5: Smoke Postgres** (lezione GROUP BY):
```bash
cd backend && DATABASE_URL="postgresql+psycopg://postgres:postgres@localhost:5432/research_insight" .venv/bin/python -c "
from sqlalchemy import create_engine; from sqlalchemy.orm import Session
from app.metrics.sql_summary import sql_summary; from app.metrics.sql_indices import sql_indices; from app.metrics.indices import DEFAULT_INDEX_CONFIG
e=create_engine('postgresql+psycopg://postgres:postgres@localhost:5432/research_insight')
with Session(e) as db:
    a=sql_summary(db,44,None,None,None,DEFAULT_INDEX_CONFIG,exclude_duplicates=True)['total_mentions']
    b=sql_summary(db,44,None,None,None,DEFAULT_INDEX_CONFIG,exclude_duplicates=False)['total_mentions']
    print('OK total con-dup-esclusi',a,'vs grezzo',b,'(a<=b atteso)'); sql_indices(db,44,None,None,None,DEFAULT_INDEX_CONFIG)
"
```
Atteso: `a <= b` (i duplicati BIOFFICINA/Consulta vengono esclusi) senza errori.

- [ ] **Step 6: Commit**
```bash
git add backend/app/metrics/sql_summary.py backend/app/metrics/sql_indices.py backend/app/api/analytics.py backend/app/api/themes.py backend/tests/test_exclude_duplicates.py
git commit -m "feat(analytics): toggle exclude_duplicates (default on) come exclude_spam"
```

---

### Task 5: Frontend — toggle "Escludi promo/duplicati"

**Files:**
- Modify: `frontend/src/api.ts` (`AnalyticsFilters` + `qs`), `frontend/src/components/dashboard/Filters.tsx`
- Test: `frontend/src/api.test.ts`

**Interfaces:**
- Consumes: endpoint con `exclude_duplicates` (Task 4).
- Produces: `AnalyticsFilters.exclude_duplicates?: boolean`; toggle nel pannello filtri.

- [ ] **Step 1: Test** — in `api.test.ts`:
```typescript
test("getAnalyticsSummary includes exclude_duplicates=false when disabled", async () => {
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify({}), { status: 200, headers: { "Content-Type": "application/json" } }));
  await getAnalyticsSummary(1, { exclude_duplicates: false });
  expect(spy.mock.calls[0][0]).toContain("exclude_duplicates=false");
});
```

- [ ] **Step 2: api.ts** — `AnalyticsFilters` += `exclude_duplicates?: boolean`; in `qs(...)` += `if (filters.exclude_duplicates === false) p.set("exclude_duplicates", "false");`.

- [ ] **Step 3: Filters.tsx** — secondo checkbox "Escludi promo/duplicati" accanto a "Escludi spam": `checked={value.exclude_duplicates !== false}` (default ON), `onChange={(e) => onChange({ ...value, exclude_duplicates: e.target.checked })}`. Stesso stile del toggle spam.

- [ ] **Step 4: Run** — `cd frontend && npx vitest run && npm run build` verde.

- [ ] **Step 5: Commit**
```bash
git add frontend/src/
git commit -m "feat(ui): toggle escludi promo/duplicati"
```

---

## Self-Review (compilata)
**Spec coverage:** §1 placeholder → Task 1; §2 is_duplicate/mark_duplicates → Task 2 + ricalcolo/backfill Task 3; §3 toggle exclude_duplicates → Task 4 (backend) + Task 5 (frontend); migrazione → Task 3; testing parità+Postgres → step di smoke in Task 1/4 + parità in Task 1/4, mark_duplicates unit Task 2, backfill Task 3, frontend Task 5. Rimandati (#2 metrica influencer, #4 engagement-weighted) NON in alcun task ✓.

**Placeholder scan:** codice completo sui pezzi puri/critici (is_placeholder_handle, norm_text, mark_duplicates, recompute_duplicates, backfill, migrazione, _summary_where/_fetch_rows thread); il mirror SQL del filtro placeholder (Task 1 step 4) e il threading exclude_duplicate (Task 4 step 3) sono descritti come "replica ESATTA del pattern exclude_spam esistente" con i call-site enumerati (l'oracolo di parità + lo smoke Postgres sono la rete). Nessun "TODO/TBD".

**Type consistency:** `is_duplicate` (bool) coerente model↔backfill↔filtro↔_MENTION_COLUMNS; `exclude_duplicates` (default true) coerente backend↔frontend; `is_placeholder_handle`/`norm_text`/`mark_duplicates` firme coerenti tra i task; `recompute_duplicates(db, project_id)` usato in ingest.

**Rischio #1 (Postgres):** il filtro placeholder è fatto in Python post-fetch (no GROUP BY su espressioni) e exclude_duplicates è un semplice `WHERE is_duplicate IS NOT TRUE` → entrambi Postgres-safe; gli step di smoke su :5432 in Task 1 e 4 lo verificano esplicitamente.
**Nota coordinamento:** Task 4 aggiunge `is_duplicate` a `_MENTION_COLUMNS` (che già contiene spam/influencer_score/domain) — MERGE, non sovrascrittura. `_summary_where` ha già `exclude_spam`: aggiungere `exclude_duplicates` ACCANTO, non al posto.
