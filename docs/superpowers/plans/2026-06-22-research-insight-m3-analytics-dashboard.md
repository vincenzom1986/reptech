# Research.Insight — M3: Dashboard analytics + indici proprietari — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Trasformare le mentions normalizzate in una dashboard interattiva (trend, sentiment, canali, top post/autori) con i due indici proprietari (Visibilità 0–100, Impatto Reputazionale −100…+100), calcolati on-the-fly e con pesi configurabili.

**Architecture:** Moduli `metrics/` puri e testabili (`indices.py` per gli indici, `aggregate.py` per le aggregazioni della dashboard); endpoint FastAPI che filtrano le mentions via SQL (WHERE indicizzato) e aggregano in Python (volumi attuali single-user); `IndexConfig` per progetto (default + pannello editabile). Frontend React+Recharts con tab "Dati"/"Dashboard".

**Tech Stack:** Python 3.11+, FastAPI, SQLAlchemy 2.0, Alembic, Polars/SQL; React 18 + TS + Vite + Tailwind + **Recharts**; pytest, Vitest, Playwright (verifica).

## Global Constraints

- **Python 3.11+, Node 20+.** Test backend su SQLite in-memory → **tipi portabili** (`JSON`, non `JSONB`); evitare funzioni SQL dialetto-specifiche (l'aggregazione avviene in Python su righe filtrate).
- **Schema canonico mention invariato** (M1/M2). Sentiment float ∈ [−1,+1].
- **Indici (default dello spec):** pesi Visibilità `reach 0.40 / volume 0.25 / audience 0.20 / amplification 0.15`; `use_engagement_fallback=True`; `authority_weighting=True`. Authority = `log1p(follower)` scalato in `[0.5, 1.5]`. Normalizzazione = `log1p` + min-max **sui bucket giornalieri del progetto** (comparison set = solo progetto corrente).
- **Soglie sentiment (breakdown):** `positive` se `> 0.33`, `negative` se `< -0.33`, `neutral` altrimenti, `unknown` se `null`.
- **Aggregazioni on-the-fly** per richiesta: nessuna tabella `metrics_daily`, nessun job async, nessun enrichment (rimandati).
- **Direzione di prodotto:** M3 interno single-user, ma tutto **scoped per `project_id`** e modulare (no lock-in single-user); auth/multi-tenant/billing fuori scope.
- **No secrets in code.** Conventional Commits; ogni messaggio termina con il trailer `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

---

## File Structure

**Backend — creati:**
- `backend/app/metrics/__init__.py` (vuoto)
- `backend/app/metrics/indices.py` — `DEFAULT_INDEX_CONFIG`, `normalize_series`, `authority`, `visibility_index`, `reputational_impact_index`.
- `backend/app/metrics/aggregate.py` — `summarize`, `daily_visibility_components` (+ helper interni).
- `backend/app/models/index_config.py` — `IndexConfig`.
- `backend/app/schemas/analytics.py` — pydantic per summary/indices/index-config.
- `backend/app/api/analytics.py` — `summary`, `indices`, `index-config` GET/PUT.
- `backend/alembic/versions/<rev>_m3_analytics.py` — migration.
- Test: `backend/tests/test_indices.py`, `test_aggregate.py`, `test_index_config_model.py`, `test_index_config_api.py`, `test_analytics_summary_api.py`, `test_analytics_indices_api.py`.

**Backend — modificati:**
- `backend/app/models/__init__.py` — registra `IndexConfig`.
- `backend/app/main.py` — include `analytics.router`.

**Frontend — creati/modificati:**
- `frontend/package.json` — aggiunge `recharts`.
- `frontend/src/api.ts` — funzioni/tipi analytics + index-config.
- `frontend/src/api.test.ts` — test nuova funzione.
- `frontend/src/dashboardData.ts` — helper puro di trasformazione per i grafici (+ `dashboardData.test.ts`).
- `frontend/src/components/dashboard/Dashboard.tsx`, `Filters.tsx`, `IndexCard.tsx`, `TrendChart.tsx`, `SentimentChart.tsx`, `ChannelChart.tsx`, `TopList.tsx`, `IndexSettings.tsx`.
- `frontend/src/App.tsx` — tab "Dati"/"Dashboard".

---

## Task 1: Modulo indici puro (`metrics/indices.py`)

**Files:**
- Create: `backend/app/metrics/__init__.py` (vuoto), `backend/app/metrics/indices.py`
- Test: `backend/tests/test_indices.py`

**Interfaces:**
- Consumes: stdlib `math.log1p`.
- Produces:
  - `DEFAULT_INDEX_CONFIG: dict`
  - `normalize_series(values: list[float]) -> list[float]`
  - `authority(followers: float | None, max_log_followers: float, enabled: bool) -> float`
  - `visibility_index(daily_components: list[dict], weights: dict) -> dict` → `{"value": float, "series": [{"date": str, "value": float}]}`
  - `reputational_impact_index(mentions: list[dict], config: dict) -> dict` → `{"value": float, "series": [...], "coverage": float, "fallbacks": list[str]}`

- [ ] **Step 1: Scrivi il test — `backend/tests/test_indices.py`**

```python
from app.metrics.indices import (
    DEFAULT_INDEX_CONFIG,
    authority,
    normalize_series,
    reputational_impact_index,
    visibility_index,
)


def test_normalize_series_minmax_log():
    assert normalize_series([0.0, 10.0]) == [0.0, 1.0]


def test_normalize_series_constant_and_zero():
    assert normalize_series([5.0, 5.0]) == [1.0, 1.0]
    assert normalize_series([0.0, 0.0]) == [0.0, 0.0]
    assert normalize_series([7.0]) == [1.0]


def test_authority_bounds_and_disabled():
    from math import log1p
    assert authority(0, 2.0, True) == 0.5
    f = 1000.0
    assert authority(f, log1p(f), True) == 1.5
    assert authority(50, 4.0, False) == 1.0
    assert authority(50, 0.0, True) == 1.0  # no follower data anywhere


def test_visibility_index_two_days():
    comps = [
        {"date": "2026-05-01", "reach": 0, "volume": 0, "audience": 0, "amplification": 0},
        {"date": "2026-05-02", "reach": 10, "volume": 10, "audience": 10, "amplification": 10},
    ]
    out = visibility_index(comps, DEFAULT_INDEX_CONFIG["visibility_weights"])
    assert out["value"] == 50.0
    assert out["series"] == [
        {"date": "2026-05-01", "value": 0.0},
        {"date": "2026-05-02", "value": 100.0},
    ]


def test_reputational_balanced_is_zero():
    mentions = [
        {"sentiment": 1.0, "reach": 10, "engagement": None, "author_followers": None, "published_at": "2026-05-01T00:00:00"},
        {"sentiment": -1.0, "reach": 10, "engagement": None, "author_followers": None, "published_at": "2026-05-01T00:00:00"},
    ]
    out = reputational_impact_index(mentions, DEFAULT_INDEX_CONFIG)
    assert out["value"] == 0.0
    assert out["coverage"] == 1.0
    assert any("authority" in f for f in out["fallbacks"])


def test_reputational_coverage_and_engagement_fallback():
    mentions = [
        {"sentiment": 1.0, "reach": None, "engagement": 5.0, "author_followers": None, "published_at": "2026-05-01T00:00:00"},
        {"sentiment": None, "reach": 10, "engagement": None, "author_followers": None, "published_at": "2026-05-01T00:00:00"},
    ]
    out = reputational_impact_index(mentions, DEFAULT_INDEX_CONFIG)
    assert out["value"] == 100.0
    assert out["coverage"] == 0.5
    assert any("engagement" in f for f in out["fallbacks"])


def test_reputational_no_sentiment():
    out = reputational_impact_index([{"sentiment": None, "reach": 1}], DEFAULT_INDEX_CONFIG)
    assert out["value"] == 0.0
    assert out["coverage"] == 0.0
```

- [ ] **Step 2: Esegui il test (deve fallire)**

Run: `cd backend && source .venv/bin/activate && pytest tests/test_indices.py -v`
Expected: FAIL con `ModuleNotFoundError: No module named 'app.metrics'`.

- [ ] **Step 3: Crea `backend/app/metrics/__init__.py` (vuoto) e `backend/app/metrics/indices.py`**

`__init__.py`: file vuoto.

`indices.py`:
```python
from __future__ import annotations

from math import log1p

DEFAULT_INDEX_CONFIG: dict = {
    "visibility_weights": {"reach": 0.40, "volume": 0.25, "audience": 0.20, "amplification": 0.15},
    "use_engagement_fallback": True,
    "authority_weighting": True,
}

_VIS_COMPONENTS = ("reach", "volume", "audience", "amplification")


def normalize_series(values: list[float]) -> list[float]:
    logs = [log1p(v) if v and v > 0 else 0.0 for v in values]
    lo, hi = min(logs), max(logs)
    if hi == lo:
        return [1.0 if x > 0 else 0.0 for x in logs]
    return [(x - lo) / (hi - lo) for x in logs]


def authority(followers: float | None, max_log_followers: float, enabled: bool) -> float:
    if not enabled or max_log_followers <= 0:
        return 1.0
    value = 0.5 + (log1p(followers or 0.0) / max_log_followers)
    return max(0.5, min(1.5, value))


def visibility_index(daily_components: list[dict], weights: dict) -> dict:
    if not daily_components:
        return {"value": 0.0, "series": []}
    normalized = {
        key: normalize_series([float(d.get(key) or 0.0) for d in daily_components])
        for key in _VIS_COMPONENTS
    }
    series = []
    for i, day in enumerate(daily_components):
        score = 100.0 * sum(float(weights.get(k, 0.0)) * normalized[k][i] for k in _VIS_COMPONENTS)
        series.append({"date": day["date"], "value": round(score, 2)})
    value = round(sum(s["value"] for s in series) / len(series), 2)
    return {"value": value, "series": series}


def reputational_impact_index(mentions: list[dict], config: dict) -> dict:
    use_engagement = config.get("use_engagement_fallback", True)
    authority_on = config.get("authority_weighting", True)
    total = len(mentions)
    with_sentiment = [m for m in mentions if m.get("sentiment") is not None]
    coverage = round(len(with_sentiment) / total, 4) if total else 0.0

    if not with_sentiment:
        return {"value": 0.0, "series": [], "coverage": coverage,
                "fallbacks": ["nessuna mention con sentiment"]}

    max_log_followers = max((log1p(float(m.get("author_followers") or 0.0)) for m in with_sentiment), default=0.0)
    engagement_fallbacks = 0
    num = 0.0
    den = 0.0
    by_day: dict[str, list[float]] = {}

    for m in with_sentiment:
        reach = m.get("reach")
        engagement = m.get("engagement")
        if reach is not None:
            base = float(reach)
        elif use_engagement and engagement is not None:
            base = float(engagement)
            engagement_fallbacks += 1
        else:
            base = 1.0
        weight = base * authority(m.get("author_followers"), max_log_followers, authority_on)
        sentiment = float(m["sentiment"])
        num += sentiment * weight
        den += weight
        day = (m.get("published_at") or "")[:10] or "—"
        bucket = by_day.setdefault(day, [0.0, 0.0])
        bucket[0] += sentiment * weight
        bucket[1] += weight

    value = round(100.0 * num / den, 2) if den else 0.0
    series = [
        {"date": day, "value": round(100.0 * n / d, 2) if d else 0.0}
        for day, (n, d) in sorted(by_day.items())
    ]
    fallbacks: list[str] = []
    if engagement_fallbacks:
        fallbacks.append(f"engagement usato come peso per {engagement_fallbacks} mention senza reach")
    if authority_on and max_log_followers <= 0:
        fallbacks.append("authority neutra: nessun dato follower")
    return {"value": value, "series": series, "coverage": coverage, "fallbacks": fallbacks}
```

- [ ] **Step 4: Esegui il test (deve passare)**

Run: `cd backend && pytest tests/test_indices.py -v`
Expected: tutti PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/metrics/__init__.py backend/app/metrics/indices.py backend/tests/test_indices.py
git commit -m "feat: modulo puro indici proprietari (visibilità + impatto reputazionale)"
```

---

## Task 2: Aggregazioni dashboard (`metrics/aggregate.py`)

**Files:**
- Create: `backend/app/metrics/aggregate.py`
- Test: `backend/tests/test_aggregate.py`

**Interfaces:**
- Consumes: stdlib (`collections`).
- Produces:
  - `summarize(rows: list[dict], top_n: int = 10) -> dict` con chiavi `total_mentions, total_reach, total_engagement, sentiment_breakdown, trend, channel_breakdown, top_authors, top_posts`.
  - `daily_visibility_components(rows: list[dict]) -> list[dict]` → `[{"date", "reach", "volume", "audience", "amplification"}]` (ordinato per data; esclude righe senza `published_at`).

- [ ] **Step 1: Scrivi il test — `backend/tests/test_aggregate.py`**

```python
from app.metrics.aggregate import daily_visibility_components, summarize

ROWS = [
    {"id": 1, "author_handle": "@joe", "text": "love", "channel": "instagram", "sentiment": 1.0,
     "reach": 100, "engagement": 5.0, "likes": 5, "shares": 2, "author_followers": 10,
     "published_at": "2026-05-01T00:00:00"},
    {"id": 2, "author_handle": "@ann", "text": "hate", "channel": "x", "sentiment": -1.0,
     "reach": 50, "engagement": 2.0, "likes": 0, "shares": 0, "author_followers": 0,
     "published_at": "2026-05-02T00:00:00"},
    {"id": 3, "author_handle": "@joe", "text": "meh", "channel": "instagram", "sentiment": 0.0,
     "reach": 10, "engagement": 1.0, "likes": 1, "shares": 1, "author_followers": 10,
     "published_at": "2026-05-01T00:00:00"},
]


def test_summarize_totals_and_sentiment():
    s = summarize(ROWS)
    assert s["total_mentions"] == 3
    assert s["total_reach"] == 160
    assert s["total_engagement"] == 8.0
    assert s["sentiment_breakdown"] == {"positive": 1, "neutral": 1, "negative": 1, "unknown": 0}


def test_summarize_trend_and_channels():
    s = summarize(ROWS)
    assert s["trend"] == [
        {"date": "2026-05-01", "volume": 2, "avg_sentiment": 0.5},
        {"date": "2026-05-02", "volume": 1, "avg_sentiment": -1.0},
    ]
    assert s["channel_breakdown"] == [
        {"channel": "instagram", "volume": 2},
        {"channel": "x", "volume": 1},
    ]


def test_summarize_top_authors_and_posts():
    s = summarize(ROWS)
    assert s["top_authors"][0] == {"author_handle": "@joe", "volume": 2, "reach": 110}
    assert [p["id"] for p in s["top_posts"]] == [1, 2, 3]


def test_daily_visibility_components():
    comps = daily_visibility_components(ROWS)
    assert comps == [
        {"date": "2026-05-01", "reach": 110.0, "volume": 2, "audience": 20.0, "amplification": 3.0},
        {"date": "2026-05-02", "reach": 50.0, "volume": 1, "audience": 0.0, "amplification": 0.0},
    ]
```

- [ ] **Step 2: Esegui il test (deve fallire)**

Run: `cd backend && pytest tests/test_aggregate.py -v`
Expected: FAIL con `ModuleNotFoundError`.

- [ ] **Step 3: Crea `backend/app/metrics/aggregate.py`**

```python
from __future__ import annotations

from collections import defaultdict


def _bucket_sentiment(value: float | None) -> str:
    if value is None:
        return "unknown"
    if value > 0.33:
        return "positive"
    if value < -0.33:
        return "negative"
    return "neutral"


def _num(value) -> float:
    return float(value) if value is not None else 0.0


def _day(row: dict) -> str | None:
    pub = row.get("published_at")
    return pub[:10] if pub else None


def summarize(rows: list[dict], top_n: int = 10) -> dict:
    total_reach = sum(int(_num(r.get("reach"))) for r in rows)
    total_engagement = round(sum(_num(r.get("engagement")) for r in rows), 4)

    sentiment_breakdown = {"positive": 0, "neutral": 0, "negative": 0, "unknown": 0}
    for r in rows:
        sentiment_breakdown[_bucket_sentiment(r.get("sentiment"))] += 1

    trend_acc: dict[str, list[float]] = defaultdict(lambda: [0, 0.0, 0])  # volume, sentiment_sum, sentiment_count
    for r in rows:
        day = _day(r)
        if day is None:
            continue
        acc = trend_acc[day]
        acc[0] += 1
        if r.get("sentiment") is not None:
            acc[1] += float(r["sentiment"])
            acc[2] += 1
    trend = [
        {"date": day, "volume": v, "avg_sentiment": round(s / c, 4) if c else None}
        for day, (v, s, c) in sorted(trend_acc.items())
    ]

    channel_acc: dict = defaultdict(int)
    for r in rows:
        channel_acc[r.get("channel")] += 1
    channel_breakdown = [
        {"channel": ch, "volume": vol}
        for ch, vol in sorted(channel_acc.items(), key=lambda kv: (-kv[1], str(kv[0])))
    ]

    author_acc: dict = defaultdict(lambda: [0, 0])  # volume, reach
    for r in rows:
        handle = r.get("author_handle")
        if handle is None:
            continue
        a = author_acc[handle]
        a[0] += 1
        a[1] += int(_num(r.get("reach")))
    top_authors = [
        {"author_handle": h, "volume": v, "reach": reach}
        for h, (v, reach) in sorted(author_acc.items(), key=lambda kv: (-kv[1][1], -kv[1][0]))
    ][:top_n]

    top_posts = [
        {
            "id": r.get("id"), "author_handle": r.get("author_handle"), "text": r.get("text"),
            "reach": r.get("reach"), "engagement": r.get("engagement"), "likes": r.get("likes"),
            "published_at": r.get("published_at"),
        }
        for r in sorted(rows, key=lambda r: (-int(_num(r.get("reach"))), -_num(r.get("engagement"))))
    ][:top_n]

    return {
        "total_mentions": len(rows),
        "total_reach": total_reach,
        "total_engagement": total_engagement,
        "sentiment_breakdown": sentiment_breakdown,
        "trend": trend,
        "channel_breakdown": channel_breakdown,
        "top_authors": top_authors,
        "top_posts": top_posts,
    }


def daily_visibility_components(rows: list[dict]) -> list[dict]:
    acc: dict[str, dict] = {}
    for r in rows:
        day = _day(r)
        if day is None:
            continue
        bucket = acc.setdefault(day, {"date": day, "reach": 0.0, "volume": 0, "audience": 0.0, "amplification": 0.0})
        bucket["reach"] += _num(r.get("reach"))
        bucket["volume"] += 1
        bucket["audience"] += _num(r.get("author_followers"))
        bucket["amplification"] += _num(r.get("shares"))
    return [acc[day] for day in sorted(acc)]
```

- [ ] **Step 4: Esegui il test (deve passare)**

Run: `cd backend && pytest tests/test_aggregate.py -v`
Expected: tutti PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/metrics/aggregate.py backend/tests/test_aggregate.py
git commit -m "feat: aggregazioni dashboard (summary + componenti visibilità giornalieri)"
```

---

## Task 3: Modello `IndexConfig` + migration

**Files:**
- Create: `backend/app/models/index_config.py`, `backend/tests/test_index_config_model.py`, `backend/alembic/versions/<rev>_m3_analytics.py`
- Modify: `backend/app/models/__init__.py`

**Interfaces:**
- Consumes: `app.db:Base`.
- Produces: `IndexConfig(id:int, project_id:int unique, config:dict, created_at, updated_at)`.

- [ ] **Step 1: Scrivi il test — `backend/tests/test_index_config_model.py`**

```python
from sqlalchemy.orm import sessionmaker

from app.models import IndexConfig, Project


def test_index_config_roundtrip(db_engine):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P")
        s.add(p)
        s.flush()
        cfg = IndexConfig(project_id=p.id, config={"visibility_weights": {"reach": 0.4}})
        s.add(cfg)
        s.commit()
        loaded = s.query(IndexConfig).one()
        assert loaded.project_id == p.id
        assert loaded.config["visibility_weights"]["reach"] == 0.4
```

- [ ] **Step 2: Esegui il test (deve fallire)**

Run: `cd backend && pytest tests/test_index_config_model.py -v`
Expected: FAIL con `ImportError: cannot import name 'IndexConfig'`.

- [ ] **Step 3: Crea `backend/app/models/index_config.py`**

```python
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, func
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

from app.db import Base


class IndexConfig(Base):
    __tablename__ = "index_config"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), unique=True, index=True)
    config: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None, onupdate=func.now())
