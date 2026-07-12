# C-beta Perf (≤15s percepiti) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Brand filter senza scan a richiesta (tabella `mention_brand` materializzata), momentum/theme-network senza fetch della colonna `text` (353MB), warmer in background che precalcola i pannelli dopo import/config/riavvio.

**Architecture:** Componente A replica ESATTAMENTE il pattern `theme_store`/`mention_theme` di C-alfa per i brand (store + marker su `index_config` + lock anti-concorrenza); Componente B toglie solo `text` dai fetch dove il matching è già materializzato; Componente C estrae i corpi cache dei pannelli in funzioni `_cached_*` condivise route/warmer e aggiunge un worker daemon sequenziale.

**Tech Stack:** FastAPI + SQLAlchemy 2.0 + Alembic + threading stdlib (nessuna dipendenza nuova).

## Global Constraints

- **Parità sacra**: output byte-identico ai percorsi attuali; test full-body per ogni switch.
- **`assign_themes` INTATTO** (`app/metrics/themes.py`): resta l'oracolo del match brand e temi.
- Kwarg nuovi TUTTI opzionali con default = comportamento attuale (`include_diversity=True`).
- Migrazione ADDITIVA `k1a2b3c4d5e6` con `down_revision = "j0e1f2a3b4c5"`.
- **TRAPPOLA parity test (già morsa 2 volte)**: prima del passaggio di confronto forzato pulire le cache (`graph_cache.panels.clear()`, `graph_cache.clear()`, `graph_cache.brand_ids.clear()`), altrimenti il 2° GET è un cache-hit garantito e il test è cieco.
- SMOKE POSTGRES obbligatorio: container throwaway `ri-citest-db` :5544 (`postgresql+psycopg://postgres:pg@localhost:5544/citest`, psycopg v3, attesa con `pg_isready` in loop, MAI il DB reale); `alembic upgrade head` su DB `mig` vergine.
- Commit con DUE `-m`; trailer ESATTO: `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.
- Frontend: NESSUNA modifica in questa ondata (il PUT index-config resta sincrono).
- `interaction-peak`/`sentiment-peak`/`brand-comparison`/`peak-summary`: endpoint INVARIATI (non scaldati, non refactorati).
- Test suite: `cd backend && python -m pytest` (SQLite in-memory); i test nuovi NON devono indebolire quelli esistenti.

---

### Task 1: Brand materializzato (`mention_brand` + `brand_store` + wiring)

**Files:**
- Create: `backend/alembic/versions/k1a2b3c4d5e6_mention_brand_store.py`
- Create: `backend/app/models/mention_brand.py`
- Create: `backend/app/metrics/brand_store.py`
- Modify: `backend/app/api/analytics.py:71-93` (`_resolve_brand_ids`: scan → store)
- Modify: `backend/app/api/ingest.py:259-266` (append brand dopo `append_assignments`)
- Modify: registrazione modello (stesso posto dove è registrato `MentionTheme` — controlla `backend/app/models/__init__.py` o gli import in `backend/app/db.py`/`conftest.py` e specchia)
- Test: `backend/tests/test_brand_store.py`, `backend/tests/test_brand_store_parity.py`

**Interfaces:**
- Consumes: `theme_store.py` come modello da specchiare (leggi il file INTERO prima di scrivere `brand_store.py`); `IndexConfig` (`app/models/index_config.py`); `assign_themes` (`app/metrics/themes.py`).
- Produces (Task 3 li usa): `brand_store.brands_sig(tracked_brands: list | None) -> str`; `brand_store.rebuild_brand_assignments(db: Session, project_id: int) -> None`; `brand_store.load_brand_ids(db: Session, project_id: int, brand_key: str) -> list[int]`; `brand_store.append_brand_assignments(db: Session, project_id: int, dataset_ids: list[int]) -> None`.

- [ ] **Step 1.1: Migrazione** — crea `backend/alembic/versions/k1a2b3c4d5e6_mention_brand_store.py` (pattern identico a `j0e1f2a3b4c5_mention_theme_store.py`):

```python
"""mention_brand materialized store

Revision ID: k1a2b3c4d5e6
Revises: j0e1f2a3b4c5
"""
from alembic import op
import sqlalchemy as sa


