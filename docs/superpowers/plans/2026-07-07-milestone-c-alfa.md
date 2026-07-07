# Milestone C-alfa — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Il match tema→mention diventa una tabella materializzata (da minuti a secondi anche la prima volta su Temi/momentum/rete/contesti picchi), la sezione Temi entra in cache, la pagina Dati aggancia un indice dedicato.

**Architecture:** Nuova tabella `mention_theme` scritta SEMPRE da `assign_themes` (l'oracolo, invariato) in 3 momenti: generazione temi (rebuild), confirm (append incrementale), self-heal pigro nel loader (guardia doppio marker `tax_ref` + `assignments_data_ver`). I consumer ricevono un **kwarg opzionale `assignments`** (additivo, default None = comportamento attuale): quando presente usano `assign_from_store` (mirror puro di assign_themes che appende gli **stessi oggetti riga** — theme_network dipende dall'identità `id(r)`).

**Tech Stack:** SQLAlchemy/Alembic (migrazione additiva), pattern `panel_cache` esistente. Nessuna dipendenza nuova.

## Global Constraints
- **`assign_themes` NON cambia** (oracolo; resta il motore live di brand-filter/brand-comparison, fuori scope).
- I kwarg nuovi sono TUTTI opzionali con default None → ogni chiamante esistente non elencato resta byte-identico.
- Fast-path SOLO se `assignments is not None` E le righe hanno la chiave `"id"` (guardia al call-site; altrimenti fallback live).
- `append_assignments` NON appende se gli assignments correnti sono già invalidi (marker disallineato) → lascia il marker rotto e sarà il self-heal a fare il rebuild completo (mai marker valido con buchi).
- Migrazione ADDITIVA, catena `i9d0e1f2a3b4 → j0e1f2a3b4c5`. L'indice C5 (`DESC NULLS LAST`) è **Postgres-only con guardia dialetto** e SENZA mirror `__table_args__` (SQLite non supporta NULLS LAST nel DDL degli indici → il mirror romperebbe `create_all` nei test; commento nel modello).
- Parità sacra: per ogni consumer, risposta col fast-path == risposta col match live, **full-body**.
- **SMOKE POSTGRES OBBLIGATORIO** (migrazione su DB vergine + parità + nuovi SELECT).
- Commit due `-m`. Trailer ESATTO: `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

## File Structure
- `backend/alembic/versions/j0e1f2a3b4c5_mention_theme_store.py` — nuova.
- `backend/app/models/mention_theme.py` — nuovo; `backend/app/models/__init__.py` — export; `backend/app/models/project_themes.py` — colonna marker.
- `backend/app/metrics/theme_store.py` — nuovo (assign_from_store, load, rebuild, append).
- `backend/app/api/themes.py` — wiring generate + fast-path get_themes + (Task 3) cache.
- `backend/app/api/ingest.py:259-261` — append post-commit.
- `backend/app/metrics/themes.py` (`theme_breakdown`, `theme_network`, `peak_detail`), `backend/app/metrics/sql_summary.py` (`_top_theme` + 3 chiamanti + 2 peak context), `backend/app/api/analytics.py` (momentum, theme-network endpoint) — kwarg opzionale.
- Test: `backend/tests/test_theme_store.py` (nuovo), `backend/tests/test_theme_store_parity.py` (nuovo), append a `test_themes_api.py`.

---

### Task 1: Migrazione + `theme_store` + scritture (generate/confirm/self-heal)

**Files:**
- Create: `backend/alembic/versions/j0e1f2a3b4c5_mention_theme_store.py`, `backend/app/models/mention_theme.py`, `backend/app/metrics/theme_store.py`
- Modify: `backend/app/models/project_themes.py` (+1 colonna), `backend/app/models/__init__.py` (+export), `backend/app/api/themes.py` (generate, :62-66), `backend/app/api/ingest.py` (:259-261)
- Test: `backend/tests/test_theme_store.py` (nuovo)

**Interfaces:**
- Consumes: `assign_themes(rows, taxonomy) -> (by_theme: dict[str, list[dict]], classified: int)` (themes.py:54, INVARIATO); `_latest_taxonomy(db, pid)` (api/themes.py:23); `_INSERT_BATCH=1000` pattern.
- Produces (per Task 2/3):
  - `assign_from_store(rows: list[dict], taxonomy: list[dict], assignments: dict[int, list[str]]) -> tuple[dict[str, list[dict]], int]` (puro, stesso shape/ordine/oggetti di assign_themes);
  - `load_theme_assignments(db, project_id) -> dict[int, list[str]] | None` (None se niente taxonomy; self-heal se stantio);
  - `rebuild_assignments(db, project_id, taxonomy, tax_row) -> dict[int, list[str]]`;
  - `append_assignments(db, project_id, dataset_ids: list[int]) -> None`.

- [ ] **Step 1: Modello + migrazione**

`backend/app/models/mention_theme.py`:
```python
from sqlalchemy import ForeignKey, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class MentionTheme(Base):
    """Assegnazione materializzata tema->mention.

    Scritta SEMPRE dall'oracolo assign_themes (generazione temi, append al
    confirm, self-heal del loader): parita' per costruzione. tax_ref = id della
    riga ProjectThemes usata al popolamento (marker staleness)."""
    __tablename__ = "mention_theme"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    mention_id: Mapped[int] = mapped_column(ForeignKey("mentions.id", ondelete="CASCADE"), index=True)
    theme_id: Mapped[str] = mapped_column(Text)
    tax_ref: Mapped[int] = mapped_column(Integer)
