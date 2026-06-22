# Research.Insight — M4 (primo taglio): AI insight + Export — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rendere l'analisi condivisibile/narrabile: un report AI (Claude via LiteLLM) ancorato ai numeri M3 + a un campione di testi, e un export Excel (Mentions + Summary) / CSV, entrambi sui filtri correnti.

**Architecture:** Modulo `ai/` puro per il digest + un `InsightGenerator` mockabile (come `MappingSuggester` di M2); modulo `exports/` per Excel (openpyxl) e CSV; endpoint FastAPI che riusano il fetch filtrato e le metriche di M3 (`app.api.analytics`), persistono l'ultimo insight per progetto; frontend con terzo tab "Report" e filtri sollevati a App.

**Tech Stack:** Python 3.11+, FastAPI, SQLAlchemy 2.0, Alembic, **openpyxl**, LiteLLM (riuso); React 18 + TS + Vite + Tailwind; pytest, Vitest, Playwright.

## Global Constraints

- **Python 3.11+, Node 20+.** Test backend su SQLite → tipi portabili (`JSON`, non `JSONB`). **Nessuna chiamata LLM reale nei test** (`InsightGenerator` mockato + dependency override, come `get_mapping_suggester`).
- **LLM riuso M2:** `app.ingest.ai.llm.complete` (LiteLLM, `settings.llm_model`); nessuna nuova config LLM.
- **Schema insight JSON:** `{summary:str, themes:[{title,detail,evidence}], anomalies:[{title,detail,evidence}], recommendations:[{title,detail}], caveats:[str]}`. Validazione difensiva: campi mancanti → stringa/lista vuota (l'UI non si rompe mai).
- **Persistenza insight:** un record per progetto (upsert), tabella `ai_insights`.
- **Filtri:** insight ed export accettano `from`/`to`/`channel` e riusano `_fetch_rows`/`_get_or_seed_config`/`_require_project` da `app.api.analytics`.
- **Tutto scoped per `project_id`**, moduli isolati. No auth/multi-tenant.
- **Conventional Commits**; ogni commit termina con il trailer `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

---

## File Structure

**Backend — creati:** `app/ai/__init__.py`, `app/ai/digest.py`, `app/ai/insight.py`, `app/exports/__init__.py`, `app/exports/csv.py`, `app/exports/excel.py`, `app/models/ai_insight.py`, `app/schemas/output.py`, `app/api/output.py`, `alembic/versions/<rev>_m4_ai_insights.py`. Test: `tests/test_digest.py`, `test_insight.py`, `test_exports.py`, `test_ai_insight_model.py`, `test_insight_api.py`, `test_export_api.py`.
**Backend — modificati:** `requirements.txt` (openpyxl), `app/models/__init__.py` (AiInsight), `app/main.py` (output router), `tests/conftest.py` (override `get_insight_generator`).
**Frontend — modificati/creati:** `src/api.ts`, `src/api.test.ts`, `src/components/report/Report.tsx` · `InsightPanel.tsx` · `ExportPanel.tsx`, `src/components/dashboard/Dashboard.tsx` (filtri via props), `src/App.tsx` (filtri sollevati + tab Report).

---

## Task 1: Dipendenza openpyxl + digest (`ai/digest.py`)

**Files:**
- Modify: `backend/requirements.txt`
- Create: `backend/app/ai/__init__.py` (vuoto), `backend/app/ai/digest.py`
- Test: `backend/tests/test_digest.py`

**Interfaces:**
- Consumes: `app.metrics.aggregate:summarize, daily_visibility_components`, `app.metrics.indices:visibility_index, reputational_impact_index, DEFAULT_INDEX_CONFIG`.
- Produces:
  - `select_text_sample(rows: list[dict], per_bucket=3, top=5, cap=20) -> list[dict]`
  - `build_digest(rows: list[dict], config: dict) -> dict`

- [ ] **Step 1: Aggiungi `openpyxl>=3.1` a `backend/requirements.txt`** (in coda) e installa:
```bash
cd backend && source .venv/bin/activate && pip install -r requirements.txt
```

- [ ] **Step 2: Scrivi il test — `backend/tests/test_digest.py`**
```python
from app.ai.digest import build_digest, select_text_sample
from app.metrics.indices import DEFAULT_INDEX_CONFIG

ROWS = [
    {"id": 1, "author_handle": "@joe", "text": "love it", "channel": "x", "sentiment": 1.0,
     "reach": 100, "shares": 2, "author_followers": 10, "published_at": "2026-05-01T00:00:00"},
    {"id": 2, "author_handle": "@ann", "text": "hate it", "channel": "web", "sentiment": -1.0,
     "reach": 50, "shares": 0, "author_followers": 0, "published_at": "2026-05-02T00:00:00"},
    {"id": 3, "author_handle": "@bob", "text": "meh", "channel": "x", "sentiment": 0.0,
     "reach": 10, "shares": 1, "author_followers": 5, "published_at": "2026-05-01T00:00:00"},
]


def test_select_text_sample_picks_top_and_truncates():
    rows = [{"id": 1, "text": "x" * 500, "sentiment": 1.0, "reach": 999}]
    sample = select_text_sample(rows)
    assert sample[0]["id"] == 1
    assert len(sample[0]["text"]) == 280


def test_build_digest_has_metrics_and_sample():
    d = build_digest(ROWS, DEFAULT_INDEX_CONFIG)
    assert d["totals"]["mentions"] == 3
    assert d["sentiment_breakdown"] == {"positive": 1, "neutral": 1, "negative": 1, "unknown": 0}
    assert "visibility_index" in d
    assert d["reputational_index"]["coverage"] == 1.0
    assert len(d["text_sample"]) >= 1
    assert {"author_handle", "text", "reach", "sentiment"} <= set(d["top_posts"][0])
```

- [ ] **Step 3: Esegui (fallisce)** — `pytest tests/test_digest.py -v` → `ModuleNotFoundError`.

- [ ] **Step 4: Crea `backend/app/ai/__init__.py` (vuoto) e `backend/app/ai/digest.py`**
```python
from __future__ import annotations

from app.metrics.aggregate import daily_visibility_components, summarize
from app.metrics.indices import reputational_impact_index, visibility_index

_TEXT_TRUNC = 280


def _bucket(value: float | None) -> str:
    if value is None:
        return "unknown"
    if value > 0.33:
        return "positive"
    if value < -0.33:
        return "negative"
    return "neutral"


def select_text_sample(rows: list[dict], per_bucket: int = 3, top: int = 5, cap: int = 20) -> list[dict]:
    chosen: dict = {}
    for r in sorted(rows, key=lambda r: -float(r.get("reach") or 0)):
        if r.get("text") and r.get("id") not in chosen:
            chosen[r["id"]] = r
        if len(chosen) >= top:
            break
    counts = {"positive": 0, "neutral": 0, "negative": 0}
    for r in rows:
        b = _bucket(r.get("sentiment"))
        if b in counts and counts[b] < per_bucket and r.get("text") and r.get("id") not in chosen:
            chosen[r["id"]] = r
            counts[b] += 1
    out = []
    for r in list(chosen.values())[:cap]:
        out.append({
            "id": r.get("id"), "author_handle": r.get("author_handle"),
            "text": (r.get("text") or "")[:_TEXT_TRUNC], "sentiment": r.get("sentiment"),
            "reach": r.get("reach"), "channel": r.get("channel"), "published_at": r.get("published_at"),
        })
    return out


def build_digest(rows: list[dict], config: dict) -> dict:
    summary = summarize(rows)
    components = daily_visibility_components(rows)
    vis = visibility_index(components, config["visibility_weights"])
    rep = reputational_impact_index(rows, config)
    return {
        "totals": {
            "mentions": summary["total_mentions"],
            "reach": summary["total_reach"],
            "engagement": summary["total_engagement"],
        },
        "sentiment_breakdown": summary["sentiment_breakdown"],
        "trend": summary["trend"],
        "channel_breakdown": summary["channel_breakdown"],
        "top_authors": summary["top_authors"],
        "top_posts": [
            {k: p.get(k) for k in ("author_handle", "text", "reach", "sentiment")}
            for p in summary["top_posts"]
        ],
        "visibility_index": vis["value"],
        "reputational_index": {
            "value": rep["value"], "coverage": rep["coverage"], "fallbacks": rep["fallbacks"],
        },
        "text_sample": select_text_sample(rows),
    }
```

- [ ] **Step 5: Esegui (passa)** — `pytest tests/test_digest.py -v`.
- [ ] **Step 6: Commit**
```bash
git add backend/requirements.txt backend/app/ai/__init__.py backend/app/ai/digest.py backend/tests/test_digest.py
git commit -m "feat: digest per AI insight (metriche M3 + campione testi) e dipendenza openpyxl"
```

---

## Task 2: Generatore insight (`ai/insight.py`)

**Files:**
- Create: `backend/app/ai/insight.py`
- Test: `backend/tests/test_insight.py`

**Interfaces:**
- Consumes: `app.ingest.ai.llm:complete` (lazy).
- Produces:
  - `InsightGenerator` (Protocol): `generate(digest: dict) -> dict`.
  - `FakeInsightGenerator(result: dict)`; `LiteLLMInsightGenerator(complete_fn=None)`; `get_insight_generator() -> InsightGenerator`.
  - Output coerciato allo schema insight.

- [ ] **Step 1: Scrivi il test — `backend/tests/test_insight.py`**
```python
from app.ai.insight import FakeInsightGenerator, LiteLLMInsightGenerator


def test_fake_coerces_to_schema():
    out = FakeInsightGenerator({"summary": "ok", "themes": [{"title": "T", "detail": "d", "evidence": "e"}]}).generate({})
    assert out["summary"] == "ok"
    assert out["themes"][0]["title"] == "T"
    assert out["anomalies"] == [] and out["recommendations"] == [] and out["caveats"] == []


def test_litellm_parses_json_in_markdown():
    raw = 'Ecco:\n```json\n{"summary":"s","caveats":["c1"],"recommendations":[{"title":"R","detail":"d"}]}\n```'
    out = LiteLLMInsightGenerator(complete_fn=lambda *a, **k: raw).generate({})
    assert out["summary"] == "s"
    assert out["caveats"] == ["c1"]
    assert out["recommendations"][0]["title"] == "R"


def test_litellm_bad_output_is_empty_schema():
    out = LiteLLMInsightGenerator(complete_fn=lambda *a, **k: "non json").generate({})
    assert out == {"summary": "", "themes": [], "anomalies": [], "recommendations": [], "caveats": []}
```

- [ ] **Step 2: Esegui (fallisce)** — `pytest tests/test_insight.py -v`.

- [ ] **Step 3: Crea `backend/app/ai/insight.py`**
```python
from __future__ import annotations

import json
import re
from typing import Callable, Protocol

_JSON_BLOCK = re.compile(r"\{.*\}", re.DOTALL)
_OBJ_LISTS = ("themes", "anomalies", "recommendations")


class InsightGenerator(Protocol):
    def generate(self, digest: dict) -> dict: ...


def _empty() -> dict:
    return {"summary": "", "themes": [], "anomalies": [], "recommendations": [], "caveats": []}


def _coerce(data: object) -> dict:
    out = _empty()
    if not isinstance(data, dict):
        return out
    out["summary"] = str(data.get("summary") or "")
    for key in _OBJ_LISTS:
        items = data.get(key)
        coerced = []
        if isinstance(items, list):
            for it in items:
                if isinstance(it, dict):
                    coerced.append({
                        "title": str(it.get("title") or ""),
                        "detail": str(it.get("detail") or ""),
                        "evidence": str(it.get("evidence") or ""),
                    })
        out[key] = coerced
    caveats = data.get("caveats")
    out["caveats"] = [str(c) for c in caveats] if isinstance(caveats, list) else []
    return out


class FakeInsightGenerator:
    def __init__(self, result: dict) -> None:
        self._result = result

    def generate(self, digest: dict) -> dict:
        return _coerce(self._result)


class LiteLLMInsightGenerator:
    def __init__(self, complete_fn: Callable[..., str] | None = None) -> None:
        self._complete = complete_fn

    def _complete_fn(self) -> Callable[..., str]:
        if self._complete is not None:
            return self._complete
        from app.ingest.ai.llm import complete

        return complete

    def _build_prompt(self, digest: dict) -> str:
        return (
            "Sei un analista di social listening. Scrivi un report in ITALIANO basato ESCLUSIVAMENTE "
            "sui dati forniti (metriche pre-calcolate e un campione di testi reali). NON inventare numeri.\n"
            "Cita le evidenze: in 'evidence' metti un numero del digest o una breve citazione dal campione.\n"
            f"Digest JSON:\n{json.dumps(digest, ensure_ascii=False, default=str)}\n\n"
            "Rispondi SOLO con un oggetto JSON con questa forma esatta:\n"
            '{"summary": "...", "themes": [{"title","detail","evidence"}], '
            '"anomalies": [{"title","detail","evidence"}], '
            '"recommendations": [{"title","detail"}], "caveats": ["..."]}'
        )

    def generate(self, digest: dict) -> dict:
        raw = self._complete_fn()([{"role": "user", "content": self._build_prompt(digest)}])
        match = _JSON_BLOCK.search(raw or "")
        try:
            data = json.loads(match.group(0)) if match else {}
        except json.JSONDecodeError:
            data = {}
        return _coerce(data)


def get_insight_generator() -> InsightGenerator:
    return LiteLLMInsightGenerator()
```

- [ ] **Step 4: Esegui (passa)** — `pytest tests/test_insight.py -v`.
- [ ] **Step 5: Commit**
```bash
git add backend/app/ai/insight.py backend/tests/test_insight.py
git commit -m "feat: InsightGenerator (LiteLLM + fake) con validazione difensiva dello schema"
```

---

## Task 3: Modello `AiInsight` + migration

**Files:**
- Create: `backend/app/models/ai_insight.py`, `backend/tests/test_ai_insight_model.py`, `backend/alembic/versions/<rev>_m4_ai_insights.py`
- Modify: `backend/app/models/__init__.py`

**Interfaces:**
- Produces: `AiInsight(id, project_id FK unique, filters:dict, content:dict, created_at, updated_at)`.

- [ ] **Step 1: Scrivi il test — `backend/tests/test_ai_insight_model.py`**
```python
from sqlalchemy.orm import sessionmaker

from app.models import AiInsight, Project


def test_ai_insight_roundtrip(db_engine):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P")
        s.add(p)
        s.flush()
        s.add(AiInsight(project_id=p.id, filters={"channel": "x"}, content={"summary": "s"}))
        s.commit()
        loaded = s.query(AiInsight).one()
        assert loaded.project_id == p.id
        assert loaded.content["summary"] == "s"
        assert loaded.filters["channel"] == "x"
```

- [ ] **Step 2: Esegui (fallisce)** — `ImportError: cannot import name 'AiInsight'`.

- [ ] **Step 3: Crea `backend/app/models/ai_insight.py`**
```python
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, func
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

from app.db import Base


class AiInsight(Base):
    __tablename__ = "ai_insights"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), unique=True, index=True)
    filters: Mapped[dict | None] = mapped_column(JSON, default=None)
    content: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None, onupdate=func.now())
