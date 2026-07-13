# Recompute duplicati incrementale — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rendere `recompute_duplicates` (post-confirm ingest) incrementale — toccare solo i cluster delle righe nuove, senza mai fetchare il `text` — via una colonna di cluster persistita `dup_cluster_key`.

**Architecture:** Si materializza al momento dell'insert una chiave di cluster near-dup (`dup_cluster_key` = hash di `author_norm + norm_text(text)`, NULL se testo vuoto), indicizzata. Al confirm, `recompute_duplicates(db, project_id, dataset_ids)` legge solo `(id, key)` delle righe nuove, recupera via indice la membership dei soli cluster toccati (senza `text`), e marca **additivamente** `is_duplicate=True` (all'import i cluster solo crescono → mai de-marca). Una migrazione additiva aggiunge colonna+indice e fa il backfill una-tantum.

**Tech Stack:** FastAPI + SQLAlchemy 2.0 + Alembic (backend), Postgres/SQLite, pytest.

## Global Constraints

- **Nessuna nuova dipendenza.** Solo `hashlib` (stdlib).
- **Schema:** solo additivo — una colonna `dup_cluster_key` (Text nullable) + un indice `ix_mentions_project_dupkey`. Nessuna modifica a colonne esistenti.
- **Parità:** lo stato finale di `is_duplicate` prodotto dall'incrementale deve essere IDENTICO a un `mark_duplicates`/`recompute_duplicates_full` from-scratch (dimostrata per induzione + test di parità).
- **In-request:** il recompute resta sincrono al confirm, PRIMA di `rebuild_metrics_daily`/`warmer.enqueue`/`append_brand_assignments` (ordine invariato).
- **`min_cluster` resta 5.** Fuori scope: ricalcolo al delete-dataset.
- **`dup_cluster_key` è interno:** mai in `FIELD_TYPES`, mai nelle risposte/export.
- **Nome distinto** da `app/ingest/dedup.py::dedup_key` (dedup esatta ext/url — altra cosa).
- **Chunking `IN` ≤ 1000** sia sulle chiavi sia sugli id da marcare.
- **Smoke Postgres** (throwaway `:5544`, MAI il DB reale) prima del merge.
- **Commit trailer (due `-m`):** `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

## File Structure

- `app/metrics/dedup.py` — helper puro `dup_cluster_key`; `recompute_duplicates` (incrementale, nuova firma); `recompute_duplicates_full` (ex-logica reset+mark, per test/rebuild).
- `app/models/mention.py` — colonna `dup_cluster_key` + `Index` in `__table_args__`.
- `app/api/ingest.py` — `dup_cluster_key` nell'insert; call-site incrementale con `done_dataset_ids`.
- `app/migrations_support.py` — `backfill_dup_cluster_key(conn)`.
- `alembic/versions/m3c4d5e6f7a8_dup_cluster_key.py` — add column + index + backfill.
- `backend/tests/test_dup_cluster_key.py` — unit helper.
- `backend/tests/test_recompute_incremental.py` — parità incrementale (DB).
- `backend/tests/test_ingest_confirm_api.py` — +1 test wiring confirm.
- `backend/tests/test_dedup_backfill.py` — +1 test backfill.

---

### Task 1: Helper puro `dup_cluster_key`

**Files:**
- Modify: `app/metrics/dedup.py`
- Test: `backend/tests/test_dup_cluster_key.py` (create)

**Interfaces:**
- Consumes: `norm_text` (già in `dedup.py`).
- Produces: `dup_cluster_key(author_handle: str | None, text: str | None) -> str | None` — sha1 hex di `f"{author_norm}\x00{norm_text(text)}"`; `None` se `norm_text(text)` è vuoto. `author_norm = (author_handle or "").strip().lower()` (stessa normalizzazione di `mark_duplicates`).

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/test_dup_cluster_key.py
from app.metrics.dedup import dup_cluster_key, norm_text


def test_same_tuple_same_key():
    # stessa coppia (author_norm, norm_text) → stessa key, anche con case/spazi/URL diversi
    a = dup_cluster_key("Promo", "  Compra ORA http://x.it ")
    b = dup_cluster_key("promo", "compra ora @tag")
    assert a == b and isinstance(a, str) and len(a) == 40  # sha1 hex


def test_different_author_different_key():
    assert dup_cluster_key("a", "stesso testo") != dup_cluster_key("b", "stesso testo")


def test_empty_text_is_none():
    assert dup_cluster_key("a", "") is None
    assert dup_cluster_key("a", None) is None
    assert dup_cluster_key("a", "   http://only.url  ") is None  # norm_text svuota → None


def test_none_author_treated_as_empty_string():
    assert dup_cluster_key(None, "ciao") == dup_cluster_key("", "ciao")
    assert dup_cluster_key(None, "ciao") == dup_cluster_key("  ", "ciao")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && .venv/bin/python -m pytest tests/test_dup_cluster_key.py -q`