```

- [ ] **Step 4: Registra il modello in `backend/app/models/__init__.py`**

```python
from app.models.project import Project
from app.models.dataset import Dataset
from app.models.mention import Mention
from app.models.mapping_template import MappingTemplate
from app.models.index_config import IndexConfig

__all__ = ["Project", "Dataset", "Mention", "MappingTemplate", "IndexConfig"]
```

- [ ] **Step 5: Esegui il test modello (deve passare)**

Run: `cd backend && pytest tests/test_index_config_model.py -v`
Expected: PASS.

- [ ] **Step 6: Crea la migration a mano — `backend/alembic/versions/<rev>_m3_analytics.py`**

Trova l'attuale head (`cd backend && alembic heads` → deve essere `a1b2c3d4e5f6`). Crea il file con `down_revision = "a1b2c3d4e5f6"` e una revisione stabile (es. `b2c3d4e5f6a7`):
```python
"""m3 analytics: index_config + indice composito mentions

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
"""
from alembic import op
import sqlalchemy as sa

revision = "b2c3d4e5f6a7"
down_revision = "a1b2c3d4e5f6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "index_config",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("config", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id"),
    )
    op.create_index(op.f("ix_index_config_project_id"), "index_config", ["project_id"], unique=False)
    op.create_index("ix_mentions_project_published_channel", "mentions", ["project_id", "published_at", "channel"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_mentions_project_published_channel", table_name="mentions")
    op.drop_index(op.f("ix_index_config_project_id"), table_name="index_config")
    op.drop_table("index_config")
```

- [ ] **Step 7: Verifica un solo head**

Run: `cd backend && pytest tests/test_migration.py -v`
Expected: `test_single_head_revision PASSED`.

- [ ] **Step 8: Commit**

```bash
git add backend/app/models/ backend/alembic/versions/ backend/tests/test_index_config_model.py
git commit -m "feat: modello IndexConfig + migration M3 (index_config + indice composito mentions)"
```

---

## Task 4: Schemi analytics + API `index-config` (GET/PUT)

**Files:**
- Create: `backend/app/schemas/analytics.py`, `backend/app/api/analytics.py`, `backend/tests/test_index_config_api.py`
- Modify: `backend/app/main.py`

**Interfaces:**
- Consumes: `app.metrics.indices:DEFAULT_INDEX_CONFIG`, `app.models:IndexConfig, Project`, `app.db:get_db`.
- Produces:
  - Pydantic `IndexConfigOut(project_id:int, config:dict)`, `IndexConfigUpdate(config:dict)`.
  - Router `app.api.analytics:router`: `GET /projects/{id}/index-config`, `PUT /projects/{id}/index-config`.

- [ ] **Step 1: Scrivi il test — `backend/tests/test_index_config_api.py`**

```python
def test_get_index_config_seeds_defaults(client):
    project = client.post("/projects", json={"name": "P"}).json()
    resp = client.get(f"/projects/{project['id']}/index-config")
    assert resp.status_code == 200
    cfg = resp.json()["config"]
    assert cfg["visibility_weights"]["reach"] == 0.40
    assert cfg["authority_weighting"] is True


def test_put_index_config_updates(client):
    project = client.post("/projects", json={"name": "P"}).json()
    new = {
        "visibility_weights": {"reach": 0.5, "volume": 0.2, "audience": 0.2, "amplification": 0.1},
        "use_engagement_fallback": False,
        "authority_weighting": False,
    }
    resp = client.put(f"/projects/{project['id']}/index-config", json={"config": new})
    assert resp.status_code == 200
    assert resp.json()["config"]["visibility_weights"]["reach"] == 0.5
    again = client.get(f"/projects/{project['id']}/index-config").json()
    assert again["config"]["use_engagement_fallback"] is False


def test_put_index_config_rejects_bad_weights(client):
    project = client.post("/projects", json={"name": "P"}).json()
    bad = {"visibility_weights": {"reach": 0.9, "volume": 0.9, "audience": 0.0, "amplification": 0.0},
           "use_engagement_fallback": True, "authority_weighting": True}
    resp = client.put(f"/projects/{project['id']}/index-config", json={"config": bad})
    assert resp.status_code == 422
```

- [ ] **Step 2: Esegui il test (deve fallire)**

Run: `cd backend && pytest tests/test_index_config_api.py -v`
Expected: FAIL con 404 (route assente).

- [ ] **Step 3: Crea `backend/app/schemas/analytics.py`**

```python
from pydantic import BaseModel


class IndexConfigOut(BaseModel):
    project_id: int
    config: dict


class IndexConfigUpdate(BaseModel):
    config: dict
```

- [ ] **Step 4: Crea `backend/app/api/analytics.py`**

```python
import copy

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.metrics.indices import DEFAULT_INDEX_CONFIG
from app.models import IndexConfig, Project
from app.schemas.analytics import IndexConfigOut, IndexConfigUpdate

router = APIRouter(tags=["analytics"])


def _require_project(db: Session, project_id: int) -> Project:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


def _get_or_seed_config(db: Session, project_id: int) -> IndexConfig:
    cfg = db.query(IndexConfig).filter(IndexConfig.project_id == project_id).first()
    if cfg is None:
        cfg = IndexConfig(project_id=project_id, config=copy.deepcopy(DEFAULT_INDEX_CONFIG))
        db.add(cfg)
        db.commit()
        db.refresh(cfg)
    return cfg


def _validate_config(config: dict) -> None:
    weights = config.get("visibility_weights")
    if not isinstance(weights, dict):
        raise HTTPException(status_code=422, detail="visibility_weights mancante")
    total = sum(float(weights.get(k, 0.0)) for k in ("reach", "volume", "audience", "amplification"))
    if abs(total - 1.0) > 0.01:
        raise HTTPException(status_code=422, detail=f"i pesi devono sommare a 1.0 (ora {total:.2f})")


@router.get("/projects/{project_id}/index-config", response_model=IndexConfigOut)
def get_index_config(project_id: int, db: Session = Depends(get_db)) -> IndexConfigOut:
    _require_project(db, project_id)
    cfg = _get_or_seed_config(db, project_id)
    return IndexConfigOut(project_id=project_id, config=cfg.config)


@router.put("/projects/{project_id}/index-config", response_model=IndexConfigOut)
def put_index_config(project_id: int, payload: IndexConfigUpdate, db: Session = Depends(get_db)) -> IndexConfigOut:
    _require_project(db, project_id)
    _validate_config(payload.config)
    cfg = _get_or_seed_config(db, project_id)
    cfg.config = payload.config
    db.add(cfg)
    db.commit()
    db.refresh(cfg)
    return IndexConfigOut(project_id=project_id, config=cfg.config)
```

- [ ] **Step 5: Includi il router in `backend/app/main.py`**

```python
from app.api import projects, ingest, mentions, schema, analytics
...
app.include_router(analytics.router)
```

- [ ] **Step 6: Esegui il test (deve passare)**

Run: `cd backend && pytest tests/test_index_config_api.py -v`
Expected: 3 PASS.

- [ ] **Step 7: Commit**

```bash
git add backend/app/schemas/analytics.py backend/app/api/analytics.py backend/app/main.py backend/tests/test_index_config_api.py
git commit -m "feat: API index-config (GET con seeding default, PUT con validazione pesi)"
```

---

## Task 5: API `analytics/summary`

**Files:**
- Modify: `backend/app/api/analytics.py`
- Test: `backend/tests/test_analytics_summary_api.py`

**Interfaces:**
- Consumes: `app.metrics.aggregate:summarize`, `app.models:Mention`, filtri query.
- Produces: `GET /projects/{id}/analytics/summary?from=&to=&channel=` → dict di `summarize`.

- [ ] **Step 1: Scrivi il test — `backend/tests/test_analytics_summary_api.py`**

```python
from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.models import Mention, Project


def _seed(db_engine):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P")
        s.add(p)
        s.flush()
        rows = [
            Mention(project_id=p.id, author_handle="@joe", text="love", channel="instagram",
                    sentiment=1.0, reach=100, engagement=5.0, likes=5, shares=2, author_followers=10,
                    published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)),
            Mention(project_id=p.id, author_handle="@ann", text="hate", channel="x",
                    sentiment=-1.0, reach=50, engagement=2.0, likes=0, shares=0, author_followers=0,
                    published_at=datetime(2026, 5, 2, tzinfo=timezone.utc)),
            Mention(project_id=p.id, author_handle="@joe", text="meh", channel="instagram",
                    sentiment=0.0, reach=10, engagement=1.0, likes=1, shares=1, author_followers=10,
                    published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)),
        ]
        s.add_all(rows)
        s.commit()
        return p.id