```

- [ ] **Step 4: Registra in `backend/app/models/__init__.py`**
```python
from app.models.project import Project
from app.models.dataset import Dataset
from app.models.mention import Mention
from app.models.mapping_template import MappingTemplate
from app.models.index_config import IndexConfig
from app.models.ai_insight import AiInsight

__all__ = ["Project", "Dataset", "Mention", "MappingTemplate", "IndexConfig", "AiInsight"]
```

- [ ] **Step 5: Esegui (passa)** — `pytest tests/test_ai_insight_model.py -v`.

- [ ] **Step 6: Crea la migration a mano** (head attuale `c3d4e5f6a7b8`). File `backend/alembic/versions/d4e5f6a7b8c9_m4_ai_insights.py`:
```python
"""m4: ai_insights table

Revision ID: d4e5f6a7b8c9
Revises: c3d4e5f6a7b8
"""
from alembic import op
import sqlalchemy as sa

revision = "d4e5f6a7b8c9"
down_revision = "c3d4e5f6a7b8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ai_insights",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("filters", sa.JSON(), nullable=True),
        sa.Column("content", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id"),
    )
    op.create_index(op.f("ix_ai_insights_project_id"), "ai_insights", ["project_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_ai_insights_project_id"), table_name="ai_insights")
    op.drop_table("ai_insights")