Expected: FAIL con `ImportError: cannot import name 'dup_cluster_key'`.

- [ ] **Step 3: Implement the helper**

In `app/metrics/dedup.py`, aggiungere in cima `import hashlib` (dopo `import re`) e la funzione dopo `norm_text`:

```python
def dup_cluster_key(author_handle: str | None, text: str | None) -> str | None:
    """Chiave stabile del cluster near-dup, 1:1 con la tuple (author_norm, norm_text) usata
    da mark_duplicates. None se il testo normalizzato è vuoto (riga mai candidata)."""
    nt = norm_text(text)
    if not nt:
        return None
    author = (author_handle or "").strip().lower()
    return hashlib.sha1(f"{author}\x00{nt}".encode()).hexdigest()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd backend && .venv/bin/python -m pytest tests/test_dup_cluster_key.py -q`
Expected: PASS (4 passed).

- [ ] **Step 5: Commit**

```bash
git add backend/app/metrics/dedup.py backend/tests/test_dup_cluster_key.py
git commit -m "feat(dedup): helper puro dup_cluster_key (hash author_norm+norm_text)" \
  -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

### Task 2: Colonna `dup_cluster_key` + recompute incrementale

**Files:**
- Modify: `app/models/mention.py`
- Modify: `app/metrics/dedup.py`
- Test: `backend/tests/test_recompute_incremental.py` (create)

**Interfaces:**
- Consumes: `dup_cluster_key` (Task 1); `mark_duplicates` (esistente); `Mention` model.
- Produces:
  - Colonna `Mention.dup_cluster_key: Mapped[str | None]` + indice `ix_mentions_project_dupkey (project_id, dup_cluster_key)`.
  - `recompute_duplicates(db, project_id: int, dataset_ids, min_cluster: int = 5) -> int` — incrementale additivo; ritorna n. righe NUOVE marcate.
  - `recompute_duplicates_full(db, project_id: int, min_cluster: int = 5) -> int` — ex-logica reset+mark (fetcha text); usata da test/rebuild.

- [ ] **Step 1: Add the model column + index**

In `app/models/mention.py`, dentro `__table_args__` (dopo l'ultimo `Index(...)` cover, prima della `)`):

```python
        Index("ix_mentions_project_dupkey", "project_id", "dup_cluster_key"),
```

E accanto a `is_duplicate` (dopo la riga `is_duplicate: Mapped[bool | None] = ...`):

```python
    # Chiave del cluster near-dup (dup_cluster_key). Materializzata all'ingest per il recompute
    # incrementale. Derivata, NON mappabile, mai in risposta.
    dup_cluster_key: Mapped[str | None] = mapped_column(Text, default=None)
```

- [ ] **Step 2: Write the failing parity test**

```python
# backend/tests/test_recompute_incremental.py
from sqlalchemy.orm import sessionmaker
from app.models import Mention, Project
from app.metrics.dedup import dup_cluster_key, recompute_duplicates, recompute_duplicates_full


def _insert(s, pid, dsid, rows):
    for r in rows:
        s.add(Mention(project_id=pid, dataset_id=dsid,
                      author_handle=r["author_handle"], text=r["text"],
                      dup_cluster_key=dup_cluster_key(r["author_handle"], r["text"])))
    s.commit()


def _state(s, pid):
    return {m.id: bool(m.is_duplicate) for m in
            s.query(Mention).filter(Mention.project_id == pid).all()}