def test_summary_aggregates(client, db_engine):
    pid = _seed(db_engine)
    body = client.get(f"/projects/{pid}/analytics/summary").json()
    assert body["total_mentions"] == 3
    assert body["sentiment_breakdown"] == {"positive": 1, "neutral": 1, "negative": 1, "unknown": 0}
    assert body["channel_breakdown"][0]["channel"] == "instagram"
    assert body["top_authors"][0]["author_handle"] == "@joe"


def test_summary_filters_by_channel_and_date(client, db_engine):
    pid = _seed(db_engine)
    only_x = client.get(f"/projects/{pid}/analytics/summary?channel=x").json()
    assert only_x["total_mentions"] == 1
    may1 = client.get(f"/projects/{pid}/analytics/summary?from=2026-05-01&to=2026-05-01").json()
    assert may1["total_mentions"] == 2
```

> Nota: `client` e `db_engine` condividono lo stesso engine SQLite (vedi `conftest.py`), quindi i dati seed via `db_engine` sono visibili all'API.

- [ ] **Step 2: Esegui il test (deve fallire)**

Run: `cd backend && pytest tests/test_analytics_summary_api.py -v`
Expected: FAIL con 404.

- [ ] **Step 3: Aggiungi a `backend/app/api/analytics.py` il fetch filtrato + l'endpoint summary**

Aggiungi gli import in testa:
```python
from datetime import date, datetime, time