```

- [ ] **Step 7: Single head** — `pytest tests/test_migration.py -v`.
- [ ] **Step 8: Commit**
```bash
git add backend/app/models/ backend/alembic/versions/ backend/tests/test_ai_insight_model.py
git commit -m "feat: modello AiInsight + migration M4 (ai_insights)"
```

---

## Task 4: Export CSV + Excel (`exports/`)

**Files:**
- Create: `backend/app/exports/__init__.py` (vuoto), `backend/app/exports/csv.py`, `backend/app/exports/excel.py`
- Test: `backend/tests/test_exports.py`

**Interfaces:**
- Consumes: `app.ingest.normalize:FIELD_TYPES`, `openpyxl`.
- Produces: `mentions_csv(rows: list[dict]) -> bytes`; `mentions_workbook(rows: list[dict], summary: dict, indices: dict) -> bytes`.

- [ ] **Step 1: Scrivi il test — `backend/tests/test_exports.py`**
```python
import io

from openpyxl import load_workbook

from app.exports.csv import mentions_csv
from app.exports.excel import mentions_workbook

ROWS = [
    {"id": 1, "author_handle": "@joe", "text": "love", "channel": "x", "sentiment": 1.0, "reach": 100},
    {"id": 2, "author_handle": "@ann", "text": "hate", "channel": "web", "sentiment": -1.0, "reach": 50},
]
SUMMARY = {"total_mentions": 2, "total_reach": 150, "total_engagement": 0.0,
           "sentiment_breakdown": {"positive": 1, "neutral": 0, "negative": 1, "unknown": 0},
           "channel_breakdown": [{"channel": "x", "volume": 1}, {"channel": "web", "volume": 1}]}