def test_incremental_crosses_threshold_across_imports(db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    s = S()
    p = Project(name="P", org_id=db_org_id); s.add(p); s.flush(); pid = p.id
    # import 1: 3 copie promo (sotto soglia) + 1 testo unico
    _insert(s, pid, 1, [{"author_handle": "promo", "text": "compra ora"}] * 3
                        + [{"author_handle": "x", "text": "unico"}])
    n1 = recompute_duplicates(s, pid, [1])
    assert n1 == 0  # cluster promo a 3 < 5 → niente marcato
    # import 2: 2 altre copie promo → cluster attraversa la soglia (5)
    _insert(s, pid, 2, [{"author_handle": "promo", "text": "compra ora"}] * 2)
    n2 = recompute_duplicates(s, pid, [2])
    incr = _state(s, pid)
    # oracolo: full from-scratch sulla STESSA sessione
    recompute_duplicates_full(s, pid)
    full = _state(s, pid)
    assert incr == full
    assert sum(incr.values()) == 4  # 5 copie promo → 4 duplicate (tieni min-id)
    assert n2 == 4                  # marcate al 2° import: le 2 nuove + 2 esistenti sopra-soglia
    s.close()


def test_incremental_multiauthor_and_empty_preserved(db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    s = S()
    p = Project(name="Q", org_id=db_org_id); s.add(p); s.flush(); pid = p.id
    _insert(s, pid, 1,
            [{"author_handle": f"u{i}", "text": "RT virale"} for i in range(6)]   # 6 autori diversi
            + [{"author_handle": "a", "text": ""} for _ in range(6)])              # testo vuoto
    recompute_duplicates(s, pid, [1])
    incr = _state(s, pid)
    recompute_duplicates_full(s, pid)
    assert incr == _state(s, pid)
    assert sum(incr.values()) == 0  # multi-autore e testo vuoto: mai marcati
    s.close()


def test_incremental_existing_cluster_gets_new_rows(db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    s = S()
    p = Project(name="R", org_id=db_org_id); s.add(p); s.flush(); pid = p.id
    _insert(s, pid, 1, [{"author_handle": "promo", "text": "x"}] * 6)  # gia' >=5
    recompute_duplicates(s, pid, [1])
    before = _state(s, pid)
    assert sum(before.values()) == 5
    _insert(s, pid, 2, [{"author_handle": "promo", "text": "x"}] * 2)  # 2 nuove nello stesso cluster
    n = recompute_duplicates(s, pid, [2])
    assert n == 2  # solo le 2 nuove marcate; le esistenti intatte
    assert _state(s, pid) == {**before, **{k: True for k in _state(s, pid) if k not in before}}
    recompute_duplicates_full(s, pid)
    assert sum(_state(s, pid).values()) == 7  # 8 copie → 7 duplicate
    s.close()
```

- [ ] **Step 3: Run test to verify it fails**

Run: `cd backend && .venv/bin/python -m pytest tests/test_recompute_incremental.py -q`
Expected: FAIL con `ImportError: cannot import name 'recompute_duplicates_full'` (o firma errata).

- [ ] **Step 4: Rewrite `recompute_duplicates` + add `recompute_duplicates_full`**

In `app/metrics/dedup.py`, sostituire l'attuale `recompute_duplicates` con QUESTE due funzioni (l'ex-logica diventa `_full`):

```python
def recompute_duplicates_full(db, project_id: int, min_cluster: int = 5) -> int:
    """Ricalcolo completo (reset + mark su TUTTE le righe; fetcha text). Per test/rebuild."""
    from app.models import Mention
    rows = [{"id": m.id, "author_handle": m.author_handle, "text": m.text}
            for m in db.query(Mention.id, Mention.author_handle, Mention.text)
                       .filter(Mention.project_id == project_id).all()]
    dup = mark_duplicates(rows, min_cluster=min_cluster)
    db.query(Mention).filter(Mention.project_id == project_id).update(
        {Mention.is_duplicate: False}, synchronize_session=False)
    if dup:
        for i in range(0, len(dup_list := sorted(dup)), 1000):
            db.query(Mention).filter(Mention.id.in_(dup_list[i:i + 1000])).update(
                {Mention.is_duplicate: True}, synchronize_session=False)
    db.commit()
    return len(dup)


def recompute_duplicates(db, project_id: int, dataset_ids, min_cluster: int = 5) -> int:
    """Incrementale: marca is_duplicate=True (additivo) sui soli cluster toccati dalle righe
    dei dataset_ids appena importati. NON fetcha text. Ritorna il numero di righe NUOVE marcate.
    All'import i cluster solo crescono (id nuovi piu' alti) → il min-id resta stabile e non si
    de-marca mai → parita' col ricalcolo completo (per induzione)."""
    from app.models import Mention
    dataset_ids = list(dataset_ids)
    if not dataset_ids:
        return 0
    # 1. chiavi dei cluster toccati dalle righe nuove (nessun text)
    new_keys = [k for (k,) in db.query(Mention.dup_cluster_key).filter(
        Mention.project_id == project_id,
        Mention.dataset_id.in_(dataset_ids),
        Mention.dup_cluster_key.isnot(None)).distinct().all()]
    if not new_keys:
        return 0
    # 2. membership completa dei cluster toccati (esistenti + nuove), IN a chunk, senza text
    members: dict[str, list[tuple[int, bool | None]]] = {}
    for i in range(0, len(new_keys), 1000):
        chunk = new_keys[i:i + 1000]
        for mid, key, isdup in db.query(
                Mention.id, Mention.dup_cluster_key, Mention.is_duplicate).filter(
                Mention.project_id == project_id,
                Mention.dup_cluster_key.in_(chunk)).all():
            members.setdefault(key, []).append((mid, isdup))
    # 3. per ogni cluster >= min_cluster: all-but-first (min-id) non ancora True
    to_mark: list[int] = []
    for rows in members.values():
        if len(rows) < min_cluster:
            continue
        rows.sort(key=lambda r: r[0])
        for mid, isdup in rows[1:]:
            if isdup is not True:
                to_mark.append(mid)
    # 4. UPDATE additivo (mai False), a chunk
    for i in range(0, len(to_mark), 1000):
        db.query(Mention).filter(Mention.id.in_(to_mark[i:i + 1000])).update(
            {Mention.is_duplicate: True}, synchronize_session=False)
    db.commit()
    return len(to_mark)
```

- [ ] **Step 5: Run test to verify it passes**

Run: `cd backend && .venv/bin/python -m pytest tests/test_recompute_incremental.py -q`
Expected: PASS (3 passed).

- [ ] **Step 6: Run existing dedup suite (no regression)**

Run: `cd backend && .venv/bin/python -m pytest tests/test_metrics_dedup.py tests/test_dedup.py tests/test_exclude_duplicates.py -q`
Expected: PASS (tutti verdi — `mark_duplicates`/`norm_text` invariati).

- [ ] **Step 7: Commit**

```bash
git add backend/app/models/mention.py backend/app/metrics/dedup.py backend/tests/test_recompute_incremental.py
git commit -m "feat(dedup): colonna dup_cluster_key + recompute_duplicates incrementale" \
  -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

### Task 3: Wiring nel confirm ingest

**Files:**
- Modify: `app/api/ingest.py`
- Test: `backend/tests/test_ingest_confirm_api.py` (add one test)

**Interfaces:**
- Consumes: `dup_cluster_key`, `recompute_duplicates` (Task 1/2); `done_dataset_ids` (già presente in `ingest.py`).
- Produces: ogni Mention inserita ha `dup_cluster_key` valorizzata; il confirm marca i near-dup via incrementale.

- [ ] **Step 1: Write the failing wiring test**

Aggiungere in `backend/tests/test_ingest_confirm_api.py` (il fixture `client` condivide `db_engine`):

```python
def test_confirm_marks_near_duplicates_and_stores_key(client, db_engine):
    project = client.post("/projects", json={"name": "NearDup"}).json()
    pid = project["id"]
    # 6 righe identiche (stesso autore+testo, niente ext/url → non deduplicate all'ingest)
    body = "".join("@promo,compra ora,positive,0,2026-05-01\n" for _ in range(6))
    csv = ("Author,Message,Sentiment,Likes,Date\n" + body).encode()
    preview = _preview(client, pid, "e.csv", csv)
    fp = preview["files"][0]
    mapping = {c["column"]: c["canonical_field"] for c in fp["proposed_mapping"] if c["canonical_field"]}
    resp = client.post(
        f"/projects/{pid}/ingest/confirm",
        json={"upload_id": preview["upload_id"],
              "files": [{"dataset_id": fp["dataset_id"], "mapping": mapping, "source_tool": "BW"}]},
    )
    assert resp.status_code == 200
    assert resp.json()["results"][0]["rows_ok"] == 6

    from app.models import Mention
    s = sessionmaker(bind=db_engine)()
    ms = s.query(Mention).filter(Mention.project_id == pid).all()
    s.close()
    assert len(ms) == 6
    assert all(m.dup_cluster_key for m in ms)          # chiave materializzata all'insert
    assert sum(1 for m in ms if m.is_duplicate) == 5   # cluster di 6 → 5 duplicate (tieni la prima)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && .venv/bin/python -m pytest tests/test_ingest_confirm_api.py::test_confirm_marks_near_duplicates_and_stores_key -q`
Expected: FAIL (`dup_cluster_key` None su tutte / `is_duplicate` non marcato → assert fallisce; oppure `TypeError` sul vecchio `recompute_duplicates(db, project_id)`).

- [ ] **Step 3: Wire the insert + call-site**

In `app/api/ingest.py`:

(a) Import in cima (accanto agli altri `from app.metrics...` o vicino `from app.ingest.dedup import dedup, dedup_key`):

```python
from app.metrics.dedup import dup_cluster_key as _dup_cluster_key
```

(b) Nel blocco `rows_to_insert.append({...})` (attualmente righe ~211-214), aggiungere la chiave:

```python
            rows_to_insert.append({
                "project_id": project_id, "dataset_id": ds.id, "raw": record["raw"],
                "post_type": record.get("post_type"),
                "dup_cluster_key": _dup_cluster_key(record.get("author_handle"), record.get("text")),
                **fields,
            })
```

(c) Sostituire il call-site (attualmente `recompute_duplicates(db, project_id)`):

```python
    from app.metrics.dedup import recompute_duplicates
    recompute_duplicates(db, project_id, done_dataset_ids)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd backend && .venv/bin/python -m pytest tests/test_ingest_confirm_api.py -q`
Expected: PASS (tutti i test confirm, incluso il nuovo).

- [ ] **Step 5: Commit**

```bash
git add backend/app/api/ingest.py backend/tests/test_ingest_confirm_api.py
git commit -m "feat(ingest): materializza dup_cluster_key all'insert + recompute incrementale al confirm" \
  -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

### Task 4: Migrazione + backfill + smoke Postgres

**Files:**
- Modify: `app/migrations_support.py`
- Create: `alembic/versions/m3c4d5e6f7a8_dup_cluster_key.py`
- Test: `backend/tests/test_dedup_backfill.py` (add one test)

**Interfaces:**
- Consumes: `dup_cluster_key` (Task 1); head migrazione corrente `l2b3c4d5e6f7`.
- Produces: `backfill_dup_cluster_key(conn) -> int` (n. righe aggiornate); migrazione additiva `m3c4d5e6f7a8`.

- [ ] **Step 1: Write the failing backfill test**

Aggiungere in `backend/tests/test_dedup_backfill.py`:

```python
def test_backfill_dup_cluster_key_populates_and_idempotent():
    from app.metrics.dedup import dup_cluster_key
    from app.migrations_support import backfill_dup_cluster_key
    e = _engine()
    with e.begin() as c:
        c.execute(text("INSERT INTO organizations (name) VALUES ('O')"))
        c.execute(text("INSERT INTO projects (name, org_id) VALUES ('P', 1)"))
        for _ in range(3):
            c.execute(text("INSERT INTO mentions (project_id, author_handle, text) VALUES (1,'promo','compra ora')"))
        c.execute(text("INSERT INTO mentions (project_id, author_handle, text) VALUES (1,'x','')"))  # testo vuoto
    with e.begin() as c:
        n1 = backfill_dup_cluster_key(c)
    with e.connect() as c:
        keys = [r[0] for r in c.execute(text("SELECT dup_cluster_key FROM mentions ORDER BY id")).fetchall()]
    assert n1 == 4
    assert keys[0] == keys[1] == keys[2] == dup_cluster_key("promo", "compra ora")
    assert keys[3] is None  # testo vuoto → NULL
    with e.begin() as c:
        n2 = backfill_dup_cluster_key(c)   # idempotente (ricalcolo deterministico)
    assert n2 == 4
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && .venv/bin/python -m pytest tests/test_dedup_backfill.py::test_backfill_dup_cluster_key_populates_and_idempotent -q`
Expected: FAIL con `ImportError: cannot import name 'backfill_dup_cluster_key'`.

- [ ] **Step 3: Implement `backfill_dup_cluster_key`**

In `app/migrations_support.py`, aggiungere (dopo `backfill_is_duplicate`):

```python
def backfill_dup_cluster_key(conn) -> int:
    """Popola dup_cluster_key per tutte le mention esistenti (unico full-scan del text, una-tantum).
    Idempotente: ricalcolo deterministico via l'helper. Ritorna il numero di righe aggiornate."""
    from app.metrics.dedup import dup_cluster_key
    rows = conn.execute(
        text("SELECT id, author_handle, text FROM mentions")).fetchall()
    n = 0
    for mid, author, txt in rows:
        conn.execute(text("UPDATE mentions SET dup_cluster_key=:k WHERE id=:i"),
                     {"k": dup_cluster_key(author, txt), "i": mid})
        n += 1
    return n
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd backend && .venv/bin/python -m pytest tests/test_dedup_backfill.py -q`
Expected: PASS (tutti, incluso il nuovo).

- [ ] **Step 5: Create the migration**

Create `alembic/versions/m3c4d5e6f7a8_dup_cluster_key.py`:

```python
"""dup_cluster_key column + index + backfill

Revision ID: m3c4d5e6f7a8
Revises: l2b3c4d5e6f7
Create Date: 2026-07-13

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "m3c4d5e6f7a8"
down_revision: Union[str, Sequence[str], None] = "l2b3c4d5e6f7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("mentions", sa.Column("dup_cluster_key", sa.Text(), nullable=True))
    op.create_index("ix_mentions_project_dupkey", "mentions", ["project_id", "dup_cluster_key"])
    from app.migrations_support import backfill_dup_cluster_key
    backfill_dup_cluster_key(op.get_bind())


def downgrade() -> None:
    op.drop_index("ix_mentions_project_dupkey", table_name="mentions")
    op.drop_column("mentions", "dup_cluster_key")
```

- [ ] **Step 6: Verify migration applies on a fresh DB (SQLite) and heads is single**

Run:
```bash
cd backend && .venv/bin/alembic heads
```
Expected: singolo head `m3c4d5e6f7a8 (head)`.

- [ ] **Step 7: Run the whole backend suite (SQLite)**

Run: `cd backend && .venv/bin/python -m pytest -q`
Expected: PASS (nessuna regressione; il modello ha la colonna, i test la usano).

- [ ] **Step 8: Smoke Postgres (throwaway :5544) — suite + migrazione su DB vergine**

```bash
# container throwaway (MAI il DB reale)
docker rm -f ri-citest-db 2>/dev/null; \
docker run -d --name ri-citest-db -e POSTGRES_PASSWORD=pg -e POSTGRES_USER=postgres \
  -e POSTGRES_DB=citest -p 5544:5432 postgres:16 >/dev/null
until docker exec ri-citest-db pg_isready -U postgres -d citest >/dev/null 2>&1; do sleep 1; done
# suite intera su Postgres
cd backend && TEST_DATABASE_URL="postgresql+psycopg://postgres:pg@127.0.0.1:5544/citest" \
  .venv/bin/python -m pytest -q
# migrazione su DB vergine 'mig'
docker exec ri-citest-db psql -U postgres -c "CREATE DATABASE mig" >/dev/null
DATABASE_URL="postgresql+psycopg://postgres:pg@127.0.0.1:5544/mig" .venv/bin/alembic upgrade head
```
Expected: suite verde su Postgres; `alembic upgrade head` arriva a `m3c4d5e6f7a8` senza errori. Poi `docker rm -f ri-citest-db`.

- [ ] **Step 9: Commit**

```bash
git add backend/app/migrations_support.py backend/alembic/versions/m3c4d5e6f7a8_dup_cluster_key.py backend/tests/test_dedup_backfill.py
git commit -m "feat(dedup): migrazione dup_cluster_key + backfill una-tantum" \
  -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Note per l'esecuzione

- **Ordine post-confirm invariato**: `recompute_duplicates` resta la PRIMA operazione dopo `db.commit()` in `ingest.py`, prima di `append_assignments`/`append_brand_assignments`/`rebuild_metrics_daily`/`warmer.enqueue`.
- **Deploy**: al primo avvio col nuovo codice, `alembic upgrade head` esegue il backfill sul DB reale (unico full-scan del text; su proj 50 77k richiede qualche minuto una-tantum → il backend parte dopo). Accettato.
- **Validazione live** (post-merge): import di un file piccolo su proj 50 → il confirm NON paga più il picco ~1-3 min del full-scan; verificare `dup_cluster_key` valorizzata e `is_duplicate` coerente con prima.