from fastapi import Query
from sqlalchemy import select

from app.metrics.aggregate import summarize
from app.models import Mention

_MENTION_COLUMNS = (
    "id", "author_handle", "author_name", "text", "channel", "sentiment",
    "reach", "engagement", "likes", "comments", "shares", "views",
    "author_followers", "published_at", "language", "media_type", "country", "url",
)
```
Aggiungi una helper di fetch e l'endpoint (in coda al file):
```python
def _fetch_rows(db: Session, project_id: int, frm: str | None, to: str | None, channel: str | None) -> list[dict]:
    stmt = select(Mention).where(Mention.project_id == project_id)
    if frm:
        stmt = stmt.where(Mention.published_at >= datetime.combine(date.fromisoformat(frm), time.min))
    if to:
        stmt = stmt.where(Mention.published_at <= datetime.combine(date.fromisoformat(to), time.max))
    if channel:
        stmt = stmt.where(Mention.channel == channel)
    rows: list[dict] = []
    for m in db.scalars(stmt):
        row = {c: getattr(m, c) for c in _MENTION_COLUMNS}
        if row["published_at"] is not None:
            row["published_at"] = row["published_at"].isoformat()
        rows.append(row)
    return rows


@router.get("/projects/{project_id}/analytics/summary")
def analytics_summary(
    project_id: int,
    frm: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    channel: str | None = Query(None),
    db: Session = Depends(get_db),
) -> dict:
    _require_project(db, project_id)
    rows = _fetch_rows(db, project_id, frm, to, channel)
    return summarize(rows)