INDICES = {"visibility": {"value": 50.0}, "reputational_impact": {"value": 0.0, "coverage": 1.0}}


def test_mentions_csv_has_header_and_rows():
    data = mentions_csv(ROWS).decode("utf-8")
    lines = data.strip().splitlines()
    assert lines[0].startswith("id,")
    assert "@joe" in data and "@ann" in data
    assert len(lines) == 3  # header + 2


def test_mentions_workbook_has_two_sheets():
    wb = load_workbook(io.BytesIO(mentions_workbook(ROWS, SUMMARY, INDICES)))
    assert wb.sheetnames == ["Mentions", "Summary"]
    ws = wb["Mentions"]
    assert ws.cell(row=1, column=1).value == "id"
    assert ws.max_row == 3  # header + 2
    summary_text = "\n".join(str(c.value) for row in wb["Summary"].iter_rows() for c in row if c.value)
    assert "Visibilità" in summary_text or "Visibilita" in summary_text
    assert "150" in summary_text  # total reach
```

- [ ] **Step 2: Esegui (fallisce)** — `ModuleNotFoundError`.

- [ ] **Step 3: Crea `backend/app/exports/__init__.py` (vuoto) e `backend/app/exports/csv.py`**
```python
from __future__ import annotations

import csv
import io

from app.ingest.normalize import FIELD_TYPES

_HEADER = ["id"] + list(FIELD_TYPES)


def mentions_csv(rows: list[dict]) -> bytes:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=_HEADER, extrasaction="ignore")
    writer.writeheader()
    for r in rows:
        writer.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in _HEADER})
    return buf.getvalue().encode("utf-8")
```

- [ ] **Step 4: Crea `backend/app/exports/excel.py`**
```python
from __future__ import annotations

import io

from openpyxl import Workbook

from app.ingest.normalize import FIELD_TYPES

_HEADER = ["id"] + list(FIELD_TYPES)


def mentions_workbook(rows: list[dict], summary: dict, indices: dict) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Mentions"
    ws.append(_HEADER)
    for r in rows:
        ws.append([_cell(r.get(k)) for k in _HEADER])

    s = wb.create_sheet("Summary")
    s.append(["Metrica", "Valore"])
    s.append(["Totale mentions", summary.get("total_mentions")])
    s.append(["Reach totale", summary.get("total_reach")])
    s.append(["Engagement totale", summary.get("total_engagement")])
    s.append([])
    sb = summary.get("sentiment_breakdown", {})
    s.append(["Sentiment", "Conteggio"])
    for label, key in (("Positivo", "positive"), ("Neutro", "neutral"), ("Negativo", "negative"), ("N/D", "unknown")):
        s.append([label, sb.get(key, 0)])
    s.append([])
    s.append(["Canale", "Volume"])
    for c in summary.get("channel_breakdown", []):
        s.append([c.get("channel"), c.get("volume")])
    s.append([])
    s.append(["Indice di Visibilità", indices.get("visibility", {}).get("value")])
    rep = indices.get("reputational_impact", {})
    s.append(["Impatto Reputazionale", rep.get("value")])
    s.append(["Copertura sentiment", rep.get("coverage")])

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _cell(value):
    # openpyxl accetta str/numeri/None/datetime; converte liste/dict a stringa.
    if isinstance(value, (list, dict)):
        return str(value)
    return value
```

- [ ] **Step 5: Esegui (passa)** — `pytest tests/test_exports.py -v`.
- [ ] **Step 6: Commit**
```bash
git add backend/app/exports/ backend/tests/test_exports.py
git commit -m "feat: export CSV + workbook Excel (Mentions + Summary)"
```

---

## Task 5: API insight (POST/GET) + schemi

**Files:**
- Create: `backend/app/schemas/output.py`, `backend/app/api/output.py`, `backend/tests/test_insight_api.py`
- Modify: `backend/app/main.py`, `backend/tests/conftest.py`

**Interfaces:**
- Consumes: `app.api.analytics:_require_project, _get_or_seed_config, _fetch_rows`; `app.ai.digest:build_digest`; `app.ai.insight:InsightGenerator, FakeInsightGenerator, get_insight_generator`; `app.models:AiInsight`.
- Produces: `POST /projects/{id}/insight`, `GET /projects/{id}/insight`; dependency `get_insight_generator` (override nei test).

- [ ] **Step 1: Crea `backend/app/schemas/output.py`**
```python
from pydantic import BaseModel


