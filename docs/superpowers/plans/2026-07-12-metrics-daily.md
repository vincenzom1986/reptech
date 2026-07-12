# metrics_daily (lite) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Materializzare l'aggregazione giornaliera `(project, day, channel)` che `sql_overview` e il blocco temporale di `sql_summary` calcolano al volo, così le query filtrate ad-hoc (data/canale, toggle default, no-brand) passano da secondi a <1s con parità byte-identica.

**Architecture:** Tabella `metrics_daily` popolata da un GROUP BY (stato default: spam/dup esclusi) via il modulo `daily_store.py` (pattern collaudato `theme_store`/`brand_store`: marker count su `index_config`, self-heal con lock+re-check, rebuild eager ai punti di mutazione). `sql_overview` e `temporal()` guadagnano un ramo: **se** `exclude_spam=exclude_duplicates=default` **e** `ids is None` (no brand) leggono le righe `(day, channel, misure)` dallo store; **altrimenti** il path live attuale INVARIATO (fallback byte-identico).

**Tech Stack:** FastAPI + SQLAlchemy 2.0 + Alembic + Postgres/SQLite. Nessuna dipendenza nuova.

## Global Constraints

- **Parità SACRA**: output byte-identico al path live per ogni caso coperto; test full-body per ogni ramo. Il path live resta il fallback e NON cambia comportamento.
- **`_utc_day_expr` è l'ORACOLO del giorno**: il rebuild raggruppa con `_utc_day_expr(db)` (identico a `temporal()`), così i bucket-giorno sono byte-identici. NON reimplementare il calcolo del giorno.
- **`_INTERACTIONS` e le CASE sentiment** nel rebuild sono **le STESSE** espressioni del path live (import da `sql_summary`), non copie riscritte.
- Gate lettura: `metrics_daily` si usa SOLO se `exclude_spam is True AND exclude_duplicates is True AND ids is None`. Ogni altro caso → live.
- Migrazione ADDITIVA `l2b3c4d5e6f7`, `down_revision = "k1a2b3c4d5e6"` (head confermato).
- **SMOKE POSTGRES obbligatorio**: container throwaway `ri-citest-db` :5544 (`postgresql+psycopg://postgres:pg@localhost:5544/citest`, MAI il DB reale); `conftest.db_engine` costruisce lo schema via `Base.metadata.create_all` (registrare il modello in `app/models/__init__.py`). `alembic upgrade head` su DB `mig` vergine.
- **TRAPPOLA parity test**: prima del confronto forzato pulire `graph_cache.panels.clear()` + `graph_cache.clear()` + `graph_cache.brand_ids.clear()`, altrimenti il 2° GET è cache-hit e il test è cieco.
- Commit con DUE `-m`; trailer ESATTO: `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.
- Frontend: NESSUNA modifica.

### Raffinamenti rispetto alla spec (in servizio della parità/semplicità — annotati per trasparenza)
1. `metrics_daily.day` è **Text 'YYYY-MM-DD'** (non `Date`): deve combaciare byte-per-byte col bucketing di `_utc_day_expr` che è una stringa; `day=NULL` per `published_at` NULL.
2. Misure: `reach_sum` **BigInteger** (intero esatto); `engagement_sum`/`interactions_sum` **Float** (il path live li somma come float — `_INTERACTIONS` può cadere nel ramo `engagement`; `total_engagement=round(...,4)`, `total_interactions=round(...)` assorbono l'ULP). Conteggi/`sent_cnt` interi; `sent_sum` float.
3. Si alimenta **tutto `temporal()`** da `metrics_daily` (quindi anche `peaks`, `weekly_interactions`, `sentiment_over_time`, `weekly_trend`, `trend`): sono tutti derivati dalla STESSA query `rows` interna a `temporal()` → un solo seam, parità per costruzione, più copertura del "solo trend" ipotizzato in spec.

---

### Task 1: Modello `metrics_daily` + marker + migrazione

**Files:**
- Create: `backend/app/models/metrics_daily.py`
- Modify: `backend/app/models/__init__.py` (registra `MetricsDaily`, aggiungi a `__all__`)
- Modify: `backend/app/models/index_config.py` (colonna marker `metrics_daily_ver`)
- Create: `backend/alembic/versions/l2b3c4d5e6f7_metrics_daily.py`
- Test: (verifica schema in Task 2/3; qui solo migrazione su DB vergine)

**Interfaces:**
- Produces (Task 2 li usa): modello `MetricsDaily` (colonne sotto); `IndexConfig.metrics_daily_ver: int | None`.

- [ ] **Step 1.1: Modello** — crea `backend/app/models/metrics_daily.py` specchiando lo stile di `mention_brand.py`:

```python
from sqlalchemy import BigInteger, Float, ForeignKey, Index, Integer, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class MetricsDaily(Base):
    """Aggregato giornaliero materializzato (project, day, channel) per lo STATO
    DEFAULT (spam esclusi, duplicati esclusi). Materializza il GROUP BY che
    sql_overview e temporal() calcolano al volo -> query filtrate ad-hoc <1s.

    day e' 'YYYY-MM-DD' (stessa stringa di _utc_day_expr) o NULL (mention senza
    published_at). Popolato/aggiornato da daily_store (rebuild con lock+re-check,
    marker index_config.metrics_daily_ver). Parita' byte-identica al path live.
    UNIQUE (project_id, day, channel) come rete anti-doppioni per rebuild concorrenti."""
    __tablename__ = "metrics_daily"
    __table_args__ = (
        UniqueConstraint("project_id", "day", "channel", name="uq_metrics_daily_key"),
        Index("ix_metrics_daily_project_day", "project_id", "day"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    day: Mapped[str | None] = mapped_column(Text)          # 'YYYY-MM-DD' o NULL
    channel: Mapped[str | None] = mapped_column(Text)
    mention_count: Mapped[int] = mapped_column(Integer)
    pos_count: Mapped[int] = mapped_column(Integer)
    neu_count: Mapped[int] = mapped_column(Integer)
    neg_count: Mapped[int] = mapped_column(Integer)
    unk_count: Mapped[int] = mapped_column(Integer)
    sent_sum: Mapped[float] = mapped_column(Float)
    sent_cnt: Mapped[int] = mapped_column(Integer)
    reach_sum: Mapped[int] = mapped_column(BigInteger)
    engagement_sum: Mapped[float] = mapped_column(Float)
    interactions_sum: Mapped[float] = mapped_column(Float)
```

**NB UNIQUE con NULL:** su Postgres due righe con `day=NULL` (stesso channel) NON violano la UNIQUE (NULL != NULL). Non è un problema: il rebuild fa DELETE+INSERT di UN insieme di righe già raggruppato (una sola riga per `(project, NULL, channel)` prodotta dal GROUP BY), quindi non si creano doppioni NULL. La UNIQUE resta rete per i non-NULL (rebuild concorrenti).

- [ ] **Step 1.2: Registra il modello** — in `backend/app/models/__init__.py` aggiungi dopo `MentionBrand`:

```python
from app.models.metrics_daily import MetricsDaily
```
e aggiungi `"MetricsDaily"` alla lista `__all__`.

- [ ] **Step 1.3: Colonna marker** — in `backend/app/models/index_config.py`, dopo `brand_data_ver`:

```python
    metrics_daily_ver: Mapped[int | None] = mapped_column(Integer, default=None)
```
(`Integer` è già importato.)

- [ ] **Step 1.4: Migrazione** — crea `backend/alembic/versions/l2b3c4d5e6f7_metrics_daily.py`:

```python
"""metrics_daily aggregate store

Revision ID: l2b3c4d5e6f7
Revises: k1a2b3c4d5e6
"""
from alembic import op
import sqlalchemy as sa

revision = "l2b3c4d5e6f7"
down_revision = "k1a2b3c4d5e6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "metrics_daily",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("day", sa.Text(), nullable=True),
        sa.Column("channel", sa.Text(), nullable=True),
        sa.Column("mention_count", sa.Integer(), nullable=False),
        sa.Column("pos_count", sa.Integer(), nullable=False),
        sa.Column("neu_count", sa.Integer(), nullable=False),
        sa.Column("neg_count", sa.Integer(), nullable=False),
        sa.Column("unk_count", sa.Integer(), nullable=False),
        sa.Column("sent_sum", sa.Float(), nullable=False),
        sa.Column("sent_cnt", sa.Integer(), nullable=False),
        sa.Column("reach_sum", sa.BigInteger(), nullable=False),
        sa.Column("engagement_sum", sa.Float(), nullable=False),
        sa.Column("interactions_sum", sa.Float(), nullable=False),
    )
    op.create_index("ix_metrics_daily_project_id", "metrics_daily", ["project_id"])
    op.create_index("ix_metrics_daily_project_day", "metrics_daily", ["project_id", "day"])
    op.create_unique_constraint("uq_metrics_daily_key", "metrics_daily", ["project_id", "day", "channel"])
    op.add_column("index_config", sa.Column("metrics_daily_ver", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("index_config", "metrics_daily_ver")
    op.drop_constraint("uq_metrics_daily_key", "metrics_daily", type_="unique")
    op.drop_index("ix_metrics_daily_project_day", table_name="metrics_daily")
    op.drop_index("ix_metrics_daily_project_id", table_name="metrics_daily")
    op.drop_table("metrics_daily")
```

- [ ] **Step 1.5: Migrazione su DB vergine (Postgres)** — avvia `ri-citest-db` :5544, crea DB `mig` vergine, `DATABASE_URL=postgresql+psycopg://postgres:pg@localhost:5544/mig alembic upgrade head` → arriva a `l2b3c4d5e6f7`. Ispeziona `\d metrics_daily` e `\d index_config`.

- [ ] **Step 1.6: Commit**
```bash
git add backend/app/models/metrics_daily.py backend/app/models/__init__.py backend/app/models/index_config.py backend/alembic/versions/l2b3c4d5e6f7_metrics_daily.py
git commit -m "feat(metrics_daily): modello + marker index_config + migrazione additiva" -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

### Task 2: `daily_store.py` — rebuild + marker + load + self-heal

**Files:**
- Create: `backend/app/metrics/daily_store.py`
- Test: `backend/tests/test_daily_store.py`

**Interfaces:**
- Consumes: `_utc_day_expr`, `_INTERACTIONS`, `_summary_where` da `app.metrics.sql_summary`; `MetricsDaily`, `IndexConfig`, `Mention` dai modelli.
- Produces (Task 3/4/5 li usano):
  - `use_metrics_daily(exclude_spam, exclude_duplicates, ids) -> bool` (il GATE: `exclude_spam and exclude_duplicates and ids is None`). È il **seam monkeypatchabile** che i parity-test forzano a `False` per confrontare il ramo materializzato col path live a parità di filtri.
  - `metrics_daily_ver_value(db, project_id) -> int` (= count Mention).
  - `rebuild_metrics_daily(db, project_id) -> None` (DELETE+GROUP BY insert, lock+re-check, commit).
  - `load_daily_rows(db, project_id, frm, to, channel) -> list[dict]`: self-heal + ritorna le righe `(day, channel, misure)` filtrate per data/canale. Ogni dict: `{"day","channel","vol","pos","neu","neg","unk","sent_sum","sent_cnt","reach","engagement","inter"}`.

- [ ] **Step 2.1: Test RED** — scrivi `backend/tests/test_daily_store.py`. PRIMA leggi `backend/tests/test_theme_store.py` per lo stile (`_seed`, `counting`-fixture). Scheletro (implementa i corpi per intero):

```python
"""Store aggregato metrics_daily: rebuild, self-heal, staleness, concorrenza, parita' col GROUP BY live."""
from datetime import datetime, timezone

import pytest
from sqlalchemy.orm import sessionmaker

from app.metrics import daily_store
from app.models import Mention, Project
from app.models.metrics_daily import MetricsDaily


def _seed(db_engine, org_id, specs):
    """specs: list di (text, sentiment, channel, day_iso|None, likes, reach)."""
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="md", org_id=org_id); s.add(p); s.flush()
        for i, (txt, sent, ch, day, likes, reach) in enumerate(specs):
            pub = datetime.fromisoformat(day).replace(tzinfo=timezone.utc) if day else None
            s.add(Mention(project_id=p.id, text=txt, author_handle=f"@u{i}", url=f"http://x/{i}",
                          sentiment=sent, channel=ch, likes=likes, reach=reach, published_at=pub))
        s.commit(); return p.id


@pytest.fixture
def counting_rebuild(monkeypatch):
    calls = {"n": 0}
    real = daily_store._insert_grouped
    def wrap(*a, **k):
        calls["n"] += 1
        return real(*a, **k)
    monkeypatch.setattr(daily_store, "_insert_grouped", wrap)
    return calls


def test_load_selfheals_once(db_engine, db_org_id, counting_rebuild):
    pid = _seed(db_engine, db_org_id, [
        ("a", 0.9, "tw", "2026-01-05", 3, 10), ("b", -0.9, "tw", "2026-01-05", 1, 5),
        ("c", 0.0, "ig", "2026-01-06", 0, 0), ("d", None, "tw", None, 2, 4)])  # d senza data -> bucket NULL
    S = sessionmaker(bind=db_engine)
    with S() as s:
        rows1 = daily_store.load_daily_rows(s, pid, None, None, None)
        assert counting_rebuild["n"] == 1
        rows2 = daily_store.load_daily_rows(s, pid, None, None, None)
        assert counting_rebuild["n"] == 1  # niente ri-rebuild
    # verifica buckets: (2026-01-05,tw) vol2 pos1 neg1; (2026-01-06,ig) vol1 neu1; (NULL,tw) vol1 unk1
    days = {(r["day"], r["channel"]): r for r in rows1}
    assert days[("2026-01-05", "tw")]["vol"] == 2 and days[("2026-01-05", "tw")]["pos"] == 1 and days[("2026-01-05", "tw")]["neg"] == 1
    assert days[(None, "tw")]["vol"] == 1 and days[(None, "tw")]["unk"] == 1


def test_count_change_rebuilds(db_engine, db_org_id, counting_rebuild): ...
def test_rebuild_recheck_is_noop(db_engine, db_org_id, counting_rebuild): ...   # rebuild ×2 -> n==1
def test_unique_blocks_duplicates(db_engine, db_org_id): ...                    # doppia INSERT stessa tripla non-NULL -> IntegrityError
def test_date_channel_filter(db_engine, db_org_id): ...                         # load con frm/to/channel filtra le righe giuste (NULL escluso con filtro data)
def test_spam_dup_excluded_from_store(db_engine, db_org_id): ...                # righe spam/duplicate NON entrano nello store


def test_parity_group_by_live(db_engine, db_org_id):
    """load_daily_rows (materializzato) == GROUP BY live sulle stesse righe (day,channel)."""
    pid = _seed(db_engine, db_org_id, [
        ("a", 0.9, "tw", "2026-01-05", 3, 10), ("b", -0.5, "tw", "2026-01-05", 1, 5),
        ("c", 0.1, "ig", "2026-01-06", 0, 7), ("d", None, "tw", None, 2, 4)])
    S = sessionmaker(bind=db_engine)
    with S() as s:
        mat = daily_store.load_daily_rows(s, pid, None, None, None)
        live = daily_store._live_daily_rows(s, pid, None, None, None)  # helper interno che fa il GROUP BY diretto
    assert sorted(map(_key, mat)) == sorted(map(_key, live))  # _key: tuple ordinata dei campi
```

- [ ] **Step 2.2: Run RED** — `cd backend && python -m pytest tests/test_daily_store.py -x -q -o addopts=""` → FAIL (`ModuleNotFoundError: app.metrics.daily_store`).

- [ ] **Step 2.3: Implementa `backend/app/metrics/daily_store.py`**:

```python
"""Aggregato giornaliero materializzato (tabella metrics_daily).

Pattern theme_store/brand_store: rebuild con lock+re-check sulla riga
index_config, marker count su index_config.metrics_daily_ver, self-heal pigro.
L'ORACOLO del giorno e delle misure sono _utc_day_expr / _INTERACTIONS / le CASE
sentiment di sql_summary (importate, non riscritte) -> parita' per costruzione.
Popolato SOLO per lo stato default (spam esclusi, duplicati esclusi)."""
from sqlalchemy import Float, and_, case, delete, func, select
from sqlalchemy.orm import Session

from app.metrics.sql_summary import _INTERACTIONS, _utc_day_expr
from app.models import Mention
from app.models.index_config import IndexConfig
from app.models.metrics_daily import MetricsDaily

_BATCH = 1000


def use_metrics_daily(exclude_spam: bool, exclude_duplicates: bool, ids: list[int] | None) -> bool:
    """Gate: lo store copre SOLO lo stato default (spam+dup esclusi) e senza brand.
    Seam monkeypatchabile: i parity-test lo forzano a False per esercitare il path live."""
    return bool(exclude_spam) and bool(exclude_duplicates) and ids is None


def metrics_daily_ver_value(db: Session, project_id: int) -> int:
    return db.query(func.count(Mention.id)).filter(Mention.project_id == project_id).scalar() or 0


def _select_grouped(db: Session, project_id: int):
    """SELECT giornaliero (day, channel) sullo stato default. day via _utc_day_expr
    (NULL se published_at NULL). Misure = le STESSE espressioni del path live."""
    day = case((Mention.published_at.isnot(None), _utc_day_expr(db)), else_=None)
    pos = func.sum(case((Mention.sentiment > 0.33, 1), else_=0))
    neg = func.sum(case((Mention.sentiment < -0.33, 1), else_=0))
    neu = func.sum(case(
        (and_(Mention.sentiment.isnot(None), Mention.sentiment <= 0.33, Mention.sentiment >= -0.33), 1), else_=0))
    unk = func.sum(case((Mention.sentiment.is_(None), 1), else_=0))
    return select(
        day.label("day"), Mention.channel.label("channel"),
        func.count().label("vol"),
        pos.label("pos"), neg.label("neg"), neu.label("neu"), unk.label("unk"),
        func.coalesce(func.sum(case((Mention.sentiment.isnot(None), Mention.sentiment), else_=0.0)), 0.0).label("sent_sum"),
        func.sum(case((Mention.sentiment.isnot(None), 1), else_=0)).label("sent_cnt"),
        func.coalesce(func.sum(func.coalesce(Mention.reach, 0)), 0).label("reach"),
        func.coalesce(func.sum(func.coalesce(Mention.engagement, 0.0)), 0.0).label("eng"),
        func.coalesce(func.sum(_INTERACTIONS), 0.0).label("inter"),
    ).where(Mention.project_id == project_id,
            Mention.spam.isnot(True), Mention.is_duplicate.isnot(True)
    ).group_by(day, Mention.channel)


def _insert_grouped(db: Session, project_id: int) -> None:
    rows = db.execute(_select_grouped(db, project_id)).all()
    payload = [{"project_id": project_id, "day": r.day, "channel": r.channel,
                "mention_count": int(r.vol), "pos_count": int(r.pos or 0), "neu_count": int(r.neu or 0),
                "neg_count": int(r.neg or 0), "unk_count": int(r.unk or 0),
                "sent_sum": float(r.sent_sum or 0.0), "sent_cnt": int(r.sent_cnt or 0),
                "reach_sum": int(r.reach or 0), "engagement_sum": float(r.eng or 0.0),
                "interactions_sum": float(r.inter or 0.0)} for r in rows]
    for i in range(0, len(payload), _BATCH):
        db.bulk_insert_mappings(MetricsDaily, payload[i:i + _BATCH])


def rebuild_metrics_daily(db: Session, project_id: int) -> None:
    """DELETE + ripopola per il progetto. Lock sulla riga index_config + re-check
    marker (healer concorrenti serializzano; il 2o e' no-op)."""
    cfg = db.query(IndexConfig).filter(IndexConfig.project_id == project_id).first()
    if cfg is None:
        return
    locked = db.query(IndexConfig).filter(IndexConfig.id == cfg.id).with_for_update().one()
    current = metrics_daily_ver_value(db, project_id)
    if locked.metrics_daily_ver == current:
        db.commit(); return
    db.execute(delete(MetricsDaily).where(MetricsDaily.project_id == project_id))
    _insert_grouped(db, project_id)
    locked.metrics_daily_ver = current
    db.add(locked); db.commit()


def load_daily_rows(db: Session, project_id: int, frm: str | None, to: str | None,
                    channel: str | None) -> list[dict]:
    """Righe (day, channel, misure) dallo store, filtrate per data/canale. Self-heal
    se marker stantio. Filtro-data esclude il bucket day=NULL (come il predicato live)."""
    cfg = db.query(IndexConfig).filter(IndexConfig.project_id == project_id).first()
    if cfg is None or cfg.metrics_daily_ver != metrics_daily_ver_value(db, project_id):
        rebuild_metrics_daily(db, project_id)
    q = db.query(MetricsDaily).filter(MetricsDaily.project_id == project_id)
    if frm:
        q = q.filter(MetricsDaily.day.isnot(None), MetricsDaily.day >= frm)
    if to:
        q = q.filter(MetricsDaily.day.isnot(None), MetricsDaily.day <= to)
    if channel:
        q = q.filter(MetricsDaily.channel == channel)
    return [{"day": r.day, "channel": r.channel, "vol": r.mention_count,
             "pos": r.pos_count, "neu": r.neu_count, "neg": r.neg_count, "unk": r.unk_count,
             "sent_sum": r.sent_sum, "sent_cnt": r.sent_cnt, "reach": r.reach_sum,
             "engagement": r.engagement_sum, "inter": r.interactions_sum} for r in q.all()]
```

Aggiungi anche un helper `_live_daily_rows(db, project_id, frm, to, channel)` che esegue `_select_grouped` con in più il filtro data/canale (via `_summary_where`-like) e mappa allo stesso shape di `load_daily_rows`, per il `test_parity_group_by_live` (Step 2.1). CONTROLLA che i due shape coincidano.

- [ ] **Step 2.4: Run GREEN** — `python -m pytest tests/test_daily_store.py -q -o addopts=""` → PASS.
- [ ] **Step 2.5: Suite intera** — `python -m pytest -q -o addopts=""` → verde.
- [ ] **Step 2.6: SMOKE POSTGRES** — `TEST_DATABASE_URL=... python -m pytest tests/test_daily_store.py -q -o addopts=""` → verde (il lock `with_for_update`, il GROUP BY su `to_char`, i tipi BigInteger/Float sono reali solo qui).
- [ ] **Step 2.7: Commit**
```bash
git add backend/app/metrics/daily_store.py backend/tests/test_daily_store.py
git commit -m "feat(metrics_daily): daily_store (rebuild+self-heal+load, oracolo _utc_day_expr/_INTERACTIONS)" -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

### Task 3: `sql_overview` legge da metrics_daily quando gated

**Files:**
- Modify: `backend/app/metrics/sql_summary.py` (`sql_overview` :116-160)
- Test: `backend/tests/test_metrics_daily_parity.py`

**Interfaces:**
- Consumes: `daily_store.load_daily_rows`.
- Produces: `sql_overview` invariato nella firma/output; nuovo ramo interno gated.

- [ ] **Step 3.1: Test RED** — `backend/tests/test_metrics_daily_parity.py`. Seeda un progetto via API (o direttamente) con mention su più giorni/canali + una senza data + una spam + una duplicate + sentiment misti. Pattern parità (monkeypatch che FORZA il live):

```python
"""Parita' metrics_daily == path live per overview e summary-temporale; fallback per toggle/brand."""
from app.metrics import daily_store, graph_cache


def _force_live(monkeypatch):
    """Disabilita il ramo materializzato (gate->False) -> sql_overview/temporal usano
    il path live a PARITA' di filtri. Funziona perche' sql_overview/sql_summary
    importano `use_metrics_daily` LAZY dentro la funzione (vedi Step 3.2/4.2), quindi
    ne rileggono il valore patchato a ogni chiamata."""
    monkeypatch.setattr(daily_store, "use_metrics_daily", lambda *a, **k: False)


def _both(client, monkeypatch, url):
    from app.metrics import graph_cache
    mat = client.get(url).json()
    graph_cache.panels.clear(); graph_cache.clear(); graph_cache.brand_ids.clear()
    _force_live(monkeypatch)
    live = client.get(url).json()
    return mat, live


def test_overview_parity_default(client, ...):          # no filtro
    mat, live = _both(client, monkeypatch, f"/projects/{pid}/analytics/overview")
    assert mat == live
def test_overview_parity_date_filter(client, ...):      # ?from=..&to=.. (bucket NULL escluso)
def test_overview_parity_channel_filter(client, ...):   # ?channel=tw (bucket NULL-day incluso)
def test_overview_fallback_non_default_toggle(client, ...):  # ?exclude_spam=false -> live, ancora corretto
def test_overview_fallback_brand(client, ...):          # ?brand=X con tracked_brands -> live
```
Fai fallire prima il ramo materializzato non ancora integrato (o affermando che `mat==live` mentre `mat` gira ancora sul live → il test è verde ma NON esercita il ramo; per un RED reale, il primo assert utile è che DOPO l'integrazione `load_daily_rows` viene chiamato per il caso default: aggiungi `test_overview_uses_store_when_default` che monkeypatcha `daily_store.load_daily_rows` con un contatore e verifica `called==1` sul caso default e `called==0` con `exclude_spam=false`/`brand`).

- [ ] **Step 3.2: Implementa il ramo gated in `sql_overview`** — dopo aver costruito `conds`, se gated leggi dallo store e aggrega per canale in Python (INCLUDENDO il bucket NULL-day quando non c'è filtro data). Struttura:

```python
def sql_overview(db, project_id, frm, to, channel, exclude_spam=True, exclude_duplicates=True, ids=None):
    from app.metrics.daily_store import use_metrics_daily, load_daily_rows  # LAZY: evita ciclo daily_store<->sql_summary
    if use_metrics_daily(exclude_spam, exclude_duplicates, ids):
        drows = load_daily_rows(db, project_id, frm, to, channel)
        return _overview_from_daily(drows)
    # ... PATH LIVE ATTUALE INVARIATO (il codice esistente) ...
```
`_overview_from_daily(drows)`: aggrega `drows` per `channel` (somma vol/pos/neu/neg/unk/reach/eng/inter su tutti i day incl. NULL), poi produce ESATTAMENTE lo stesso dict del path live: `total_mentions=sum(vol)`, `total_reach=sum(int(reach))`, `total_engagement=round(sum(float(eng)),4)`, `total_interactions=round(sum(float(inter)))`, `sentiment_breakdown` (somma pos/neu/neg/unk), `channel_breakdown` per canale con lo **stesso sort** `key=lambda x:(-x["volume"], str(x["channel"]))`. Rispetta ESATTAMENTE i `round`/`int`/`float` del path live (§ estrazione).

- [ ] **Step 3.3: Run GREEN + suite + Postgres** — parità verde, fallback verde, suite intera verde, smoke Postgres su `test_metrics_daily_parity.py`.
- [ ] **Step 3.4: Commit** (`feat(metrics_daily): sql_overview legge dallo store nel caso default`).

---

### Task 4: `temporal()`/`sql_summary` legge da metrics_daily quando gated

**Files:**
- Modify: `backend/app/metrics/sql_summary.py` (`temporal` :199-271; `sql_summary` :701+ passa il gate)
- Test: estende `backend/tests/test_metrics_daily_parity.py`

**Interfaces:**
- Consumes: `daily_store.load_daily_rows`.
- Produces: `temporal(db, conds, k, daily_rows=None)` — se `daily_rows` è passato usa quelli (day non NULL) al posto della query interna; il resto (rollup Python) INVARIATO.

- [ ] **Step 4.1: Test RED** — aggiungi a `test_metrics_daily_parity.py`: `test_summary_temporal_parity_default/date/channel` (confronta `weekly_trend`, `sentiment_over_time`, `weekly_interactions`, `peaks`, `trend` tra materializzato e `_force_live`) + `test_summary_fallback_non_default_toggle` + `test_summary_fallback_brand`. RED reale: contatore su `load_daily_rows`, `called==1` per default, `0` per toggle/brand.

- [ ] **Step 4.2: Implementa** — `temporal(db, conds, k, daily_rows=None)`: se `daily_rows is None` → esegue la query interna attuale (INVARIATA); altrimenti costruisce `rows` iterando `daily_rows` **con `day` non NULL** e mappandoli allo shape che il rollup si aspetta (`r.day, r.ch, r.vol, r.sent_sum, r.sent_cnt, r.pos, r.neg, r.neu, r.inter`). Il resto di `temporal` (i due loop di rollup, `_peaks_from_weeks`, i `sorted`) resta byte-identico. In `sql_summary`, prima di chiamare `temporal`, calcola il gate e i daily rows:

```python
    from app.metrics.daily_store import use_metrics_daily, load_daily_rows  # LAZY: evita ciclo
    daily = None
    if use_metrics_daily(exclude_spam, exclude_duplicates, ids):
        daily = load_daily_rows(db, project_id, frm, to, channel)
    temp = temporal(db, conds, k, daily_rows=daily)
```
(NB `temporal` usa `daily_rows` solo per la query dei bucket-giorno; NON tocca `channel_breakdown`/`conversation_types`/`peaks-context`/audience che restano live come oggi.) **ATTENZIONE**: `sql_overview` e `temporal` filtrano il bucket NULL diversamente — `temporal` esclude sempre `day=NULL` (parità con `WHERE published_at.isnot(None)`); `load_daily_rows` con `frm`/`to` già lo esclude, ma senza filtro-data va escluso DENTRO `temporal` (`if r["day"] is None: continue`).

- [ ] **Step 4.3: Run GREEN + suite + Postgres** — parità (incl. peaks/sentiment_over_time/weekly_interactions) verde; fallback verde; suite intera verde; smoke Postgres.
- [ ] **Step 4.4: Commit** (`feat(metrics_daily): temporal/summary legge dallo store nel caso default`).

---

### Task 5: Trigger eager (ingest confirm + fine job sentiment)

**Files:**
- Modify: `backend/app/api/ingest.py` (:266, dopo `append_brand_assignments`)
- Modify: `backend/app/api/sentiment.py` (:73-75, nel `finally`)
- Test: `backend/tests/test_metrics_daily_triggers.py`

**Interfaces:**
- Consumes: `daily_store.rebuild_metrics_daily`.

- [ ] **Step 5.1: Test RED** — `test_metrics_daily_triggers.py`:
  - `test_ingest_confirm_rebuilds`: monkeypatcha `app.metrics.daily_store.rebuild_metrics_daily` con un contatore, esegue preview→confirm minimo (specchia `test_ingest_confirm_api.py`), verifica `called>=1`.
  - `test_sentiment_job_rebuilds`: monkeypatcha il rebuild + usa `FakeSentimentScorer` via DI (come `test_sentiment_enrich.py`), avvia un job su righe `sentiment IS NULL`, verifica che a fine job `rebuild_metrics_daily` sia stato chiamato (con la sua sessione fresca).

- [ ] **Step 5.2: Implementa** —
  In `backend/app/api/ingest.py`, subito dopo `append_brand_assignments(db, project_id, done_dataset_ids)`:
```python
    from app.metrics.daily_store import rebuild_metrics_daily
    rebuild_metrics_daily(db, project_id)
```
  In `backend/app/api/sentiment.py`, nel `finally` DOPO i tre `graph_cache.*.clear()`, con **sessione fresca** (il `db` del job è già chiuso):
```python
        try:
            from app.metrics.daily_store import rebuild_metrics_daily
            fresh = _session_factory()()
            try:
                rebuild_metrics_daily(fresh, project_id)
            finally:
                fresh.close()
        except Exception:
            pass  # best-effort: il prossimo ingest/self-heal ricostruisce
```

- [ ] **Step 5.3: Run GREEN + suite + Postgres** — verde.
- [ ] **Step 5.4: Commit** (`feat(metrics_daily): rebuild eager al confirm ingest e a fine job sentiment`).

---

## Accettazione live (finishing, fuori dai task)

Deploy su :8002 (migrazione all'avvio). Su Test01 (proj 50): con filtro-data ad-hoc (es. `?from=2026-02-01&to=2026-02-28`) `GET /analytics/overview` e `/analytics/summary` rispondono <1s post-rebuild (prima: secondi a scansionare); confronto visivo col path live (toggle spam off → path live, numeri coerenti). Log/EXPLAIN opzionale per confermare la lettura da `metrics_daily`.