```

- [ ] **Step 4: Esegui il test (deve passare)**

Run: `cd backend && pytest tests/test_analytics_summary_api.py -v`
Expected: 2 PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/api/analytics.py backend/tests/test_analytics_summary_api.py
git commit -m "feat: API analytics/summary con filtri data/canale"
```

---

## Task 6: API `analytics/indices`

**Files:**
- Modify: `backend/app/api/analytics.py`
- Test: `backend/tests/test_analytics_indices_api.py`

**Interfaces:**
- Consumes: `app.metrics.indices:visibility_index, reputational_impact_index`, `app.metrics.aggregate:daily_visibility_components`, `_fetch_rows`, `_get_or_seed_config`.
- Produces: `GET /projects/{id}/analytics/indices?from=&to=&channel=` → `{visibility, reputational_impact, insufficient_data}`.

- [ ] **Step 1: Scrivi il test — `backend/tests/test_analytics_indices_api.py`**

```python
from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.models import Mention, Project


def _seed_balanced(db_engine):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P")
        s.add(p)
        s.flush()
        s.add_all([
            Mention(project_id=p.id, sentiment=1.0, reach=10,
                    published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)),
            Mention(project_id=p.id, sentiment=-1.0, reach=10,
                    published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)),
        ])
        s.commit()
        return p.id


def test_indices_balanced_reputational_zero(client, db_engine):
    pid = _seed_balanced(db_engine)
    body = client.get(f"/projects/{pid}/analytics/indices").json()
    assert body["insufficient_data"] is False
    assert body["reputational_impact"]["value"] == 0.0
    assert body["reputational_impact"]["coverage"] == 1.0
    assert "value" in body["visibility"]


def test_indices_empty_project(client):
    project = client.post("/projects", json={"name": "Empty"}).json()
    body = client.get(f"/projects/{project['id']}/analytics/indices").json()
    assert body["insufficient_data"] is True


def test_indices_uses_updated_config(client, db_engine):
    pid = _seed_balanced(db_engine)
    # disattiva authority + engagement fallback: il bilanciamento resta 0, ma la chiamata deve restare valida
    new = {"visibility_weights": {"reach": 1.0, "volume": 0.0, "audience": 0.0, "amplification": 0.0},
           "use_engagement_fallback": False, "authority_weighting": False}
    client.put(f"/projects/{pid}/index-config", json={"config": new})
    body = client.get(f"/projects/{pid}/analytics/indices").json()
    assert body["reputational_impact"]["value"] == 0.0
```

- [ ] **Step 2: Esegui il test (deve fallire)**

Run: `cd backend && pytest tests/test_analytics_indices_api.py -v`
Expected: FAIL con 404.

- [ ] **Step 3: Aggiungi l'endpoint indices a `backend/app/api/analytics.py`**

Aggiungi gli import mancanti in testa:
```python
from app.metrics.aggregate import daily_visibility_components
from app.metrics.indices import reputational_impact_index, visibility_index
```
E in coda al file:
```python
@router.get("/projects/{project_id}/analytics/indices")
def analytics_indices(
    project_id: int,
    frm: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    channel: str | None = Query(None),
    db: Session = Depends(get_db),
) -> dict:
    _require_project(db, project_id)
    config = _get_or_seed_config(db, project_id).config
    rows = _fetch_rows(db, project_id, frm, to, channel)
    if not rows:
        return {
            "visibility": {"value": 0.0, "series": [], "weights": config["visibility_weights"],
                           "basis": "min-max giornaliero nel periodo"},
            "reputational_impact": {"value": 0.0, "series": [], "coverage": 0.0, "fallbacks": []},
            "insufficient_data": True,
        }
    components = daily_visibility_components(rows)
    visibility = visibility_index(components, config["visibility_weights"])
    visibility["weights"] = config["visibility_weights"]
    visibility["basis"] = "min-max giornaliero nel periodo"
    reputational = reputational_impact_index(rows, config)
    return {
        "visibility": visibility,
        "reputational_impact": reputational,
        "insufficient_data": len(components) < 2,
    }
```

- [ ] **Step 4: Esegui il test + l'intera suite backend**

Run: `cd backend && pytest -q`
Expected: tutti verdi (indici, aggregate, model, index-config, summary, indices, + M1/M2).

- [ ] **Step 5: Commit**

```bash
git add backend/app/api/analytics.py backend/tests/test_analytics_indices_api.py
git commit -m "feat: API analytics/indices (visibilità + impatto reputazionale, config-driven)"
```

---

## Task 7: Frontend — client API analytics + helper grafici

**Files:**
- Modify: `frontend/package.json`, `frontend/src/api.ts`, `frontend/src/api.test.ts`
- Create: `frontend/src/dashboardData.ts`, `frontend/src/dashboardData.test.ts`

**Interfaces:**
- Consumes: backend `/analytics/summary`, `/analytics/indices`, `/index-config`.
- Produces: `getAnalyticsSummary`, `getIndices`, `getIndexConfig`, `updateIndexConfig`; tipi `AnalyticsSummary`, `IndicesResult`, `IndexConfigData`, `AnalyticsFilters`; helper `sentimentChartData`.

- [ ] **Step 1: Aggiungi `recharts` a `frontend/package.json`**

In `dependencies` aggiungi `"recharts": "^2.12.0"` accanto a `react`/`react-dom`, poi:
```bash
cd frontend && npm install
```

- [ ] **Step 2: Estendi `frontend/src/api.ts`**