class InsightOut(BaseModel):
    content: dict
    filters: dict | None
    created_at: str | None
```

- [ ] **Step 2: Override generator in `backend/tests/conftest.py`** — aggiungi gli import e, dentro la fixture `client` (dopo l'override del suggester), aggiungi:
```python
from app.ai.insight import FakeInsightGenerator
from app.api.output import get_insight_generator
...
    app.dependency_overrides[get_insight_generator] = lambda: FakeInsightGenerator(
        {"summary": "fake", "themes": [], "anomalies": [], "recommendations": [], "caveats": []}
    )
```

- [ ] **Step 3: Scrivi il test — `backend/tests/test_insight_api.py`**
```python
from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.models import Mention, Project


def _seed(db_engine):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P")
        s.add(p); s.flush()
        s.add(Mention(project_id=p.id, author_handle="@joe", text="love", channel="x",
                      sentiment=1.0, reach=100, published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)))
        s.commit()
        return p.id


def test_post_then_get_insight(client, db_engine):
    pid = _seed(db_engine)
    gen = client.post(f"/projects/{pid}/insight")
    assert gen.status_code == 200
    assert gen.json()["content"]["summary"] == "fake"
    got = client.get(f"/projects/{pid}/insight")
    assert got.json()["content"]["summary"] == "fake"


def test_get_insight_none_when_absent(client):
    p = client.post("/projects", json={"name": "Empty"}).json()
    assert client.get(f"/projects/{p['id']}/insight").json() is None


def test_post_insight_empty_project_has_caveat(client):
    p = client.post("/projects", json={"name": "NoData"}).json()
    body = client.post(f"/projects/{p['id']}/insight").json()
    assert body["content"]["caveats"]
```

- [ ] **Step 4: Esegui (fallisce)** — 404.

- [ ] **Step 5: Crea `backend/app/api/output.py` (parte insight)**
```python
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.ai.digest import build_digest
from app.ai.insight import InsightGenerator, LiteLLMInsightGenerator
from app.api.analytics import _fetch_rows, _get_or_seed_config, _require_project
from app.db import get_db
from app.models import AiInsight
from app.schemas.output import InsightOut

router = APIRouter(tags=["output"])


def get_insight_generator() -> InsightGenerator:
    return LiteLLMInsightGenerator()


def _insight_out(row: AiInsight) -> InsightOut:
    return InsightOut(
        content=row.content, filters=row.filters,
        created_at=row.created_at.isoformat() if row.created_at else None,
    )


@router.post("/projects/{project_id}/insight", response_model=InsightOut)
def generate_insight(
    project_id: int,
    frm: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    channel: str | None = Query(None),
    db: Session = Depends(get_db),
    generator: InsightGenerator = Depends(get_insight_generator),
) -> InsightOut:
    _require_project(db, project_id)
    config = _get_or_seed_config(db, project_id).config
    rows = _fetch_rows(db, project_id, frm, to, channel)
    filters = {"from": frm, "to": to, "channel": channel}
    if not rows:
        content = {"summary": "", "themes": [], "anomalies": [], "recommendations": [],
                   "caveats": ["Nessun dato per i filtri selezionati."]}
    else:
        content = generator.generate(build_digest(rows, config))
    existing = db.query(AiInsight).filter(AiInsight.project_id == project_id).first()
    if existing is None:
        existing = AiInsight(project_id=project_id, filters=filters, content=content)
        db.add(existing)
    else:
        existing.filters = filters
        existing.content = content
        db.add(existing)
    db.commit()
    db.refresh(existing)
    return _insight_out(existing)


@router.get("/projects/{project_id}/insight", response_model=InsightOut | None)
def get_insight(project_id: int, db: Session = Depends(get_db)) -> InsightOut | None:
    _require_project(db, project_id)
    row = db.query(AiInsight).filter(AiInsight.project_id == project_id).first()
    return _insight_out(row) if row else None
```

- [ ] **Step 6: Includi il router in `backend/app/main.py`**
```python
from app.api import projects, ingest, mentions, schema, analytics, output
...
app.include_router(output.router)
```

- [ ] **Step 7: Esegui (passa)** — `pytest tests/test_insight_api.py -v`.
- [ ] **Step 8: Commit**
```bash
git add backend/app/schemas/output.py backend/app/api/output.py backend/app/main.py backend/tests/conftest.py backend/tests/test_insight_api.py
git commit -m "feat: API insight (POST genera+persiste, GET ultimo) con generator mockabile"
```

---

## Task 6: API export (CSV + XLSX)

**Files:**
- Modify: `backend/app/api/output.py`
- Test: `backend/tests/test_export_api.py`

**Interfaces:**
- Consumes: `app.exports.csv:mentions_csv`, `app.exports.excel:mentions_workbook`, `app.metrics.aggregate:summarize`, indici M3, `_fetch_rows`.
- Produces: `GET /projects/{id}/export.csv`, `GET /projects/{id}/export.xlsx`.

- [ ] **Step 1: Scrivi il test — `backend/tests/test_export_api.py`**
```python
import io

from datetime import datetime, timezone

from openpyxl import load_workbook
from sqlalchemy.orm import sessionmaker

from app.models import Mention, Project


def _seed(db_engine):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P")
        s.add(p); s.flush()
        s.add(Mention(project_id=p.id, author_handle="@joe", text="love", channel="x",
                      sentiment=1.0, reach=100, published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)))
        s.commit()
        return p.id


def test_export_csv(client, db_engine):
    pid = _seed(db_engine)
    r = client.get(f"/projects/{pid}/export.csv")
    assert r.status_code == 200
    assert "text/csv" in r.headers["content-type"]
    assert "attachment" in r.headers["content-disposition"]
    assert "@joe" in r.text