revision = "k1a2b3c4d5e6"
down_revision = "j0e1f2a3b4c5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "mention_brand",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("mention_id", sa.Integer(), sa.ForeignKey("mentions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("brand_key", sa.Text(), nullable=False),
    )
    op.create_index("ix_mention_brand_project_id", "mention_brand", ["project_id"])
    op.create_index("ix_mention_brand_mention_id", "mention_brand", ["mention_id"])
    op.create_index("ix_mention_brand_project_brand", "mention_brand", ["project_id", "brand_key"])
    op.create_unique_constraint("uq_mention_brand_pair", "mention_brand",
                                ["project_id", "mention_id", "brand_key"])
    op.add_column("index_config", sa.Column("brands_sig", sa.Text(), nullable=True))
    op.add_column("index_config", sa.Column("brand_data_ver", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("index_config", "brand_data_ver")
    op.drop_column("index_config", "brands_sig")
    op.drop_constraint("uq_mention_brand_pair", "mention_brand", type_="unique")
    op.drop_index("ix_mention_brand_project_brand", table_name="mention_brand")
    op.drop_index("ix_mention_brand_mention_id", table_name="mention_brand")
    op.drop_index("ix_mention_brand_project_id", table_name="mention_brand")
    op.drop_table("mention_brand")
```

- [ ] **Step 1.2: Modello** — crea `backend/app/models/mention_brand.py` SPECCHIANDO `backend/app/models/mention_theme.py` (leggi quel file e replica lo stile esatto: import, `Mapped`, `__table_args__` con `UniqueConstraint` + eventuale `Index` composito lì presente):

```python
from sqlalchemy import ForeignKey, Index, Integer, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class MentionBrand(Base):
    __tablename__ = "mention_brand"
    __table_args__ = (
        UniqueConstraint("project_id", "mention_id", "brand_key", name="uq_mention_brand_pair"),
        Index("ix_mention_brand_project_brand", "project_id", "brand_key"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    mention_id: Mapped[int] = mapped_column(ForeignKey("mentions.id", ondelete="CASCADE"), index=True)
    brand_key: Mapped[str] = mapped_column(Text)
```

Registralo dove è registrato `MentionTheme` (stesso file, riga adiacente), così `Base.metadata.create_all` dei test lo vede.

- [ ] **Step 1.3: Colonne marker su `IndexConfig`** — in `backend/app/models/index_config.py` aggiungi (dopo `config`):

```python
    brands_sig: Mapped[str | None] = mapped_column(Text, default=None)
    brand_data_ver: Mapped[int | None] = mapped_column(Integer, default=None)
```

(aggiungi `Text` agli import se manca; specchia lo stile di `assignments_data_ver` in `project_themes.py`).

- [ ] **Step 1.4: Test RED** — scrivi `backend/tests/test_brand_store.py`. PRIMA leggi `backend/tests/test_theme_store.py` INTERO e specchia helper e stile (`_seed`, `_add_taxonomy`→qui `_set_brands`, `_counting_assign`). Scheletro obbligatorio (adatta i dettagli allo stile del file specchiato):

```python
"""Store materializzato brand→mention: self-heal, staleness, append, concorrenza."""
from datetime import datetime, timezone

import pytest
from sqlalchemy.orm import sessionmaker

from app.metrics import brand_store
from app.models.index_config import IndexConfig
from app.models.mention import Mention
from app.models.mention_brand import MentionBrand
from app.models.project import Project

BRANDS = [{"name": "Acme", "keywords": ["acme"]},
          {"name": "Beta", "keywords": ["beta", "betacorp"]}]


def _seed(db_engine, org_id, texts, dataset_id=None):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="brandstore", org_id=org_id)
        s.add(p); s.flush()
        for i, t in enumerate(texts):
            s.add(Mention(project_id=p.id, dataset_id=dataset_id, text=t,
                          author_handle=f"@u{i}", url=f"http://x/{i}", sentiment=0.5,
                          channel="tw", published_at=datetime(2026, 1, 1, tzinfo=timezone.utc)))
        s.commit()
        return p.id


def _set_brands(db_engine, pid, brands):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        cfg = s.query(IndexConfig).filter(IndexConfig.project_id == pid).first()
        if cfg is None:
            from app.metrics.indices import DEFAULT_INDEX_CONFIG
            import copy
            cfg = IndexConfig(project_id=pid, config=copy.deepcopy(DEFAULT_INDEX_CONFIG))
            s.add(cfg)
        cfg.config = {**cfg.config, "tracked_brands": brands}
        s.commit()


@pytest.fixture
def counting_assign(monkeypatch):
    calls = {"n": 0}
    real = brand_store.assign_themes
    def wrapper(rows, taxonomy):
        calls["n"] += 1
        return real(rows, taxonomy)
    monkeypatch.setattr(brand_store, "assign_themes", wrapper)
    return calls


def test_load_selfheals_once(db_engine, db_org_id, counting_assign):
    pid = _seed(db_engine, db_org_id, ["amo acme", "beta rules", "niente"])
    _set_brands(db_engine, pid, BRANDS)
    S = sessionmaker(bind=db_engine)
    with S() as s:
        ids1 = brand_store.load_brand_ids(s, pid, "acme")
        assert counting_assign["n"] == 1 and len(ids1) == 1
        ids2 = brand_store.load_brand_ids(s, pid, "acme")
        assert counting_assign["n"] == 1 and ids2 == ids1  # niente ri-scan
        assert len(brand_store.load_brand_ids(s, pid, "beta")) == 1


def test_sig_change_rebuilds(db_engine, db_org_id, counting_assign): ...
def test_count_change_rebuilds(db_engine, db_org_id, counting_assign): ...
def test_append_only_new_mentions(db_engine, db_org_id, counting_assign): ...
def test_append_refuses_stale_marker(db_engine, db_org_id, counting_assign): ...
def test_rebuild_recheck_is_noop(db_engine, db_org_id, counting_assign): ...
def test_unique_constraint_blocks_duplicates(db_engine, db_org_id): ...
def test_no_brands_configured_empty_store(db_engine, db_org_id, counting_assign): ...
```

I `...` vanno implementati per intero specchiando i test omologhi di `test_theme_store.py` (in particolare: `test_append_only_new_mentions` crea le nuove mention con un `dataset_id` e verifica che lo scan dell'append riceva SOLO quelle — specchia come `test_theme_store.py` costruisce i dataset; `test_rebuild_recheck_is_noop` chiama `rebuild_brand_assignments` due volte e verifica `counting_assign["n"] == 1`; `test_unique_constraint_blocks_duplicates` inserisce due volte la stessa tripla e si aspetta `IntegrityError`).

- [ ] **Step 1.5: Run RED** — `cd backend && python -m pytest tests/test_brand_store.py -x -q` → FAIL con `ModuleNotFoundError: app.metrics.brand_store`.

- [ ] **Step 1.6: Implementa `backend/app/metrics/brand_store.py`** — PRIMA leggi `backend/app/metrics/theme_store.py` INTERO; il modulo deve specchiarne la struttura (self-heal con lock `with_for_update` + re-check, `_BATCH = 1000`, append che rifiuta su marker stantio). Implementazione di riferimento:

```python
"""Store materializzato brand→mention (pattern identico a theme_store).

Scritto da rebuild (config/self-heal) e append (ingest confirm); letto da
_resolve_brand_ids al posto dello scan live dei testi (353MB su Test01).
Oracolo: assign_themes con pseudo-taxonomy dei brand — lo STESSO motore
di filtro/temi/confronto, parita' per costruzione.
"""
import hashlib
import json

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.metrics.themes import assign_themes
from app.models.index_config import IndexConfig
from app.models.mention import Mention
from app.models.mention_brand import MentionBrand

_BATCH = 1000


def brands_sig(tracked_brands: list | None) -> str:
    return hashlib.sha1(json.dumps(tracked_brands or [], sort_keys=True).encode()).hexdigest()


def _pseudo_taxonomy(tracked_brands: list) -> list[dict]:
    return [{"id": str(b["name"]).strip().lower(), "name": b["name"], "keywords": b["keywords"]}
            for b in tracked_brands]


def _mention_count(db: Session, project_id: int) -> int:
    return db.query(func.count(Mention.id)).filter(Mention.project_id == project_id).scalar() or 0


def _match_rows(db: Session, project_id: int, tracked_brands: list, mention_filter=None) -> dict:
    stmt = select(Mention.id, Mention.text).where(Mention.project_id == project_id)
    if mention_filter is not None:
        stmt = stmt.where(mention_filter)
    rows = [{"id": i, "text": t} for i, t in db.execute(stmt)]
    by_brand, _ = assign_themes(rows, _pseudo_taxonomy(tracked_brands))
    return by_brand


def _write(db: Session, project_id: int, by_brand: dict) -> None:
    payload = [{"project_id": project_id, "mention_id": r["id"], "brand_key": bk}
               for bk, rws in by_brand.items() for r in rws]
    for i in range(0, len(payload), _BATCH):
        db.bulk_insert_mappings(MentionBrand, payload[i:i + _BATCH])


def rebuild_brand_assignments(db: Session, project_id: int) -> None:
    """DELETE+ripopola per il progetto. Lock sulla riga config + re-check:
    healer concorrenti serializzano, il secondo e' un no-op (pattern C-alfa)."""
    cfg = db.query(IndexConfig).filter(IndexConfig.project_id == project_id).first()
    if cfg is None:
        return
    locked = db.query(IndexConfig).filter(IndexConfig.id == cfg.id).with_for_update().one()
    tb = (locked.config or {}).get("tracked_brands") or []
    sig, count = brands_sig(tb), _mention_count(db, project_id)
    if locked.brands_sig == sig and locked.brand_data_ver == count:
        db.commit()  # gia' ricostruito da un altro healer: rilascia il lock
        return
    db.execute(delete(MentionBrand).where(MentionBrand.project_id == project_id))
    if tb:
        _write(db, project_id, _match_rows(db, project_id, tb))
    locked.brands_sig = sig
    locked.brand_data_ver = count
    db.commit()


def load_brand_ids(db: Session, project_id: int, brand_key: str) -> list[int]:
    """Id mention del brand dallo store; self-heal se firma o count stantii."""
    cfg = db.query(IndexConfig).filter(IndexConfig.project_id == project_id).first()
    if cfg is None:
        return []
    tb = (cfg.config or {}).get("tracked_brands") or []
    if cfg.brands_sig != brands_sig(tb) or cfg.brand_data_ver != _mention_count(db, project_id):
        rebuild_brand_assignments(db, project_id)
    return [mid for (mid,) in db.execute(
        select(MentionBrand.mention_id).where(
            MentionBrand.project_id == project_id,
            MentionBrand.brand_key == brand_key))]


def append_brand_assignments(db: Session, project_id: int, dataset_ids: list[int]) -> None:
    """Append incrementale al confirm: SOLO le nuove mention, stessa firma.
    RIFIUTA su marker stantio o mai popolato (il self-heal fara' il rebuild):
    MAI un marker valido con buchi."""
    if not dataset_ids:
        return
    cfg = db.query(IndexConfig).filter(IndexConfig.project_id == project_id).first()
    if cfg is None or cfg.brands_sig is None:
        return
    tb = (cfg.config or {}).get("tracked_brands") or []
    if cfg.brands_sig != brands_sig(tb):
        return
    pre_import = db.query(func.count(Mention.id)).filter(
        Mention.project_id == project_id,
        ~Mention.dataset_id.in_(dataset_ids)).scalar() or 0
    if cfg.brand_data_ver != pre_import:
        return
    if tb:
        _write(db, project_id, _match_rows(db, project_id, tb,
                                           mention_filter=Mention.dataset_id.in_(dataset_ids)))
    cfg.brand_data_ver = _mention_count(db, project_id)
    db.add(cfg)
    db.commit()
```

CONTROLLA che la semantica di `append_brand_assignments` (check pre-import, commit atomico righe+marker) coincida con quella di `theme_store.append_assignments`; se `theme_store` fa il check in modo diverso, ALLINEATI a `theme_store` (è l'originale collaudato) e adatta i test.

- [ ] **Step 1.7: Wiring `_resolve_brand_ids`** — in `backend/app/api/analytics.py` sostituisci SOLO il blocco scan (righe 88-92 attuali):

```python
    hit = graph_cache.brand_ids.get(bkey)
    if hit is not None:
        return list(hit["ids"])
    from app.metrics.brand_store import load_brand_ids
    result = load_brand_ids(db, project_id, brand.strip().lower())
    graph_cache.brand_ids.put(bkey, {"ids": result})
    return result
```

Guardia 422, calcolo `bkey` e cache in-memory INVARIATI. (L'ordine degli id può differire dal vecchio scan: irrilevante, gli id finiscono in `Mention.id.in_(...)`; la parità si misura sulle risposte.)

- [ ] **Step 1.8: Wiring ingest** — in `backend/app/api/ingest.py`, DOPO il blocco `append_assignments` esistente (righe 264-265):

```python
    from app.metrics.brand_store import append_brand_assignments
    append_brand_assignments(db, project_id, done_dataset_ids)
```

- [ ] **Step 1.9: Run GREEN** — `python -m pytest tests/test_brand_store.py -q` → tutti PASS.

- [ ] **Step 1.10: Test parità RED→GREEN** — scrivi `backend/tests/test_brand_store_parity.py` specchiando `test_theme_store_parity.py` (`_seed_project` + `_force_live` + `_both`). `_force_live` qui monkeypatcha `app.api.analytics.load_brand_ids`? NO — l'import è locale alla funzione, quindi monkeypatcha `app.metrics.brand_store.load_brand_ids` con una funzione che replica lo scan VECCHIO:

```python
def _legacy_scan(db, project_id, brand_key):
    from sqlalchemy import select
    from app.metrics.themes import assign_themes
    from app.models.index_config import IndexConfig
    from app.models.mention import Mention
    cfg = db.query(IndexConfig).filter(IndexConfig.project_id == project_id).first()
    entry = next(b for b in cfg.config["tracked_brands"]
                 if b["name"].strip().lower() == brand_key)
    rows = [{"id": i, "text": t} for i, t in db.execute(
        select(Mention.id, Mention.text).where(Mention.project_id == project_id))]
    by_brand, _ = assign_themes(rows, [{"id": "b0", "name": entry["name"], "keywords": entry["keywords"]}])
    return [r["id"] for r in by_brand.get("b0", [])]


def _both(client, monkeypatch, url):
    from app.metrics import graph_cache
    fast = client.get(url).json()
    graph_cache.panels.clear()
    graph_cache.clear()
    graph_cache.brand_ids.clear()          # <-- OBBLIGATORIO: altrimenti il passaggio live e' un hit
    monkeypatch.setattr("app.metrics.brand_store.load_brand_ids", _legacy_scan)
    live = client.get(url).json()
    return fast, live
```

Test: parità full-body (`fast == live`) su `analytics/summary?brand=`, `analytics/overview?brand=`, `analytics/indices?brand=`, `analytics/entities?brand=`; più `test_unknown_brand_422` e `test_zero_match_brand_200_empty` (brand configurato con keyword che non matcha nulla). Il seed configura `tracked_brands` via `client.put(.../index-config)` (pattern `test_tracked_brands.py`).

- [ ] **Step 1.11: Suite intera** — `python -m pytest -q` → verde (in particolare `test_tracked_brands.py` INVARIATO deve passare: il filtro si comporta identico).

- [ ] **Step 1.12: SMOKE POSTGRES** — container `ri-citest-db` :5544; `alembic upgrade head` su DB `mig` VERGINE (arriva a `k1a2b3c4d5e6`); poi `TEST_DATABASE_URL=... python -m pytest tests/test_brand_store.py tests/test_brand_store_parity.py tests/test_tracked_brands.py -q` → verde (il lock `with_for_update` è reale solo qui).

- [ ] **Step 1.13: Commit**

```bash
git add backend/alembic/versions/k1a2b3c4d5e6_mention_brand_store.py backend/app/models/mention_brand.py backend/app/models/index_config.py backend/app/metrics/brand_store.py backend/app/api/analytics.py backend/app/api/ingest.py backend/tests/test_brand_store.py backend/tests/test_brand_store_parity.py
git commit -m "feat(brand): tabella mention_brand materializzata (store+self-heal+append, resolve senza scan)" -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

### Task 2: Dieta text (momentum + theme-network)

**Files:**
- Modify: `backend/app/metrics/themes.py` (`theme_breakdown` firma :141-142; `_theme_metrics` blocco diversità :97-107)
- Modify: `backend/app/api/analytics.py` (momentum :397-435; theme-network :364-394; nuove costanti colonne vicino a :25-35)
- Test: `backend/tests/test_text_diet.py`

**Interfaces:**
- Consumes: `load_theme_assignments` (theme_store, C-alfa); `_match` guard (fast-path richiede `assignments not None` E righe con `"id"`).
- Produces (Task 3 estrae questi endpoint così come Task 2 li lascia): `theme_breakdown(rows, prev_rows, taxonomy, config, assignments=None, include_diversity=True)`; costanti `_MOMENTUM_COLUMNS` e `_NETWORK_COLUMNS_NOTEXT` in `analytics.py`.

- [ ] **Step 2.1: Test RED** — scrivi `backend/tests/test_text_diet.py`:

```python
"""Dieta text: momentum e theme-network senza fetch della colonna text (353MB).

Parita' full-body: colonne snelle == colonne piene, perche' il matching e'
materializzato (mention_theme) e la diversita' non entra nei movers/nodi."""
from sqlalchemy.orm import sessionmaker

# _seed_project: copia l'helper di test_theme_store_parity.py (Project + 6
# Mention con testi che matchano il FakeThemeGenerator + POST /themes/generate).


def test_breakdown_include_diversity_false_neutral_fields(db_engine, db_org_id, client):
    """Unit: con include_diversity=False l'output e' identico tranne
    low_diversity=False/diversity_reason='' e NON tocca row['text']."""
    # seed + generate; poi chiama theme_breakdown due volte sulle stesse rows
    # (con text): full = include_diversity=True, diet = False.
    # assert: per ogni tema, {k: v for k, v in full_theme.items()
    #         if k not in ("low_diversity", "diversity_reason")} == idem diet
    # assert: diet_theme["low_diversity"] is False and diet_theme["diversity_reason"] == ""
    # poi ri-chiama diet su rows SENZA la chiave "text" (ma con "id" e assignments)
    # -> nessuna eccezione, stesso risultato.


def test_momentum_parity_slim_vs_full_columns(client, db_engine, db_org_id, monkeypatch):
    """Full-body: risposta momentum con _MOMENTUM_COLUMNS == con _MENTION_COLUMNS."""
    from app.api import analytics
    from app.metrics import graph_cache
    pid = _seed_project(client, db_engine, db_org_id)
    url = f"/projects/{pid}/analytics/momentum?from=2026-01-01&to=2026-01-31"
    slim = client.get(url).json()
    graph_cache.panels.clear()
    graph_cache.clear()          # TRAPPOLA nota: senza clear il 2o GET e' un hit
    monkeypatch.setattr(analytics, "_MOMENTUM_COLUMNS", analytics._MENTION_COLUMNS)
    full = client.get(url).json()
    assert slim == full


def test_network_parity_slim_vs_full_columns(client, db_engine, db_org_id, monkeypatch):
    """Full-body: theme-network default (subnodes=false) senza text == con text."""
    from app.api import analytics
    from app.metrics import graph_cache
    pid = _seed_project(client, db_engine, db_org_id)
    url = f"/projects/{pid}/analytics/theme-network"
    slim = client.get(url).json()
    graph_cache.clear()
    graph_cache.panels.clear()
    monkeypatch.setattr(analytics, "_NETWORK_COLUMNS_NOTEXT", analytics._NETWORK_COLUMNS)
    full = client.get(url).json()
    assert slim == full


def test_network_subnodes_still_has_text(client, db_engine, db_org_id):
    """subnodes=1 continua a fetchare text: i sotto-nodi keyword esistono."""
    pid = _seed_project(client, db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/analytics/theme-network?subnodes=1").json()
    assert "subnodes" in r  # shape attuale del payload con sottotemi
```

Completa i corpi commentati con codice reale (l'assert-shape di `subnodes` va adattato al payload effettivo: verifica il nome campo in `theme_network`).

- [ ] **Step 2.2: Run RED** — `python -m pytest tests/test_text_diet.py -x -q` → FAIL (`_MOMENTUM_COLUMNS` non esiste; `include_diversity` non accettato).

- [ ] **Step 2.3: Implementa dieta** —

In `backend/app/metrics/themes.py`:
- `theme_breakdown(..., assignments=None, include_diversity: bool = True)`; inoltra a `_theme_metrics`.
- In `_theme_metrics(..., include_diversity: bool = True)` avvolgi le righe 97-107 attuali:

```python
    low_div = False
    reason = ""
    if include_diversity:
        distinct_texts = len({(r.get("text") or "").strip().lower() for r in theme_rows})
        distinct_authors = len({(r.get("author_handle") or "") for r in theme_rows if r.get("author_handle")})
        if volume >= 20:
            tr = distinct_texts / volume
            ar = distinct_authors / volume if volume else 1.0
            if tr < 0.30 or ar < 0.20:
                low_div = True
                reason = "frasi ripetute" if tr < 0.30 else "pochi autori"
```

(valori neutri = quelli che il blocco produce già oggi con volume<20; PRIMA verifica con grep che `text` non sia letto in NESSUN altro punto del percorso `theme_breakdown`/`_weak_signal`).

In `backend/app/api/analytics.py`:
- Vicino a `_NETWORK_COLUMNS` aggiungi:

```python
_MOMENTUM_COLUMNS = tuple(c for c in _MENTION_COLUMNS if c != "text")  # dieta: text solo dove serve
_NETWORK_COLUMNS_NOTEXT = tuple(c for c in _NETWORK_COLUMNS if c != "text")
```

- Momentum: entrambi i `_fetch_rows` prendono `columns=_MOMENTUM_COLUMNS`; la chiamata `theme_breakdown(...)` aggiunge `include_diversity=False`.
- Theme-network: dopo il cache-miss, PRIMA carica `assignments = load_theme_assignments(db, project_id)`, poi:

```python
    cols = _NETWORK_COLUMNS if (subnodes or assignments is None) else _NETWORK_COLUMNS_NOTEXT
    rows = _fetch_rows(db, project_id, frm, to, channel, exclude_spam=exclude_spam,
                       exclude_duplicates=exclude_duplicates, columns=cols)
    result = theme_network(rows, taxonomy, name_by_id, min_weight,
                           include_subnodes=subnodes, assignments=assignments)
```

- [ ] **Step 2.4: Run GREEN** — `python -m pytest tests/test_text_diet.py -q` → PASS.

- [ ] **Step 2.5: Suite intera** — `python -m pytest -q` → verde (in particolare `test_theme_store_parity.py` e i test momentum esistenti INVARIATI).

- [ ] **Step 2.6: Commit**

```bash
git add backend/app/metrics/themes.py backend/app/api/analytics.py backend/tests/test_text_diet.py
git commit -m "perf(diet): momentum e theme-network senza colonna text (matching materializzato)" -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

### Task 3: Cache warmer (+ refactor `_cached_*` anti-drift)

**Files:**
- Create: `backend/app/metrics/warmer.py`
- Modify: `backend/app/api/analytics.py` (estrarre `_cached_overview/_cached_summary/_cached_audience/_cached_wordcloud/_cached_entities/_cached_momentum/_cached_indices/_cached_theme_network`; trigger nel PUT index-config)
- Modify: `backend/app/api/themes.py` (estrarre `_cached_themes`)
- Modify: `backend/app/api/ingest.py` (trigger enqueue a fine confirm)
- Modify: `backend/app/main.py` (lifespan startup-warm)
- Modify: `backend/app/config.py` (`warmup_enabled: bool = True`)
- Modify: `backend/tests/conftest.py` (spegne il warmer nei test)
- Test: `backend/tests/test_warmer.py`

**Interfaces:**
- Consumes: `brand_store.rebuild_brand_assignments` e `brands_sig` (Task 1); gli endpoint come lasciati da Task 2.
- Produces: `warmer.enqueue(project_id: int, reason: str) -> bool`; `warmer.warm_project(db, project_id: int, rebuild_brands: bool = False) -> dict[str, str]`; funzioni `_cached_<panel>` con firme sotto.

- [ ] **Step 3.1: Refactor `_cached_*` (nessun cambio di comportamento)** — per OGNI pannello scaldato estrai il blocco chiave→get→compute→put in una funzione modulo, la route conserva SOLO le guardie. Firme ESATTE (posizionali, ordine = ordine attuale dei param):

```python
# analytics.py
def _cached_overview(db, project_id, config, frm, to, channel, exclude_spam, exclude_duplicates, brand) -> dict
def _cached_summary(db, project_id, config, frm, to, channel, exclude_spam, exclude_duplicates, brand, lite) -> dict
def _cached_audience(db, project_id, config, frm, to, channel, exclude_spam, exclude_duplicates, brand) -> dict
def _cached_wordcloud(db, project_id, config, frm, to, channel, exclude_spam, exclude_duplicates, brand) -> dict
def _cached_entities(db, project_id, config, frm, to, channel, exclude_spam, exclude_duplicates, brand) -> dict
def _cached_momentum(db, project_id, config, frm, to, channel, exclude_spam, exclude_duplicates, brand) -> dict
def _cached_indices(db, project_id, config, frm, to, channel, exclude_spam, exclude_duplicates, brand) -> dict
def _cached_theme_network(db, project_id, frm, to, channel, exclude_spam, exclude_duplicates, min_weight, subnodes) -> dict | None
# themes.py
def _cached_themes(db, project_id, tax_row, config, frm, to, channel, exclude_spam, exclude_duplicates) -> dict
```

Esempio (overview; gli altri identici nello schema — il corpo è SPOSTATO byte-per-byte dalla route):

```python
def _cached_overview(db, project_id, config, frm, to, channel, exclude_spam, exclude_duplicates, brand):
    key = _panel_cache_key(db, "overview", project_id, config,
                           frm, to, channel, exclude_spam, exclude_duplicates, brand)
    cached = graph_cache.panels.get(key)
    if cached is not None:
        return {**cached}
    ids = _resolve_brand_ids(db, project_id, brand)
    result = sql_overview(db, project_id, frm, to, channel,
                          exclude_spam=exclude_spam, exclude_duplicates=exclude_duplicates, ids=ids)
    graph_cache.panels.put(key, result)
    return {**result}
```

`_cached_theme_network` ritorna `None` se `not taxonomy` (la route mappa `None` → payload `needs_generation: True` attuale; altrimenti `{**res, "needs_generation": False}`); dentro incapsula la chiave manuale `(project_id, frm, to, channel, exclude_spam, exclude_duplicates, min_weight, subnodes, tax_ver, data_ver)` e `graph_cache.get/put` come oggi. `_cached_themes`: la route tiene la guardia `tax_row is None → needs_generation` (NON cacheata, invariato) e passa `tax_row` alla funzione. Il branch `needs_generation` di momentum resta DENTRO `_cached_momentum` (oggi viene cacheato: comportamento invariato).

Dopo il refactor: `python -m pytest -q` → verde IDENTICO (nessun test nuovo ancora).

- [ ] **Step 3.2: Config + conftest** — in `backend/app/config.py` aggiungi al Settings: `warmup_enabled: bool = True` (env `WARMUP_ENABLED`, stile dei flag esistenti). In `backend/tests/conftest.py`, a livello modulo dopo gli import dell'app:

```python
from app.config import settings as _settings
_settings.warmup_enabled = False  # i test non devono avviare thread ne' toccare il DB reale
```

- [ ] **Step 3.3: Test RED** — scrivi `backend/tests/test_warmer.py`:

```python
"""Warmer: warm_project popola la panels cache; enqueue dedup; trigger; errori non fatali."""
import pytest
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.metrics import graph_cache, warmer

# _seed_project: come in test_theme_store_parity.py (Project+Mention+generate).


@pytest.fixture(autouse=True)
def _reset_warmer():
    warmer._queue.clear(); warmer._queued.clear()
    yield
    warmer._queue.clear(); warmer._queued.clear()


def test_warm_project_populates_panels(client, db_engine, db_org_id, monkeypatch):
    pid = _seed_project(client, db_engine, db_org_id)
    graph_cache.panels.clear(); graph_cache.clear(); graph_cache.brand_ids.clear()
    S = sessionmaker(bind=db_engine)
    with S() as s:
        out = warmer.warm_project(s, pid)
    assert out["overview"] == "ok" and out["themes"] == "ok" and out["wordcloud"] == "ok"
    # prova del cache-hit: il compute sottostante non deve piu' essere chiamato
    from app.api import analytics
    monkeypatch.setattr(analytics, "sql_overview",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("MISS")))
    assert client.get(f"/projects/{pid}/analytics/overview").status_code == 200


def test_warm_project_error_not_fatal(client, db_engine, db_org_id, monkeypatch):
    pid = _seed_project(client, db_engine, db_org_id)
    from app.api import analytics
    monkeypatch.setattr(analytics, "sql_overview",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    graph_cache.panels.clear(); graph_cache.clear()
    S = sessionmaker(bind=db_engine)
    with S() as s:
        out = warmer.warm_project(s, pid)
    assert out["overview"] == "error" and out["entities"] == "ok"


def test_warm_brand_variants(client, db_engine, db_org_id, monkeypatch):
    """Con tracked_brands configurati il warm scalda anche summary?brand=."""
    # seed + PUT index-config con tracked_brands=[{name:'Acme',keywords:['acme']}]
    # warm_project(s, pid, rebuild_brands=True)
    # monkeypatch sql_summary -> raise; GET summary?brand=Acme -> 200 (hit)


def test_enqueue_dedup_and_flag(monkeypatch):
    monkeypatch.setattr(warmer, "_ensure_worker", lambda: None)
    assert warmer.enqueue(1, "test") is False          # warmup_enabled False in conftest
    monkeypatch.setattr(settings, "warmup_enabled", True)
    assert warmer.enqueue(1, "test") is True
    assert warmer.enqueue(1, "again") is False         # dedup stesso progetto
    assert warmer.enqueue(2, "test") is True
    assert list(warmer._queue) == [(1, "test"), (2, "test")]


def test_put_index_config_enqueues(client, monkeypatch):
    calls = []
    monkeypatch.setattr("app.metrics.warmer.enqueue", lambda pid, reason: calls.append((pid, reason)))
    pid = client.post("/projects", json={"name": "warmput"}).json()["id"]
    cfg = client.get(f"/projects/{pid}/index-config").json()["config"]
    client.put(f"/projects/{pid}/index-config",
               json={"config": {**cfg, "tracked_brands": [{"name": "X", "keywords": ["x"]}]}})
    assert calls[-1] == (pid, "config")                # firma brand cambiata
    cfg2 = client.get(f"/projects/{pid}/index-config").json()["config"]
    client.put(f"/projects/{pid}/index-config", json={"config": {**cfg2, "peak_sensitivity": 3.0}})
    assert calls[-1] == (pid, "put")                   # brand invariati


def test_ingest_confirm_enqueues(client, monkeypatch):
    calls = []
    monkeypatch.setattr("app.metrics.warmer.enqueue", lambda pid, reason: calls.append((pid, reason)))
    # riusa il percorso preview+confirm minimo di test_ingest.py (CSV piccolo)
    # assert ("ingest" in [r for _, r in calls])
```

Completa i corpi commentati (per il confirm specchia il test più semplice di `test_ingest.py`).

- [ ] **Step 3.4: Run RED** — `python -m pytest tests/test_warmer.py -x -q` → FAIL (`app.metrics.warmer` non esiste).

- [ ] **Step 3.5: Implementa `backend/app/metrics/warmer.py`**:

```python
"""Cache warmer: precalcola i pannelli dopo import/config/riavvio.

UN worker daemon sequenziale; coda con dedup per progetto; ogni pannello in
try/except (log e avanti, mai crash). Gate: settings.warmup_enabled — i test
lo spengono in conftest (il worker userebbe SessionLocal sul DB reale).
Import dei _cached_* LAZY dentro warm_project: evita il ciclo warmer<->api.
"""
import logging
import threading
from collections import deque

from app.config import settings

logger = logging.getLogger(__name__)

_queue: deque = deque()
_queued: set = set()
_lock = threading.Lock()
_worker = None
_wake = threading.Event()


def enqueue(project_id: int, reason: str) -> bool:
    """Accoda il warm del progetto. False se disabilitato o gia' in coda."""
    if not settings.warmup_enabled:
        return False
    with _lock:
        if project_id in _queued:
            return False
        _queued.add(project_id)
        _queue.append((project_id, reason))
    _ensure_worker()
    _wake.set()
    return True


def _ensure_worker() -> None:
    global _worker
    if _worker is None or not _worker.is_alive():
        _worker = threading.Thread(target=_run, name="cache-warmer", daemon=True)
        _worker.start()


def _run() -> None:
    from app.db import SessionLocal
    while True:
        _wake.wait()
        while True:
            with _lock:
                if not _queue:
                    _wake.clear()
                    break
                project_id, reason = _queue.popleft()
                _queued.discard(project_id)
            db = SessionLocal()
            try:
                warm_project(db, project_id, rebuild_brands=(reason == "config"))
            except Exception:
                logger.exception("warmer: progetto %s fallito", project_id)
            finally:
                db.close()


def warm_project(db, project_id: int, rebuild_brands: bool = False) -> dict:
    """Scalda i pannelli del progetto (filtri default) + varianti brand.

    Ritorna {pannello: "ok"|"error"|"skip"} per log e test."""
    from app.api.analytics import (_cached_audience, _cached_entities, _cached_indices,
                                   _cached_momentum, _cached_overview, _cached_summary,
                                   _cached_theme_network, _cached_wordcloud,
                                   _get_or_seed_config)
    out: dict = {}
    config = _get_or_seed_config(db, project_id).config
    if rebuild_brands:
        from app.metrics.brand_store import rebuild_brand_assignments
        try:
            rebuild_brand_assignments(db, project_id)
            out["brand_store"] = "ok"
        except Exception:
            logger.exception("warmer: rebuild brand fallito (proj %s)", project_id)
            out["brand_store"] = "error"
    F = (None, None, None, True, True)  # frm, to, channel, exclude_spam, exclude_duplicates
    steps = [
        ("overview", lambda: _cached_overview(db, project_id, config, *F, None)),
        ("summary_lite", lambda: _cached_summary(db, project_id, config, *F, None, True)),
        ("summary_full", lambda: _cached_summary(db, project_id, config, *F, None, False)),
        ("indices", lambda: _cached_indices(db, project_id, config, *F, None)),
        ("themes", lambda: _warm_themes(db, project_id, config)),
        ("momentum", lambda: _cached_momentum(db, project_id, config, *F, None)),
        ("theme_network", lambda: _cached_theme_network(db, project_id, *F, 1, False)),
        ("audience", lambda: _cached_audience(db, project_id, config, *F, None)),
        ("wordcloud", lambda: _cached_wordcloud(db, project_id, config, *F, None)),
        ("entities", lambda: _cached_entities(db, project_id, config, *F, None)),
    ]
    for b in (config.get("tracked_brands") or []):
        bn = b.get("name")
        steps += [
            (f"overview[{bn}]", lambda bn=bn: _cached_overview(db, project_id, config, *F, bn)),
            (f"summary_lite[{bn}]", lambda bn=bn: _cached_summary(db, project_id, config, *F, bn, True)),
            (f"summary_full[{bn}]", lambda bn=bn: _cached_summary(db, project_id, config, *F, bn, False)),
            (f"indices[{bn}]", lambda bn=bn: _cached_indices(db, project_id, config, *F, bn)),
        ]
    for name, fn in steps:
        try:
            fn()
            out[name] = "ok"
        except Exception:
            logger.exception("warmer: pannello %s fallito (proj %s)", name, project_id)
            out[name] = "error"
    logger.info("warmer: progetto %s completato: %s", project_id, out)
    return out


def _warm_themes(db, project_id: int, config: dict):
    from app.api.themes import _cached_themes, _latest_taxonomy
    tax_row = _latest_taxonomy(db, project_id)
    if tax_row is None:
        return None  # needs_generation: niente da scaldare (e non si cachea)
    return _cached_themes(db, project_id, tax_row, config, None, None, None, True, True)
```

- [ ] **Step 3.6: Trigger** —

PUT index-config (`analytics.py`), PRIMA di sovrascrivere `cfg.config` cattura i brand vecchi, dopo commit/refresh accoda:

```python
    old_tb = (cfg.config or {}).get("tracked_brands") or []
    cfg.config = payload.config
    db.add(cfg)
    db.commit()
    db.refresh(cfg)
    from app.metrics import warmer
    from app.metrics.brand_store import brands_sig
    new_tb = (payload.config or {}).get("tracked_brands") or []
    warmer.enqueue(project_id, "config" if brands_sig(old_tb) != brands_sig(new_tb) else "put")
    return IndexConfigOut(project_id=project_id, config=cfg.config)
```

Ingest confirm (`ingest.py`), dopo `append_brand_assignments`:

```python
    from app.metrics import warmer
    warmer.enqueue(project_id, "ingest")
```

Startup (`main.py`) — lifespan al posto della creazione nuda:

```python
import threading
from contextlib import asynccontextmanager


def _startup_warm() -> None:
    if not settings.warmup_enabled:
        return

    def _go() -> None:
        from app.db import SessionLocal
        from app.metrics import warmer
        from app.models.mention import Mention
        db = SessionLocal()
        try:
            pids = [pid for (pid,) in db.query(Mention.project_id).distinct()]
        finally:
            db.close()
        for pid in pids:
            warmer.enqueue(pid, "startup")

    threading.Thread(target=_go, name="warmup-startup", daemon=True).start()


@asynccontextmanager
async def _lifespan(app):
    _startup_warm()
    yield


app = FastAPI(title="Research.Insight API", lifespan=_lifespan)
```

(il resto di main.py INVARIATO; `validate_runtime_config`/`configure_logging` restano a livello modulo prima dell'app).

- [ ] **Step 3.7: Run GREEN** — `python -m pytest tests/test_warmer.py -q` → PASS.

- [ ] **Step 3.8: Suite intera** — `python -m pytest -q` → verde. ATTENZIONE regressione tipica: la fixture `client` usa `with TestClient(app)` → il lifespan gira nei test → DEVE essere un no-op col flag spento (Step 3.2); se un test esistente fallisce per thread/DB, il gate del flag è rotto.

- [ ] **Step 3.9: SMOKE POSTGRES** — `TEST_DATABASE_URL=... python -m pytest tests/test_warmer.py tests/test_brand_store.py tests/test_brand_store_parity.py tests/test_text_diet.py tests/test_theme_store.py tests/test_theme_store_parity.py -q` → verde.

- [ ] **Step 3.10: Commit**

```bash
git add backend/app/metrics/warmer.py backend/app/api/analytics.py backend/app/api/themes.py backend/app/api/ingest.py backend/app/main.py backend/app/config.py backend/tests/conftest.py backend/tests/test_warmer.py
git commit -m "feat(warmer): precalcolo pannelli post import/config/riavvio (+refactor _cached_* anti-drift)" -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Accettazione live (finishing, fuori dai task)

Deploy su :8002 (migrazione all'avvio) → misure Test01: (1) riavvio backend → warmer parte da solo → dopo il warm, Dashboard e brand ADM <1s; (2) selezione brand con store valido ma panels fredde <5s; (3) momentum 1ª (cache svuotata, store valido) ≤15s; (4) theme-network 1ª ≤15s; (5) `PUT` con keyword brand cambiata → rebuild in background, richieste durante serializzate.