```
In `project_themes.py` aggiungi:
```python
    # count(Mention) del progetto al momento del popolamento assignments (marker
    # staleness del theme_store; None = assignments mai popolati per questa taxonomy)
    assignments_data_ver: Mapped[int | None] = mapped_column(Integer, default=None)
```
Export `MentionTheme` in `app/models/__init__.py` (accanto agli altri).

Migrazione `j0e1f2a3b4c5_mention_theme_store.py` (`down_revision = "i9d0e1f2a3b4"`):
```python
def upgrade() -> None:
    op.create_table(
        "mention_theme",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("mention_id", sa.Integer(), sa.ForeignKey("mentions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("theme_id", sa.Text(), nullable=False),
        sa.Column("tax_ref", sa.Integer(), nullable=False),
    )
    op.create_index("ix_mention_theme_project_id", "mention_theme", ["project_id"])
    op.create_index("ix_mention_theme_mention_id", "mention_theme", ["mention_id"])
    op.create_index("ix_mention_theme_project_theme", "mention_theme", ["project_id", "theme_id"])
    op.add_column("project_themes", sa.Column("assignments_data_ver", sa.Integer(), nullable=True))
    # C5: indice per l'ORDER BY della pagina Dati (published_at DESC NULLS LAST, id DESC).
    # Postgres-only: SQLite non supporta NULLS LAST nel DDL degli indici (i test
    # SQLite usano create_all senza questo indice; nessun mirror __table_args__).
    if op.get_bind().dialect.name == "postgresql":
        op.execute(
            "CREATE INDEX ix_mentions_project_published_desc ON mentions "
            "(project_id, published_at DESC NULLS LAST, id DESC)"
        )


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP INDEX IF EXISTS ix_mentions_project_published_desc")
    op.drop_column("project_themes", "assignments_data_ver")
    op.drop_index("ix_mention_theme_project_theme", table_name="mention_theme")
    op.drop_index("ix_mention_theme_mention_id", table_name="mention_theme")
    op.drop_index("ix_mention_theme_project_id", table_name="mention_theme")
    op.drop_table("mention_theme")
```

- [ ] **Step 2: `theme_store.py`**

```python
"""Assegnazioni tema->mention materializzate (tabella mention_theme).

L'ORACOLO resta assign_themes: questo modulo lo esegue e ne persiste l'output
(generazione temi, append al confirm, self-heal), poi i consumer ricostruiscono
by_theme dalla mappa con assign_from_store (stessi oggetti riga, stesso ordine,
stesso shape) -> parita' per costruzione.
"""
from __future__ import annotations

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.metrics.themes import assign_themes
from app.models import Mention, MentionTheme, ProjectThemes

_BATCH = 1000


def assign_from_store(rows: list[dict], taxonomy: list[dict],
                      assignments: dict[int, list[str]]) -> tuple[dict[str, list[dict]], int]:
    """Mirror puro di assign_themes a partire dalla mappa materializzata.

    Appende gli STESSI oggetti riga (theme_network usa id(r) per la
    co-occorrenza) nell'ordine di iterazione delle rows, come l'oracolo."""
    by_theme: dict[str, list[dict]] = {t["id"]: [] for t in taxonomy}
    classified = 0
    for r in rows:
        matched = False
        for tid in assignments.get(r["id"], ()):
            bucket = by_theme.get(tid)
            if bucket is not None:
                bucket.append(r)
                matched = True
        if matched:
            classified += 1
    return by_theme, classified


def _mention_count(db: Session, project_id: int) -> int:
    return db.query(func.count(Mention.id)).filter(Mention.project_id == project_id).scalar() or 0


def _latest_tax_row(db: Session, project_id: int) -> ProjectThemes | None:
    return (db.query(ProjectThemes).filter(ProjectThemes.project_id == project_id)
            .order_by(ProjectThemes.created_at.desc(), ProjectThemes.id.desc()).first())


def _match_rows(db: Session, project_id: int, taxonomy: list[dict],
                mention_ids: list[int] | None = None) -> dict[int, list[str]]:
    """Esegue l'oracolo su (id, text) e ritorna {mention_id: [theme_id,...]}."""
    stmt = select(Mention.id, Mention.text).where(Mention.project_id == project_id)
    if mention_ids is not None:
        stmt = stmt.where(Mention.id.in_(mention_ids))
    rows = [{"id": i, "text": t} for i, t in db.execute(stmt)]
    by_theme, _ = assign_themes(rows, taxonomy)
    out: dict[int, list[str]] = {}
    for tid, trows in by_theme.items():
        for r in trows:
            out.setdefault(r["id"], []).append(tid)
    return out


def _write(db: Session, project_id: int, mapping: dict[int, list[str]], tax_ref: int) -> None:
    payload = [{"project_id": project_id, "mention_id": mid, "theme_id": tid, "tax_ref": tax_ref}
               for mid, tids in mapping.items() for tid in tids]
    for i in range(0, len(payload), _BATCH):
        db.bulk_insert_mappings(MentionTheme, payload[i:i + _BATCH])


def rebuild_assignments(db: Session, project_id: int, taxonomy: list[dict],
                        tax_row: ProjectThemes) -> dict[int, list[str]]:
    """Rebuild completo: DELETE + match integrale + marker. Committa."""
    db.execute(delete(MentionTheme).where(MentionTheme.project_id == project_id))
    mapping = _match_rows(db, project_id, taxonomy)
    _write(db, project_id, mapping, tax_row.id)
    tax_row.assignments_data_ver = _mention_count(db, project_id)
    db.add(tax_row)
    db.commit()
    return mapping


def load_theme_assignments(db: Session, project_id: int) -> dict[int, list[str]] | None:
    """None se il progetto non ha taxonomy. Self-heal se assente/stantio."""
    tax_row = _latest_tax_row(db, project_id)
    if tax_row is None:
        return None
    current = _mention_count(db, project_id)
    if tax_row.assignments_data_ver == current:
        pairs = db.execute(
            select(MentionTheme.mention_id, MentionTheme.theme_id)
            .where(MentionTheme.project_id == project_id, MentionTheme.tax_ref == tax_row.id)
        )
        out: dict[int, list[str]] = {}
        for mid, tid in pairs:
            out.setdefault(mid, []).append(tid)
        return out
    return rebuild_assignments(db, project_id, tax_row.themes, tax_row)


def append_assignments(db: Session, project_id: int, dataset_ids: list[int]) -> None:
    """Append incrementale al confirm (post-commit). No-op senza taxonomy.

    Se gli assignments correnti sono GIA' invalidi non appende (lascerebbe un
    marker valido con buchi): il self-heal fara' il rebuild completo."""
    tax_row = _latest_tax_row(db, project_id)
    if tax_row is None or not dataset_ids:
        return
    new_ids = [i for (i,) in db.execute(
        select(Mention.id).where(Mention.project_id == project_id,
                                 Mention.dataset_id.in_(dataset_ids)))]
    if not new_ids:
        return
    expected_before = _mention_count(db, project_id) - len(new_ids)
    if tax_row.assignments_data_ver != expected_before:
        return  # gia' stantio: rebuild al prossimo load
    mapping = _match_rows(db, project_id, tax_row.themes, mention_ids=new_ids)
    _write(db, project_id, mapping, tax_row.id)
    tax_row.assignments_data_ver = expected_before + len(new_ids)
    db.add(tax_row)
    db.commit()
```

- [ ] **Step 3: wiring generate + confirm**

(a) `backend/app/api/themes.py`, in `generate_themes` dopo `db.add(row); db.commit(); db.refresh(row)` (:62-66):
```python
    from app.metrics.theme_store import rebuild_assignments
    rebuild_assignments(db, project_id, taxonomy, row)
```
(b) `backend/app/api/ingest.py`, dopo `recompute_duplicates(db, project_id)` (:260) — raccogli PRIMA gli id dei dataset confermati con status "done" (nel loop: `done_dataset_ids.append(ds.id)` accanto a `ds.status = "done"`):
```python
    from app.metrics.theme_store import append_assignments
    append_assignments(db, project_id, done_dataset_ids)
```

- [ ] **Step 4: test (`backend/tests/test_theme_store.py`)**

Riusa i pattern: seed `Project`/`Mention` via sessionmaker (come test_momentum), taxonomy via `ProjectThemes(project_id=..., themes=[{"id","name","description","keywords"}...])` (test_themes_metrics.py:10), generate via `client.post(f"/projects/{pid}/themes/generate")` (FakeThemeGenerator in conftest: temi "consegne"/"prezzi" con keyword consegna/spedizione/ritardo/prezzo/costo/caro):

```python
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

import app.metrics.theme_store as store_mod
from app.metrics.theme_store import assign_from_store, load_theme_assignments
from app.metrics.themes import assign_themes
from app.models import Mention, MentionTheme, Project, ProjectThemes

TAX = [{"id": "a", "name": "A", "description": "", "keywords": ["consegna"]},
       {"id": "b", "name": "B", "description": "", "keywords": ["prezzo"]}]


def _seed(db_engine, org_id, texts):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="Store", org_id=org_id)
        s.add(p); s.flush()
        for i, t in enumerate(texts):
            s.add(Mention(project_id=p.id, text=t, author_handle=f"@u{i}", url=f"http://x/{i}",
                          sentiment=0.5, channel="tw",
                          published_at=datetime(2026, 1, 10 + i, tzinfo=timezone.utc)))
        s.commit()
        return p.id


def _add_taxonomy(db_engine, pid, themes=TAX):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        s.add(ProjectThemes(project_id=pid, themes=themes, sample_size=1, model="m"))
        s.commit()


def _counting_assign(monkeypatch):
    calls = {"n": 0}
    real = store_mod.assign_themes

    def wrapper(rows, taxonomy):
        calls["n"] += 1
        return real(rows, taxonomy)

    monkeypatch.setattr(store_mod, "assign_themes", wrapper)
    return calls


def test_assign_from_store_mirrors_oracle():
    rows = [{"id": 1, "text": "la consegna e' in ritardo"},
            {"id": 2, "text": "prezzo alto e consegna lenta"},
            {"id": 3, "text": "nulla di rilevante"}]
    by_live, cls_live = assign_themes(rows, TAX)
    mapping = {1: ["a"], 2: ["a", "b"]}
    by_store, cls_store = assign_from_store(rows, TAX, mapping)
    assert cls_store == cls_live
    assert {k: [r["id"] for r in v] for k, v in by_store.items()} == \
           {k: [r["id"] for r in v] for k, v in by_live.items()}
    assert by_store["a"][0] is rows[0]  # STESSI oggetti (identita', serve a theme_network)


def test_load_returns_none_without_taxonomy(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id, ["consegna ok"])
    S = sessionmaker(bind=db_engine)
    with S() as s:
        assert load_theme_assignments(s, pid) is None


def test_self_heal_populates_once(client, db_engine, db_org_id, monkeypatch):
    pid = _seed(db_engine, db_org_id, ["la consegna tarda", "prezzo caro", "altro"])
    _add_taxonomy(db_engine, pid)
    calls = _counting_assign(monkeypatch)
    S = sessionmaker(bind=db_engine)
    with S() as s:
        m1 = load_theme_assignments(s, pid)   # tabella vuota -> self-heal
        assert calls["n"] == 1
        assert m1 and set(m1.keys())          # qualcosa e' stato abbinato
    with S() as s:
        m2 = load_theme_assignments(s, pid)   # marker valido -> lettura pura
        assert calls["n"] == 1
        assert m2 == m1


def test_stale_marker_triggers_rebuild(client, db_engine, db_org_id, monkeypatch):
    pid = _seed(db_engine, db_org_id, ["la consegna tarda"])
    _add_taxonomy(db_engine, pid)
    S = sessionmaker(bind=db_engine)
    with S() as s:
        load_theme_assignments(s, pid)
    # nuova mention SENZA append -> count cambia -> marker disallineato
    with S() as s:
        p_count = s.query(func.count(Mention.id)).filter(Mention.project_id == pid).scalar()
        s.add(Mention(project_id=pid, text="altra consegna", author_handle="@z", url="http://x/z",
                      sentiment=0.1, channel="tw",
                      published_at=datetime(2026, 2, 1, tzinfo=timezone.utc)))
        s.commit()
    calls = _counting_assign(monkeypatch)
    with S() as s:
        m = load_theme_assignments(s, pid)
        assert calls["n"] == 1                # rebuild completo
        assert len(m) == 2                     # entrambe le mention con "consegna"


def test_generate_populates_store(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id, ["consegna in ritardo oggi", "il prezzo e' caro"])
    r = client.post(f"/projects/{pid}/themes/generate")
    assert r.status_code == 200
    S = sessionmaker(bind=db_engine)
    with S() as s:
        n = s.query(func.count(MentionTheme.id)).filter(MentionTheme.project_id == pid).scalar()
        assert n >= 2                          # consegne+prezzi matchano
        tax = s.query(ProjectThemes).filter_by(project_id=pid).one()
        assert tax.assignments_data_ver == 2


def test_confirm_appends_incrementally(client, db_engine, db_org_id, monkeypatch):
    import io
    pid = _seed(db_engine, db_org_id, ["la consegna tarda"])
    _add_taxonomy(db_engine, pid)
    S = sessionmaker(bind=db_engine)
    with S() as s:
        load_theme_assignments(s, pid)         # popola (marker=1)
    calls = _counting_assign(monkeypatch)
    csv = b"Author,Message,Date\n@n1,consegna pessima,2026-03-01\n@n2,prezzo ok,2026-03-02\n"
    prev = client.post(f"/projects/{pid}/ingest/preview",
                       files={"files": ("f.csv", io.BytesIO(csv), "text/csv")}).json()
    fp = prev["files"][0]
    mapping = {c["column"]: c["canonical_field"] for c in fp["proposed_mapping"] if c["canonical_field"]}
    r = client.post(f"/projects/{pid}/ingest/confirm",
                    json={"upload_id": prev["upload_id"],
                          "files": [{"dataset_id": fp["dataset_id"], "mapping": mapping, "source_tool": None}]})
    assert r.status_code == 200
    assert calls["n"] == 1                     # UN match incrementale (solo righe nuove)
    with S() as s:
        tax = s.query(ProjectThemes).filter_by(project_id=pid).one()
        assert tax.assignments_data_ver == 3   # 1 + 2 nuove
        m = load_theme_assignments(s, pid)
        assert calls["n"] == 1                 # niente rebuild: append valido
        assert len(m) == 3                     # consegna×2 + prezzo


def test_append_skips_when_already_stale(client, db_engine, db_org_id, monkeypatch):
    from app.metrics.theme_store import append_assignments
    pid = _seed(db_engine, db_org_id, ["la consegna tarda"])
    _add_taxonomy(db_engine, pid)              # marker None = mai popolato -> "stantio"
    S = sessionmaker(bind=db_engine)
    calls = _counting_assign(monkeypatch)
    with S() as s:
        ds_ids = [d for (d,) in s.execute(select(Mention.dataset_id).where(Mention.project_id == pid)) if d]
        append_assignments(s, pid, ds_ids or [999])
        assert calls["n"] == 0                 # non appende su stato invalido
```

Run: `cd backend && .venv/bin/python -m pytest tests/test_theme_store.py -o addopts="" -q` (RED prima dell'implementazione: ImportError; GREEN dopo). Poi full suite (`.venv/bin/python -m pytest -o addopts="" -q`).

- [ ] **Step 5: Commit**

```bash
git add backend/alembic/versions/j0e1f2a3b4c5_mention_theme_store.py backend/app/models/mention_theme.py backend/app/models/project_themes.py backend/app/models/__init__.py backend/app/metrics/theme_store.py backend/app/api/themes.py backend/app/api/ingest.py backend/tests/test_theme_store.py
git commit -m 'feat(themes): tabella mention_theme materializzata (rebuild/append/self-heal)' -m 'Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>'
```

---

### Task 2: Fast-path nei 5 consumer + parità

**Files:**
- Modify: `backend/app/metrics/themes.py` (`theme_breakdown` :131, `theme_network` :180, `peak_detail` :245, `interaction_peak`), `backend/app/metrics/sql_summary.py` (`_top_theme` :357, `_weekly_extremes` :408, `_sentiment_extremes` :484, `_enrich_peaks_with_theme` :644, `sql_summary` :691, `interaction_peak_context` :460, `sentiment_peak_context` :470), `backend/app/api/themes.py` (get_themes), `backend/app/api/analytics.py` (momentum :338-353, theme-network :293-322)
- Test: `backend/tests/test_theme_store_parity.py` (nuovo)

**Interfaces:**
- Consumes: `load_theme_assignments(db, pid) -> dict | None`, `assign_from_store(rows, taxonomy, assignments)` (Task 1).
- Produces: kwarg opzionale `assignments: dict[int, list[str]] | None = None` su: `theme_breakdown`, `theme_network`, `peak_detail`, `interaction_peak`, `_top_theme`, `_weekly_extremes`, `_sentiment_extremes`, `_enrich_peaks_with_theme`, `sql_summary`, `interaction_peak_context`, `sentiment_peak_context`. Default None = comportamento attuale byte-identico.

- [ ] **Step 1: helper interno di selezione (in `themes.py`, sopra theme_breakdown)**

```python
def _match(rows: list[dict], taxonomy: list[dict],
           assignments: dict[int, list[str]] | None):
    """Fast-path dalla tabella materializzata quando disponibile e le righe
    portano l'id; altrimenti oracolo live. Stesso shape/oggetti/ordine."""
    if assignments is not None and all("id" in r for r in rows):
        from app.metrics.theme_store import assign_from_store  # import locale: evita ciclo theme_store->themes
        return assign_from_store(rows, taxonomy, assignments)
    return assign_themes(rows, taxonomy)
```

- [ ] **Step 2: threading del kwarg (meccanico, chiamate assign_themes → `_match(..., assignments)`)**

| Funzione | cambia così |
|---|---|
| `theme_breakdown(rows, prev_rows, taxonomy, config, assignments=None)` | :132-133 → `_match(rows, taxonomy, assignments)` e `_match(prev_rows, taxonomy, assignments)[0] if prev_rows is not None else None` (stessa mappa: è per-mention, vale per entrambe le finestre) |
| `theme_network(rows, taxonomy, name_by_id, min_weight=1, include_subnodes=True, assignments=None)` | :181 → `_match(rows, taxonomy, assignments)` |
| `peak_detail(rows, taxonomy, name_by_id, assignments=None)` | :264 → `_match(rows, taxonomy, assignments)` |
| `interaction_peak(rows, taxonomy, name_by_id, assignments=None)` | inoltra a `peak_detail(..., assignments=assignments)` |
| `_top_theme(rows, taxonomy, name_by_id, assignments=None)` (sql_summary) | :361 → import `_match` da themes e usalo |
| `_weekly_extremes(..., assignments=None)` / `_sentiment_extremes(..., assignments=None)` / `_enrich_peaks_with_theme(..., assignments=None)` | inoltrano ai rispettivi `_top_theme(..., assignments=assignments)` |
| `sql_summary(..., assignments=None)` | quando `include_theme_context` è True: carica UNA volta `assignments = assignments if assignments is not None else load_theme_assignments(db, project_id)` (import locale) e inoltra a `_enrich_peaks_with_theme`/`_weekly_extremes`/`_sentiment_extremes` |
| `interaction_peak_context` / `sentiment_peak_context` | dopo `_load_taxonomy`: `assignments = load_theme_assignments(db, project_id)` (import locale) → inoltra a `interaction_peak`/`peak_detail` |

Call-site endpoint:
- `api/themes.py get_themes`: dopo il fetch righe → `assignments = load_theme_assignments(db, project_id)` → `theme_breakdown(rows, prev_rows, tax_row.themes, config, assignments=assignments)`.
- `api/analytics.py analytics_momentum` (:352): `theme_breakdown(rows, prev_rows, taxonomy, config, assignments=load_theme_assignments(db, project_id))` (import in testa al file).
- `api/analytics.py analytics_theme_network` (:320): `theme_network(rows, taxonomy, name_by_id, min_weight, include_subnodes=subnodes, assignments=load_theme_assignments(db, project_id))` — NB il calcolo resta dentro il ramo cache-MISS esistente.

- [ ] **Step 3: test parità (`backend/tests/test_theme_store_parity.py`)**

Pattern: seed progetto+mention con testi che matchano la FakeThemeGenerator taxonomy, `client.post .../themes/generate` (popola store), poi per ogni endpoint: risposta normale (fast-path) vs risposta dopo aver SVUOTATO la tabella E azzerato il marker con monkeypatch del loader a `lambda *a, **k: None` (forza match live) → full-body identiche:

```python
from datetime import datetime, timezone

from sqlalchemy import delete
from sqlalchemy.orm import sessionmaker

from app.models import Mention, MentionTheme, Project, ProjectThemes


def _seed_project(client, db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="Parity", org_id=db_org_id)
        s.add(p); s.flush()
        texts = ["la consegna e' in ritardo", "spedizione veloce", "prezzo troppo caro",
                 "costo giusto", "nulla di che", "consegna e prezzo entrambi male"]
        for i, t in enumerate(texts):
            s.add(Mention(project_id=p.id, text=t, author_handle=f"@u{i}", url=f"http://x/{i}",
                          sentiment=[0.9, 0.5, -0.9, 0.2, 0.0, -0.5][i], channel="tw",
                          likes=i, reach=10 * i,
                          published_at=datetime(2026, 1, 5 + i, tzinfo=timezone.utc)))
        s.commit()
        pid = p.id
    assert client.post(f"/projects/{pid}/themes/generate").status_code == 200
    return pid


def _force_live(monkeypatch):
    # loader -> None ovunque e' consumato: ogni consumer ricade sull'oracolo live
    import app.api.themes as themes_api
    import app.api.analytics as analytics_api
    import app.metrics.sql_summary as sqlsum
    for mod in (themes_api, analytics_api, sqlsum):
        if hasattr(mod, "load_theme_assignments"):
            monkeypatch.setattr(mod, "load_theme_assignments", lambda *a, **k: None)
    monkeypatch.setattr("app.metrics.theme_store.load_theme_assignments", lambda *a, **k: None)


def _both(client, monkeypatch, url):
    fast = client.get(url).json()
    _force_live(monkeypatch)
    live = client.get(url).json()
    return fast, live


def test_parity_themes_section(client, db_engine, db_org_id, monkeypatch):
    pid = _seed_project(client, db_engine, db_org_id)
    fast, live = _both(client, monkeypatch, f"/projects/{pid}/themes")
    assert fast == live


def test_parity_momentum(client, db_engine, db_org_id, monkeypatch):
    pid = _seed_project(client, db_engine, db_org_id)
    fast, live = _both(client, monkeypatch,
                       f"/projects/{pid}/analytics/momentum?from=2026-01-08&to=2026-01-11")
    assert fast == live


def test_parity_theme_network(client, db_engine, db_org_id, monkeypatch):
    from app.metrics import graph_cache
    pid = _seed_project(client, db_engine, db_org_id)
    fast = client.get(f"/projects/{pid}/analytics/theme-network?subnodes=1").json()
    graph_cache.clear()          # la cache del network servirebbe il fast anche al live
    _force_live(monkeypatch)
    live = client.get(f"/projects/{pid}/analytics/theme-network?subnodes=1").json()
    assert fast == live


def test_parity_summary_theme_context(client, db_engine, db_org_id, monkeypatch):
    from app.metrics import graph_cache
    pid = _seed_project(client, db_engine, db_org_id)
    fast = client.get(f"/projects/{pid}/analytics/summary").json()
    graph_cache.panels.clear()
    _force_live(monkeypatch)
    live = client.get(f"/projects/{pid}/analytics/summary").json()
    assert fast == live


def test_parity_peak_details(client, db_engine, db_org_id, monkeypatch):
    from app.metrics import graph_cache
    pid = _seed_project(client, db_engine, db_org_id)
    wk = "2026-01-05"
    u1 = f"/projects/{pid}/analytics/interaction-peak?week_start={wk}"
    u2 = f"/projects/{pid}/analytics/sentiment-peak?week_start={wk}&polarity=negative"
    f1, f2 = client.get(u1).json(), client.get(u2).json()
    graph_cache.panels.clear()
    _force_live(monkeypatch)
    assert client.get(u1).json() == f1
    assert client.get(u2).json() == f2
```

Run: RED prima del threading (i test importano/forzano percorsi non ancora esistenti? NB: i test di parità PASSANO anche prima del Task 2 [fast==live perché entrambi live]: quindi scrivili e annotali come PIN, poi implementa e ri-runnali — la prova che il fast-path è ATTIVO è nel test di velocità/contatore sotto). Aggiungi PER QUESTO il test-contatore:
```python
def test_fast_path_skips_live_matching(client, db_engine, db_org_id, monkeypatch):
    import app.metrics.themes as themes_mod
    pid = _seed_project(client, db_engine, db_org_id)
    calls = {"n": 0}
    real = themes_mod.assign_themes

    def wrapper(rows, taxonomy):
        calls["n"] += 1
        return real(rows, taxonomy)

    monkeypatch.setattr(themes_mod, "assign_themes", wrapper)
    r = client.get(f"/projects/{pid}/themes")
    assert r.status_code == 200
    assert calls["n"] == 0        # sezione Temi serve dal materializzato: zero match live
```
Poi full suite + **SMOKE POSTGRES** (brief Step: `tests/test_theme_store.py tests/test_theme_store_parity.py tests/test_themes_api.py tests/test_panel_cache.py` su :5544 psycopg v3 pg_isready + `alembic upgrade head` su DB `mig` vergine come gate migrazione).

- [ ] **Step 4: Commit**

```bash
git add backend/app/metrics/themes.py backend/app/metrics/sql_summary.py backend/app/api/themes.py backend/app/api/analytics.py backend/tests/test_theme_store_parity.py
git commit -m 'perf(themes): consumer sul materializzato con fallback live (parita by construction)' -m 'Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>'
```

---

### Task 3: Cache della sezione Temi

**Files:**
- Modify: `backend/app/api/themes.py` (get_themes)
- Test: append a `backend/tests/test_themes_api.py`

**Interfaces:**
- Consumes: `_panel_cache_key(db, endpoint, project_id, config, *extra)` e `graph_cache.panels` (pattern analytics.py:55-66 e :196-221; import `from app.api.analytics import _panel_cache_key` — precedente di import cross-modulo: ingest.py importa `_require_project` da analytics).

- [ ] **Step 1: wrap**

In `get_themes`, DOPO il ramo `needs_generation` (guardia invariata, come da pattern: le guardie stanno prima della cache) e DOPO `config = _get_or_seed_config(...)`:
```python
    key = _panel_cache_key(db, "themes", project_id, config,
                           frm, to, channel, exclude_spam, exclude_duplicates)
    cached = graph_cache.panels.get(key)
    if cached is not None:
        return {**cached}
```
e in coda, prima del `return result`:
```python
    graph_cache.panels.put(key, result)
    return {**result}
```
Import: `from app.api.analytics import _panel_cache_key` e `from app.metrics import graph_cache`.

- [ ] **Step 2: test (append a test_themes_api.py, riusa il pattern generate del file)**

```python
def test_themes_cached_and_invalidated_by_regeneration(client, db_engine, db_org_id, monkeypatch):
    import app.api.themes as themes_api
    # seed + generate col pattern del file (riusa il seed esistente del modulo)
    pid = _seed_project_with_mentions(client, db_engine, db_org_id)  # adatta all'helper reale del file
    client.post(f"/projects/{pid}/themes/generate")
    calls = {"n": 0}
    real = themes_api.theme_breakdown

    def wrapper(*a, **k):
        calls["n"] += 1
        return real(*a, **k)

    monkeypatch.setattr(themes_api, "theme_breakdown", wrapper)
    b1 = client.get(f"/projects/{pid}/themes").json()
    b2 = client.get(f"/projects/{pid}/themes").json()
    assert b1 == b2 and calls["n"] == 1        # seconda dal panel cache
    client.post(f"/projects/{pid}/themes/generate")  # tax_ver cambia
    client.get(f"/projects/{pid}/themes")
    assert calls["n"] == 2                      # invalidata
```
(Leggi il file per l'helper di seed reale e adatta la riga marcata; se non esiste un helper, seeda col pattern di test_theme_store.py.)

- [ ] **Step 3: Run + full suite + Commit**

`pytest tests/test_themes_api.py -o addopts="" -q` → PASS; full suite → PASS.
```bash
git add backend/app/api/themes.py backend/tests/test_themes_api.py
git commit -m 'perf(themes): cache LRU della sezione Temi (pattern panel_cache)' -m 'Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>'
```

---

## Self-Review (controller)

**Spec coverage:** C2 tabella+marker+3 scritture+loader/self-heal → T1 (migrazione con guardia dialetto per C5, modello, theme_store completo, wiring generate/confirm, 8 test incl. append-skip-se-stantio) ✓; consumer switch+parità → T2 (kwarg opzionale su 11 funzioni con tabella esatta, `_match` con guardia id+fallback, 6 test parità full-body + contatore fast-path-attivo, smoke PG con alembic su DB vergine) ✓; C1 cache Temi → T3 ✓; C5 indice → T1 Step 1 (PG-only, no mirror, motivato) + EXPLAIN live in finishing ✓; accettazione live (Temi <10s/<1s, momentum <15s, Dati <0,3s) → finishing ✓.

**Placeholder scan:** una riga nel test T3 marcata esplicitamente "adatta all'helper reale del file" con fallback indicato (pattern di adattamento a fixture esistenti già usato con successo); il resto è codice completo.

**Type consistency:** `assignments: dict[int, list[str]] | None = None` identico su tutte le 11 firme; `assign_from_store(rows, taxonomy, assignments) -> tuple[dict[str, list[dict]], int]` = shape esatto di `assign_themes`; `load_theme_assignments(db, pid) -> dict | None` consumato da get_themes/momentum/theme-network/sql_summary/peak-context; `tax_ref`/`assignments_data_ver` coerenti tra modello, migrazione, store e test.