def test_export_xlsx(client, db_engine):
    pid = _seed(db_engine)
    r = client.get(f"/projects/{pid}/export.xlsx")
    assert r.status_code == 200
    wb = load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames == ["Mentions", "Summary"]
```

- [ ] **Step 2: Esegui (fallisce)** — 404.

- [ ] **Step 3: Aggiungi a `backend/app/api/output.py`** gli import + le due route:
```python
from fastapi import Response

from app.exports.csv import mentions_csv
from app.exports.excel import mentions_workbook
from app.metrics.aggregate import daily_visibility_components, summarize
from app.metrics.indices import reputational_impact_index, visibility_index


def _indices_block(rows: list[dict], config: dict) -> dict:
    vis = visibility_index(daily_visibility_components(rows), config["visibility_weights"])
    rep = reputational_impact_index(rows, config)
    return {"visibility": {"value": vis["value"]},
            "reputational_impact": {"value": rep["value"], "coverage": rep["coverage"]}}


@router.get("/projects/{project_id}/export.csv")
def export_csv(
    project_id: int,
    frm: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    channel: str | None = Query(None),
    db: Session = Depends(get_db),
) -> Response:
    _require_project(db, project_id)
    rows = _fetch_rows(db, project_id, frm, to, channel)
    return Response(
        content=mentions_csv(rows), media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="project-{project_id}-mentions.csv"'},
    )


@router.get("/projects/{project_id}/export.xlsx")
def export_xlsx(
    project_id: int,
    frm: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    channel: str | None = Query(None),
    db: Session = Depends(get_db),
) -> Response:
    _require_project(db, project_id)
    config = _get_or_seed_config(db, project_id).config
    rows = _fetch_rows(db, project_id, frm, to, channel)
    data = mentions_workbook(rows, summarize(rows), _indices_block(rows, config))
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="project-{project_id}.xlsx"'},
    )
```

- [ ] **Step 4: Esegui + intera suite** — `pytest -q` (tutti verdi).
- [ ] **Step 5: Commit**
```bash
git add backend/app/api/output.py backend/tests/test_export_api.py
git commit -m "feat: API export.csv e export.xlsx (download con filtri)"
```

---

## Task 7: Frontend — client API insight/export

**Files:**
- Modify: `frontend/src/api.ts`, `frontend/src/api.test.ts`

**Interfaces:**
- Produces: `getInsight`, `generateInsight`, `exportUrl`; tipi `Insight`, `InsightContent`, `InsightItem`.

- [ ] **Step 1: Estendi `frontend/src/api.ts`** (in coda, mantieni l'esistente):
```typescript
export interface InsightItem { title: string; detail: string; evidence?: string }
export interface InsightContent {
  summary: string;
  themes: InsightItem[];
  anomalies: InsightItem[];
  recommendations: InsightItem[];
  caveats: string[];
}
export interface Insight {
  content: InsightContent;
  filters: AnalyticsFilters | null;
  created_at: string | null;
}

export async function getInsight(projectId: number): Promise<Insight | null> {
  const r = await fetch(`${BASE}/projects/${projectId}/insight`);
  if (!r.ok) throw new Error(`getInsight failed: ${r.status}`);
  return r.json();
}

export async function generateInsight(projectId: number, filters: AnalyticsFilters = {}): Promise<Insight> {
  const r = await fetch(`${BASE}/projects/${projectId}/insight${qs(filters)}`, { method: "POST" });
  if (!r.ok) throw new Error(`generateInsight failed: ${r.status}`);
  return r.json();
}

export function exportUrl(projectId: number, kind: "csv" | "xlsx", filters: AnalyticsFilters = {}): string {
  return `${BASE}/projects/${projectId}/export.${kind}${qs(filters)}`;
}
```
> Nota: `qs` e `AnalyticsFilters` esistono già da M3 in `api.ts`.

- [ ] **Step 2: Aggiungi test in `frontend/src/api.test.ts`** (in coda):
```typescript
import { generateInsight, exportUrl } from "./api";
import type { Insight } from "./api";

test("generateInsight POSTs and returns content", async () => {
  const fake: Insight = { content: { summary: "s", themes: [], anomalies: [], recommendations: [], caveats: [] }, filters: null, created_at: null };
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(fake), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  const r = await generateInsight(5, { channel: "x" });
  expect(r.content.summary).toBe("s");
  expect(spy).toHaveBeenCalledWith("/api/projects/5/insight?channel=x", expect.objectContaining({ method: "POST" }));
});