Aggiungi in coda (mantieni tutto l'esistente):
```typescript
export interface AnalyticsFilters {
  from?: string;
  to?: string;
  channel?: string;
}

export interface TrendPoint { date: string; volume: number; avg_sentiment: number | null }
export interface ChannelPoint { channel: string | null; volume: number }
export interface AuthorRow { author_handle: string | null; volume: number; reach: number }
export interface PostRow {
  id: number; author_handle: string | null; text: string | null;
  reach: number | null; engagement: number | null; likes: number | null; published_at: string | null;
}

export interface AnalyticsSummary {
  total_mentions: number;
  total_reach: number;
  total_engagement: number;
  sentiment_breakdown: { positive: number; neutral: number; negative: number; unknown: number };
  trend: TrendPoint[];
  channel_breakdown: ChannelPoint[];
  top_authors: AuthorRow[];
  top_posts: PostRow[];
}

export interface SeriesPoint { date: string; value: number }
export interface IndicesResult {
  visibility: { value: number; series: SeriesPoint[]; weights: Record<string, number>; basis: string };
  reputational_impact: { value: number; series: SeriesPoint[]; coverage: number; fallbacks: string[] };
  insufficient_data: boolean;
}

export interface IndexConfigData {
  visibility_weights: { reach: number; volume: number; audience: number; amplification: number };
  use_engagement_fallback: boolean;
  authority_weighting: boolean;
}

function qs(filters: AnalyticsFilters): string {
  const p = new URLSearchParams();
  if (filters.from) p.set("from", filters.from);
  if (filters.to) p.set("to", filters.to);
  if (filters.channel) p.set("channel", filters.channel);
  const s = p.toString();
  return s ? `?${s}` : "";
}

export async function getAnalyticsSummary(projectId: number, filters: AnalyticsFilters = {}): Promise<AnalyticsSummary> {
  const r = await fetch(`${BASE}/projects/${projectId}/analytics/summary${qs(filters)}`);
  if (!r.ok) throw new Error(`getAnalyticsSummary failed: ${r.status}`);
  return r.json();
}

export async function getIndices(projectId: number, filters: AnalyticsFilters = {}): Promise<IndicesResult> {
  const r = await fetch(`${BASE}/projects/${projectId}/analytics/indices${qs(filters)}`);
  if (!r.ok) throw new Error(`getIndices failed: ${r.status}`);
  return r.json();
}

export async function getIndexConfig(projectId: number): Promise<IndexConfigData> {
  const r = await fetch(`${BASE}/projects/${projectId}/index-config`);
  if (!r.ok) throw new Error(`getIndexConfig failed: ${r.status}`);
  return (await r.json()).config;
}

export async function updateIndexConfig(projectId: number, config: IndexConfigData): Promise<IndexConfigData> {
  const r = await fetch(`${BASE}/projects/${projectId}/index-config`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ config }),
  });
  if (!r.ok) throw new Error(`updateIndexConfig failed: ${r.status}`);
  return (await r.json()).config;
}
```

- [ ] **Step 3: Crea il helper puro — `frontend/src/dashboardData.ts`**

```typescript
import { AnalyticsSummary } from "./api";

export interface SentimentSlice { name: string; value: number }

export function sentimentChartData(s: AnalyticsSummary): SentimentSlice[] {
  const b = s.sentiment_breakdown;
  return [
    { name: "Positivo", value: b.positive },
    { name: "Neutro", value: b.neutral },
    { name: "Negativo", value: b.negative },
    { name: "N/D", value: b.unknown },
  ].filter((slice) => slice.value > 0);
}
```

- [ ] **Step 4: Scrivi il test — `frontend/src/dashboardData.test.ts`**

```typescript
import { expect, test } from "vitest";
import { sentimentChartData } from "./dashboardData";
import type { AnalyticsSummary } from "./api";

test("sentimentChartData maps and drops empty slices", () => {
  const s = { sentiment_breakdown: { positive: 2, neutral: 0, negative: 1, unknown: 0 } } as AnalyticsSummary;
  const data = sentimentChartData(s);
  expect(data).toEqual([
    { name: "Positivo", value: 2 },
    { name: "Negativo", value: 1 },
  ]);
});
```

- [ ] **Step 5: Aggiungi un test per `getIndices` in `frontend/src/api.test.ts`**

Aggiungi in coda al file (mantieni i test esistenti):
```typescript
import { getIndices } from "./api";
import type { IndicesResult } from "./api";

test("getIndices fetches the indices endpoint", async () => {
  const fake: IndicesResult = {
    visibility: { value: 50, series: [], weights: {}, basis: "x" },
    reputational_impact: { value: 0, series: [], coverage: 1, fallbacks: [] },
    insufficient_data: false,
  };
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(fake), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  const result = await getIndices(3, { channel: "x" });
  expect(result.visibility.value).toBe(50);
  expect(spy).toHaveBeenCalledWith("/api/projects/3/analytics/indices?channel=x");
});
```

- [ ] **Step 6: Esegui i test frontend (devono passare)**

Run: `cd frontend && npm run test`
Expected: tutti PASS (createProject, previewIngest, getIndices, sentimentChartData).

- [ ] **Step 7: Commit**

```bash
git add frontend/package.json frontend/package-lock.json frontend/src/api.ts frontend/src/api.test.ts frontend/src/dashboardData.ts frontend/src/dashboardData.test.ts
git commit -m "feat: client API analytics/index-config + helper grafici (Recharts dep)"
```

---

## Task 8: Frontend — componenti dashboard + tab App

**Files:**
- Create: `frontend/src/components/dashboard/Dashboard.tsx`, `Filters.tsx`, `IndexCard.tsx`, `TrendChart.tsx`, `SentimentChart.tsx`, `ChannelChart.tsx`, `TopList.tsx`, `IndexSettings.tsx`
- Modify: `frontend/src/App.tsx`

**Interfaces:**
- Consumes: `api.ts` (analytics/index-config) + `dashboardData.ts`; `recharts`.
- Produces: `Dashboard({ projectId })` montato dal tab "Dashboard"; `App` con tab "Dati"/"Dashboard".

- [ ] **Step 1: Crea `frontend/src/components/dashboard/TrendChart.tsx`**

```typescript
import { Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { TrendPoint } from "../../api";

export function TrendChart({ data }: { data: TrendPoint[] }) {
  return (
    <div className="p-4 border rounded-lg">
      <h3 className="font-semibold mb-2 text-sm">Volume nel tempo</h3>
      <ResponsiveContainer width="100%" height={200}>
        <LineChart data={data}>
          <XAxis dataKey="date" fontSize={11} />
          <YAxis fontSize={11} allowDecimals={false} />
          <Tooltip />
          <Line type="monotone" dataKey="volume" stroke="#2563eb" dot={false} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
```

- [ ] **Step 2: Crea `frontend/src/components/dashboard/SentimentChart.tsx`**

```typescript
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";
import { AnalyticsSummary } from "../../api";
import { sentimentChartData } from "../../dashboardData";

const COLORS: Record<string, string> = {
  Positivo: "#16a34a", Neutro: "#9ca3af", Negativo: "#dc2626", "N/D": "#d1d5db",
};

export function SentimentChart({ summary }: { summary: AnalyticsSummary }) {
  const data = sentimentChartData(summary);
  return (
    <div className="p-4 border rounded-lg">
      <h3 className="font-semibold mb-2 text-sm">Sentiment</h3>
      <ResponsiveContainer width="100%" height={200}>
        <PieChart>
          <Pie data={data} dataKey="value" nameKey="name" outerRadius={70} label>
            {data.map((d) => (
              <Cell key={d.name} fill={COLORS[d.name] ?? "#999"} />
            ))}
          </Pie>
          <Tooltip />
        </PieChart>
      </ResponsiveContainer>
    </div>
  );
}
```

- [ ] **Step 3: Crea `frontend/src/components/dashboard/ChannelChart.tsx`**

```typescript
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ChannelPoint } from "../../api";

export function ChannelChart({ data }: { data: ChannelPoint[] }) {
  const rows = data.map((d) => ({ channel: d.channel ?? "(n/d)", volume: d.volume }));
  return (
    <div className="p-4 border rounded-lg">
      <h3 className="font-semibold mb-2 text-sm">Canali</h3>
      <ResponsiveContainer width="100%" height={200}>
        <BarChart data={rows} layout="vertical">
          <XAxis type="number" fontSize={11} allowDecimals={false} />
          <YAxis type="category" dataKey="channel" fontSize={11} width={80} />
          <Tooltip />
          <Bar dataKey="volume" fill="#2563eb" />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
```

- [ ] **Step 4: Crea `frontend/src/components/dashboard/TopList.tsx`**

```typescript
export function TopList({ title, rows }: { title: string; rows: { label: string; value: string }[] }) {
  return (
    <div className="p-4 border rounded-lg">
      <h3 className="font-semibold mb-2 text-sm">{title}</h3>
      <ul className="space-y-1 text-sm">
        {rows.length === 0 && <li className="text-gray-400">nessun dato</li>}
        {rows.map((r, i) => (
          <li key={i} className="flex justify-between gap-2">
            <span className="truncate">{r.label}</span>
            <span className="text-gray-500 shrink-0">{r.value}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
```

- [ ] **Step 5: Crea `frontend/src/components/dashboard/IndexCard.tsx`**

```typescript
import { Line, LineChart, ResponsiveContainer } from "recharts";
import { SeriesPoint } from "../../api";

export function IndexCard({
  title, value, series, subtitle, footnotes,
}: {
  title: string; value: number; series: SeriesPoint[]; subtitle?: string; footnotes?: string[];
}) {
  return (
    <div className="p-4 border rounded-lg">
      <h3 className="font-semibold text-sm">{title}</h3>
      <div className="text-3xl font-bold my-1">{value.toFixed(1)}</div>
      {subtitle && <p className="text-xs text-gray-500">{subtitle}</p>}
      <ResponsiveContainer width="100%" height={48}>
        <LineChart data={series}>
          <Line type="monotone" dataKey="value" stroke="#2563eb" dot={false} strokeWidth={2} />
        </LineChart>
      </ResponsiveContainer>
      {footnotes && footnotes.map((f, i) => (
        <p key={i} className="text-[11px] text-amber-700">{f}</p>
      ))}
    </div>
  );
}
```

- [ ] **Step 6: Crea `frontend/src/components/dashboard/Filters.tsx`**

```typescript
import { AnalyticsFilters } from "../../api";

export function Filters({
  value, channels, onChange,
}: {
  value: AnalyticsFilters; channels: string[]; onChange: (f: AnalyticsFilters) => void;
}) {
  return (
    <div className="flex flex-wrap gap-2 items-end mb-4">
      <label className="text-sm">
        Da
        <input type="date" className="border rounded px-2 py-1 ml-1"
          value={value.from ?? ""} onChange={(e) => onChange({ ...value, from: e.target.value || undefined })} />
      </label>
      <label className="text-sm">
        A
        <input type="date" className="border rounded px-2 py-1 ml-1"
          value={value.to ?? ""} onChange={(e) => onChange({ ...value, to: e.target.value || undefined })} />
      </label>
      <label className="text-sm">
        Canale
        <select className="border rounded px-2 py-1 ml-1"
          value={value.channel ?? ""} onChange={(e) => onChange({ ...value, channel: e.target.value || undefined })}>
          <option value="">Tutti</option>
          {channels.map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
      </label>
    </div>
  );
}
```

- [ ] **Step 7: Crea `frontend/src/components/dashboard/IndexSettings.tsx`**

```typescript
import { useEffect, useState } from "react";
import { IndexConfigData, getIndexConfig, updateIndexConfig } from "../../api";

export function IndexSettings({ projectId, onSaved }: { projectId: number; onSaved: () => void }) {
  const [config, setConfig] = useState<IndexConfigData | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getIndexConfig(projectId).then(setConfig).catch((e) => setError(String(e)));
  }, [projectId]);

  if (!config) return <div className="p-4 border rounded-lg text-sm text-gray-500">Caricamento impostazioni…</div>;

  function setWeight(key: keyof IndexConfigData["visibility_weights"], v: number) {
    setConfig((c) => c && ({ ...c, visibility_weights: { ...c.visibility_weights, [key]: v } }));
  }

  async function save() {
    if (!config) return;
    setError(null);
    try {
      await updateIndexConfig(projectId, config);
      onSaved();
    } catch (e) {
      setError("Salvataggio fallito: i pesi devono sommare a 1.0");
    }
  }

  const total = Object.values(config.visibility_weights).reduce((a, b) => a + b, 0);

  return (
    <div className="p-4 border rounded-lg">
      <h3 className="font-semibold mb-2 text-sm">Impostazioni indici</h3>
      <div className="grid grid-cols-2 gap-2 text-sm">
        {(["reach", "volume", "audience", "amplification"] as const).map((k) => (
          <label key={k} className="flex justify-between gap-2">
            {k}
            <input type="number" step="0.05" min="0" max="1" className="border rounded px-1 w-20"
              value={config.visibility_weights[k]}
              onChange={(e) => setWeight(k, Number(e.target.value))} />
          </label>
        ))}
      </div>
      <p className={`text-xs mt-1 ${Math.abs(total - 1) > 0.01 ? "text-red-600" : "text-gray-500"}`}>
        Somma pesi: {total.toFixed(2)}
      </p>
      <label className="flex items-center gap-2 text-sm mt-2">
        <input type="checkbox" checked={config.authority_weighting}
          onChange={(e) => setConfig((c) => c && ({ ...c, authority_weighting: e.target.checked }))} />
        Pesa per authority (follower)
      </label>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={config.use_engagement_fallback}
          onChange={(e) => setConfig((c) => c && ({ ...c, use_engagement_fallback: e.target.checked }))} />
        Usa engagement se reach manca
      </label>
      {error && <p className="text-red-600 text-xs mt-1">{error}</p>}
      <button className="bg-black text-white px-3 py-1 rounded mt-2 text-sm" onClick={save}>
        Salva e ricalcola
      </button>
    </div>
  );
}
```

- [ ] **Step 8: Crea `frontend/src/components/dashboard/Dashboard.tsx`**

```typescript
import { useEffect, useMemo, useState } from "react";
import {
  AnalyticsFilters, AnalyticsSummary, IndicesResult,
  getAnalyticsSummary, getIndices,
} from "../../api";
import { Filters } from "./Filters";
import { IndexCard } from "./IndexCard";
import { TrendChart } from "./TrendChart";
import { SentimentChart } from "./SentimentChart";
import { ChannelChart } from "./ChannelChart";
import { TopList } from "./TopList";
import { IndexSettings } from "./IndexSettings";

export function Dashboard({ projectId }: { projectId: number }) {
  const [filters, setFilters] = useState<AnalyticsFilters>({});
  const [summary, setSummary] = useState<AnalyticsSummary | null>(null);
  const [indices, setIndices] = useState<IndicesResult | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    getAnalyticsSummary(projectId, filters).then(setSummary).catch(() => setSummary(null));
    getIndices(projectId, filters).then(setIndices).catch(() => setIndices(null));
  }, [projectId, filters, reloadKey]);

  const channels = useMemo(
    () => (summary?.channel_breakdown ?? []).map((c) => c.channel).filter((c): c is string => !!c),
    [summary],
  );

  if (!summary) return <p className="text-gray-500">Caricamento dashboard…</p>;
  if (summary.total_mentions === 0) {
    return (
      <div>
        <Filters value={filters} channels={channels} onChange={setFilters} />
        <p className="text-gray-500">Nessun dato per i filtri selezionati.</p>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <Filters value={filters} channels={channels} onChange={setFilters} />
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {indices && !indices.insufficient_data ? (
          <>
            <IndexCard title="Indice di Visibilità" value={indices.visibility.value}
              series={indices.visibility.series} subtitle="0–100 · relativo nel periodo" />
            <IndexCard title="Impatto Reputazionale" value={indices.reputational_impact.value}
              series={indices.reputational_impact.series}
              subtitle={`copertura sentiment ${(indices.reputational_impact.coverage * 100).toFixed(0)}%`}
              footnotes={indices.reputational_impact.fallbacks} />
          </>
        ) : (
          <p className="text-gray-500 md:col-span-2">Indici: dati insufficienti (serve più di un giorno di dati).</p>
        )}
      </div>
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <TrendChart data={summary.trend} />
        <SentimentChart summary={summary} />
        <ChannelChart data={summary.channel_breakdown} />
        <TopList title="Top autori" rows={summary.top_authors.map((a) => ({ label: a.author_handle ?? "(n/d)", value: `reach ${a.reach}` }))} />
        <TopList title="Top post" rows={summary.top_posts.map((p) => ({ label: p.text ?? "(senza testo)", value: `reach ${p.reach ?? 0}` }))} />
        <IndexSettings projectId={projectId} onSaved={() => setReloadKey((k) => k + 1)} />
      </div>
    </div>
  );
}
```

- [ ] **Step 9: Modifica `frontend/src/App.tsx` per i due tab**

```typescript
import { useState } from "react";
import { IngestPreview } from "./api";
import { ProjectsPanel } from "./components/ProjectsPanel";
import { UploadPanel } from "./components/UploadPanel";
import { MappingReview } from "./components/MappingReview";
import { MentionsTable } from "./components/MentionsTable";
import { Dashboard } from "./components/dashboard/Dashboard";

export default function App() {
  const [projectId, setProjectId] = useState<number | null>(null);
  const [preview, setPreview] = useState<IngestPreview | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [tab, setTab] = useState<"dati" | "dashboard">("dati");

  return (
    <div className="max-w-5xl mx-auto p-6 space-y-4">
      <h1 className="text-2xl font-bold">Research.Insight</h1>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <ProjectsPanel
          selectedId={projectId}
          onSelect={(id) => { setProjectId(id); setPreview(null); setTab("dati"); }}
        />
        <div className="md:col-span-2 space-y-4">
          {projectId === null ? (
            <p className="text-gray-500">Seleziona o crea un progetto per iniziare.</p>
          ) : (
            <>
              <div className="flex gap-2 border-b">
                {(["dati", "dashboard"] as const).map((t) => (
                  <button key={t}
                    className={`px-3 py-1 -mb-px border-b-2 ${tab === t ? "border-black font-semibold" : "border-transparent text-gray-500"}`}
                    onClick={() => setTab(t)}>
                    {t === "dati" ? "Dati" : "Dashboard"}
                  </button>
                ))}
              </div>
              {tab === "dati" ? (
                preview ? (
                  <MappingReview projectId={projectId} preview={preview}
                    onDone={() => { setPreview(null); setReloadKey((k) => k + 1); }} />
                ) : (
                  <>
                    <UploadPanel projectId={projectId} onPreview={setPreview} />
                    <MentionsTable projectId={projectId} reloadKey={reloadKey} />
                  </>
                )
              ) : (
                <Dashboard projectId={projectId} />
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
```

- [ ] **Step 10: Verifica build + test frontend**

Run:
```bash
cd frontend && npm run test && npm run build
```
Expected: test PASS, build senza errori TypeScript.

- [ ] **Step 11: Commit**

```bash
git add frontend/src/
git commit -m "feat: dashboard React (Recharts) con grafici, card indici e pannello impostazioni"
```

---

## Task 9: docker-compose check, docs ed e2e

**Files:**
- Modify: `CLAUDE.md`, `README.md`

**Interfaces:**
- Consumes: l'intero stack M3.
- Produces: stack verificato + e2e della dashboard.

- [ ] **Step 1: Avvia lo stack pulito e applica la migration**

```bash
docker compose -f docker-compose.yml -f docker-compose.verify.yml down -v
docker compose -f docker-compose.yml -f docker-compose.verify.yml up --build -d db backend
sleep 10 && curl -s http://localhost:8001/health
```
Expected: log backend con `Running upgrade a1b2c3d4e5f6 -> b2c3d4e5f6a7` e `{"status":"ok"}`.

- [ ] **Step 2: Verifica e2e API degli analytics**

```bash
PID=$(curl -s -X POST http://localhost:8001/projects -H 'Content-Type: application/json' -d '{"name":"M3"}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["id"])')
printf 'Author,Message,Sentiment,Likes,Reach,Followers,Date\n@joe,love it,positive,5,100,1000,2026-05-01\n@ann,hate it,negative,0,50,10,2026-05-02\n' > /tmp/m3.csv
# (usa il flusso preview/confirm di M2 per importare, mappando Reach->reach, Followers->author_followers)
curl -s "http://localhost:8001/projects/$PID/analytics/summary" | python3 -m json.tool
curl -s "http://localhost:8001/projects/$PID/analytics/indices" | python3 -m json.tool
```
Expected: summary con totali/sentiment/trend; indices con `visibility.value` e `reputational_impact.value`.

- [ ] **Step 3: Verifica e2e browser (Playwright)**

Con il frontend avviato verso il backend di verifica (porta **≠ 5173**, es. 5199 con proxy → 8001), guida il browser: crea progetto → importa un CSV con reach/follower/sentiment/date su più giorni → apri il tab **Dashboard** → verifica che compaiano le due card indice e i grafici (trend, sentiment, canali, top) → cambia un peso in "Impostazioni indici" e premi "Salva e ricalcola" → l'Indice di Visibilità si aggiorna. Cattura screenshot.

- [ ] **Step 4: Aggiorna `CLAUDE.md`**

Aggiungi una riga e aggiorna la roadmap:
```markdown
- **Analytics (M3):** `backend/app/metrics/` — `indices.py` (Visibilità + Impatto Reputazionale, puri) e `aggregate.py` (summary + componenti giornalieri). Endpoint `GET /projects/{id}/analytics/summary|indices` (aggregazioni on-the-fly) e `index-config` GET/PUT. Frontend: tab "Dashboard" (Recharts).
- **Roadmap:** M2 ✅, M3 ✅ (dashboard + indici). M4 output (export Excel/PPTX, AI insight, ask-your-data). M5 productization (auth/multi-tenant) per la vendita esterna.
```

- [ ] **Step 5: Aggiorna `README.md`**

Aggiungi una voce M3 (dashboard con trend/sentiment/canali/top e i due indici proprietari con pesi configurabili).

- [ ] **Step 6: Commit**

```bash
git add CLAUDE.md README.md
git commit -m "chore: docs M3 (dashboard + indici) e verifica e2e analytics"
```

---

## Self-Review (completata in fase di planning)

- **Copertura spec M3:** dashboard trend/sentiment/canali/top + filtri ✅ (Task 5, 8); due indici proprietari ✅ (Task 1, 6, 8); `index_config` default + pannello editabile ✅ (Task 3, 4, 8); aggregazioni on-the-fly ✅ (Task 5, 6); normalizzazione log1p+min-max sui bucket giornalieri ✅ (Task 1); trasparenza (basis + fallback + coverage) ✅ (Task 1, 6, 8); migration additiva ✅ (Task 3). Export/AI/ask-your-data/benchmarking/metrics_daily/async/enrichment **fuori scope** per design. Direzione di prodotto (project-scoped, modulare) rispettata ✅.
- **Placeholder scan:** nessun TBD/TODO; ogni step di codice contiene codice completo. La migration (Task 3 Step 6) è scritta a mano con `down_revision` esplicito sull'head M2.
- **Coerenza tipi/firme:** `normalize_series`/`authority`/`visibility_index`/`reputational_impact_index`/`DEFAULT_INDEX_CONFIG` coerenti tra Task 1 e Task 6; `summarize`/`daily_visibility_components` coerenti tra Task 2 e Task 5/6; `_fetch_rows`/`_get_or_seed_config`/`_require_project` definiti in Task 4–5 e riusati in Task 6; tipi frontend `AnalyticsSummary`/`IndicesResult`/`IndexConfigData`/`AnalyticsFilters` allineati alle risposte API; `sentimentChartData` coerente tra Task 7 (helper) e Task 8 (SentimentChart).

## Note per l'esecuzione

- I test backend girano su SQLite; le aggregazioni avvengono in Python su righe filtrate via SQL (WHERE indicizzato), quindi non dipendono dal dialetto. `published_at` viene serializzato in ISO (`[:10]` per il bucket giornaliero).
- Eseguire i task in ordine: gli endpoint analytics (Task 5, 6) dipendono dai moduli puri (Task 1, 2) e da `index-config` (Task 4); il frontend (Task 8) dipende dal client API (Task 7).
- Branch corrente: `m3-analytics-dashboard` (derivato da M2). Mantenere il flusso e2e su porte ≠ 5173.