test("exportUrl builds a filtered download url", () => {
  expect(exportUrl(5, "xlsx", { from: "2026-05-01" })).toBe("/api/projects/5/export.xlsx?from=2026-05-01");
});
```

- [ ] **Step 3: Esegui** — `cd frontend && npm run test` (tutti verdi).
- [ ] **Step 4: Commit**
```bash
git add frontend/src/api.ts frontend/src/api.test.ts
git commit -m "feat: client API insight/export + exportUrl"
```

---

## Task 8: Frontend — tab Report + filtri sollevati

**Files:**
- Create: `frontend/src/components/report/Report.tsx`, `InsightPanel.tsx`, `ExportPanel.tsx`
- Modify: `frontend/src/components/dashboard/Dashboard.tsx`, `frontend/src/App.tsx`

**Interfaces:**
- Consumes: `api.ts` (insight/export), `Filters` (M3).
- Produces: `Report({projectId, filters, onFilters})`; `Dashboard` accetta `filters`/`onFilters` via props; `App` con tab "Report".

- [ ] **Step 1: Refactor `Dashboard.tsx` — filtri via props.** Cambia la firma e rimuovi lo stato locale `filters`:
```typescript
export function Dashboard({
  projectId, filters, onFilters,
}: {
  projectId: number; filters: AnalyticsFilters; onFilters: (f: AnalyticsFilters) => void;
}) {
```
Rimuovi la riga `const [filters, setFilters] = useState<AnalyticsFilters>({});` e sostituisci ogni `setFilters` con `onFilters`. Aggiorna l'import dei tipi (`AnalyticsFilters` da `../../api`). Tutto il resto invariato.

- [ ] **Step 2: Crea `frontend/src/components/report/InsightPanel.tsx`**
```typescript
import { useEffect, useState } from "react";
import { AnalyticsFilters, Insight, generateInsight, getInsight } from "../../api";

function Section({ title, items }: { title: string; items: { title: string; detail: string; evidence?: string }[] }) {
  if (items.length === 0) return null;
  return (
    <div className="mb-3">
      <h4 className="font-semibold text-sm">{title}</h4>
      <ul className="space-y-1">
        {items.map((it, i) => (
          <li key={i} className="text-sm">
            <span className="font-medium">{it.title}</span> — {it.detail}
            {it.evidence && <span className="text-gray-500"> ({it.evidence})</span>}
          </li>
        ))}
      </ul>
    </div>
  );
}

export function InsightPanel({ projectId, filters }: { projectId: number; filters: AnalyticsFilters }) {
  const [insight, setInsight] = useState<Insight | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getInsight(projectId).then(setInsight).catch(() => setInsight(null));
  }, [projectId]);

  async function run() {
    setError(null);
    setLoading(true);
    try {
      setInsight(await generateInsight(projectId, filters));
    } catch (e) {
      setError("Generazione non riuscita (LLM non disponibile o nessuna chiave provider).");
    } finally {
      setLoading(false);
    }
  }

  const c = insight?.content;
  return (
    <div className="p-4 border rounded-lg">
      <div className="flex items-center justify-between mb-2">
        <h3 className="font-semibold">Insight AI</h3>
        <button className="bg-black text-white px-3 py-1 rounded text-sm disabled:opacity-50" onClick={run} disabled={loading}>
          {loading ? "Genero…" : insight ? "Rigenera" : "Genera"}
        </button>
      </div>
      {error && <p className="text-red-600 text-sm mb-2">{error}</p>}
      {!c && <p className="text-gray-500 text-sm">Nessun insight ancora. Premi "Genera".</p>}
      {c && (
        <div>
          <p className="text-sm mb-3">{c.summary || <span className="text-gray-400">nessun riassunto</span>}</p>
          <Section title="Temi" items={c.themes} />
          <Section title="Anomalie" items={c.anomalies} />
          <Section title="Raccomandazioni" items={c.recommendations} />
          {c.caveats.length > 0 && (
            <p className="text-xs text-amber-700 mt-2">Note: {c.caveats.join(" · ")}</p>
          )}
        </div>
      )}
    </div>
  );
}
```

- [ ] **Step 3: Crea `frontend/src/components/report/ExportPanel.tsx`**
```typescript
import { AnalyticsFilters, exportUrl } from "../../api";

export function ExportPanel({ projectId, filters }: { projectId: number; filters: AnalyticsFilters }) {
  return (
    <div className="p-4 border rounded-lg">
      <h3 className="font-semibold mb-2">Export</h3>
      <p className="text-xs text-gray-500 mb-2">Rispetta i filtri correnti (data/canale).</p>
      <div className="flex gap-2">
        <a className="bg-black text-white px-3 py-1 rounded text-sm" href={exportUrl(projectId, "xlsx", filters)}>
          Esporta Excel
        </a>
        <a className="border px-3 py-1 rounded text-sm" href={exportUrl(projectId, "csv", filters)}>
          Esporta CSV
        </a>
      </div>
    </div>
  );
}
```

- [ ] **Step 4: Crea `frontend/src/components/report/Report.tsx`**
```typescript
import { AnalyticsFilters } from "../../api";
import { Filters } from "../dashboard/Filters";
import { InsightPanel } from "./InsightPanel";
import { ExportPanel } from "./ExportPanel";

export function Report({
  projectId, filters, onFilters, channels,
}: {
  projectId: number; filters: AnalyticsFilters; onFilters: (f: AnalyticsFilters) => void; channels: string[];
}) {
  return (
    <div className="space-y-4">
      <Filters value={filters} channels={channels} onChange={onFilters} />
      <InsightPanel projectId={projectId} filters={filters} />
      <ExportPanel projectId={projectId} filters={filters} />
    </div>
  );
}
```

- [ ] **Step 5: Aggiorna `frontend/src/App.tsx`** — solleva `filters`, aggiungi il tab "Report":
```typescript
import { useState } from "react";
import { AnalyticsFilters, IngestPreview } from "./api";
import { ProjectsPanel } from "./components/ProjectsPanel";
import { UploadPanel } from "./components/UploadPanel";
import { MappingReview } from "./components/MappingReview";
import { MentionsTable } from "./components/MentionsTable";
import { Dashboard } from "./components/dashboard/Dashboard";
import { Report } from "./components/report/Report";

export default function App() {
  const [projectId, setProjectId] = useState<number | null>(null);
  const [preview, setPreview] = useState<IngestPreview | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [tab, setTab] = useState<"dati" | "dashboard" | "report">("dati");
  const [filters, setFilters] = useState<AnalyticsFilters>({});

  return (
    <div className="max-w-5xl mx-auto p-6 space-y-4">
      <h1 className="text-2xl font-bold">Research.Insight</h1>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <ProjectsPanel
          selectedId={projectId}
          onSelect={(id) => { setProjectId(id); setPreview(null); setTab("dati"); setFilters({}); }}
        />
        <div className="md:col-span-2 space-y-4">
          {projectId === null ? (
            <p className="text-gray-500">Seleziona o crea un progetto per iniziare.</p>
          ) : (
            <>
              <div className="flex gap-2 border-b">
                {(["dati", "dashboard", "report"] as const).map((t) => (
                  <button key={t}
                    className={`px-3 py-1 -mb-px border-b-2 ${tab === t ? "border-black font-semibold" : "border-transparent text-gray-500"}`}
                    onClick={() => setTab(t)}>
                    {t === "dati" ? "Dati" : t === "dashboard" ? "Dashboard" : "Report"}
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
              ) : tab === "dashboard" ? (
                <Dashboard projectId={projectId} filters={filters} onFilters={setFilters} />
              ) : (
                <Report projectId={projectId} filters={filters} onFilters={setFilters} channels={[]} />
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
```
> Nota: `Report` riceve `channels={[]}` (la lista canali per il filtro nel tab Report è opzionale; la Dashboard popola i propri canali da `summary`). Per M4 va bene una lista vuota nel tab Report (il filtro canale resta usabile via la barra della Dashboard); non duplicare il fetch.

- [ ] **Step 6: Verifica** — `cd frontend && npm run test && npm run build` (test verdi, build pulita).
- [ ] **Step 7: Commit**
```bash
git add frontend/src/
git commit -m "feat: tab Report (insight AI + export) e filtri sollevati a App"
```

---

## Task 9: docs ed e2e

**Files:**
- Modify: `docker-compose.yml` (nessuna nuova env necessaria — verifica), `CLAUDE.md`, `README.md`

- [ ] **Step 1: Avvia lo stack pulito e applica la migration**
```bash
docker compose -f docker-compose.yml -f docker-compose.verify.yml down -v
docker compose -f docker-compose.yml -f docker-compose.verify.yml up --build -d db backend
sleep 10 && curl -s http://localhost:8001/health
```
Expected: log con `Running upgrade c3d4e5f6a7b8 -> d4e5f6a7b8c9` e `{"status":"ok"}`.

- [ ] **Step 2: Verifica e2e API** — importa un CSV (flusso M2), poi:
```bash
curl -s -X POST "http://localhost:8001/projects/$PID/insight" | python3 -m json.tool   # con generator reale serve chiave; senza chiave -> errore gestito
curl -s -o /tmp/out.xlsx "http://localhost:8001/projects/$PID/export.xlsx" && python3 -c "from openpyxl import load_workbook; print(load_workbook('/tmp/out.xlsx').sheetnames)"
curl -s "http://localhost:8001/projects/$PID/export.csv" | head -3
```
Expected: export.xlsx → `['Mentions','Summary']`; export.csv header + righe.

- [ ] **Step 3: Verifica e2e browser (Playwright, porte ≠ 5173)** — importa dati → tab **Report** → "Esporta Excel" scarica un .xlsx valido; se è presente una chiave provider, "Genera" produce il report (altrimenti il generator finto in test copre il flusso). Cattura screenshot.

- [ ] **Step 4: Aggiorna `CLAUDE.md`** — aggiungi:
```markdown
- **Output (M4):** `backend/app/ai/` (digest + InsightGenerator LiteLLM/fake) e `backend/app/exports/` (CSV, Excel openpyxl). Endpoint `POST/GET /projects/{id}/insight` (ultimo insight per progetto) e `GET /projects/{id}/export.csv|xlsx` (filtri). Frontend: tab "Report" (insight + export). Roadmap residua: PPTX, ask-your-data.
```

- [ ] **Step 5: Aggiorna `README.md`** — voce M4 (report AI + export Excel/CSV sui filtri correnti; insight richiede chiave provider LLM nel `.env`).

- [ ] **Step 6: Commit**
```bash
git add docker-compose.yml CLAUDE.md README.md
git commit -m "chore: docs M4 (AI insight + export) e verifica e2e"
```

---

## Self-Review (completata in planning)

- **Copertura spec M4:** digest grounding (metriche M3 + campione testi) ✅ (Task 1); InsightGenerator mockabile + validazione schema ✅ (Task 2); persistenza ultimo insight ✅ (Task 3, 5); export Excel(2 fogli)+CSV ✅ (Task 4, 6); API insight/export con filtri ✅ (Task 5, 6); frontend tab Report + filtri sollevati ✅ (Task 8); LLM mockato nei test ✅ (Task 5 conftest); openpyxl dep ✅ (Task 1). PPTX/ask-your-data fuori scope.
- **Placeholder scan:** nessun TBD; ogni step ha codice completo; migration hand-written con down_revision sull'head M4-precedente (`c3d4e5f6a7b8`).
- **Coerenza tipi/firme:** `build_digest`/`select_text_sample` (Task 1) usati in Task 5; `InsightGenerator`/`FakeInsightGenerator`/`get_insight_generator` coerenti tra Task 2/5/conftest; `mentions_csv`/`mentions_workbook` (Task 4) usati in Task 6; `_fetch_rows`/`_get_or_seed_config`/`_require_project` riusati da `app.api.analytics`; tipi frontend `Insight`/`InsightContent` allineati a `InsightOut`; `Dashboard` props (`filters`,`onFilters`) coerenti tra Task 8 e App.

## Note per l'esecuzione
- Branch corrente: `m4-insight-export` (riallineato sopra le fix mapping/Text). Test backend su SQLite (LLM mockato). Porte e2e ≠ 5173.
- L'API insight/export riusa gli helper di `app.api.analytics` (import dei `_fetch_rows`/`_get_or_seed_config`/`_require_project`): accoppiamento accettabile per non duplicare il fetch filtrato.
