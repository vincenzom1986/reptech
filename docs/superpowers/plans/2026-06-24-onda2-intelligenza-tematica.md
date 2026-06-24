# Onda 2 — Intelligenza tematica · Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Aggiungere clusterizzazione tematica (temi indotti via LLM da un campione + assegnazione keyword deterministica) e segnali deboli (temi emergenti, polarity-neutral), in una nuova sezione Dashboard "Temi".

**Architecture:** Due fasi disaccoppiate sullo stile `digest`→`insight`. **Fase A** (LLM, costo costante): campione a cap fisso → tassonomia di temi `{id,name,description,keywords[]}`, persistita in una nuova tabella `project_themes`. **Fase B** (deterministica, on-the-fly, O(n)): assegnazione keyword multi-label sulle righe filtrate + metriche/trend per tema + delta vs finestra precedente (`previous_window`, pattern Onda 1) + segnali deboli. Frontend: nuova sezione "Temi" con blocco segnali deboli + mappa dei temi, helper di ordinamento puri testati.

**Tech Stack:** FastAPI + SQLAlchemy 2.0 + Alembic + LiteLLM (backend); React + TS + Vite + Recharts + vitest (frontend). Test backend `pytest` (SQLite in-memory, fake generator, nessun LLM reale).

## Global Constraints

- Layer LLM provider-agnostic via LiteLLM: chiamate solo attraverso `app.ingest.ai.llm.complete(messages, *, model=...)`. **Nessuna chiamata LLM reale nei test** (usare `FakeThemeGenerator`, override in `conftest.py`).
- Scelta modello come Onda 1: `?model=` inoltrato; **id sconosciuto → HTTP 502** (nessuna whitelist); default da `settings.llm_model`.
- Deve **scalare oltre ~57k mention**: la Fase A campiona a cap fisso (default `400`); la Fase B è un'unica passata O(n). `_fetch_rows` carica già solo le colonne servite.
- Funzioni di metrica **pure** (nessun I/O), nello stile di `app/metrics/insights.py`. Riuso di `_bucket_sentiment`, `_num` (`app/metrics/aggregate.py`), `week_start`, `previous_window` (`app/metrics/insights.py`).
- Segnali deboli **deterministici**, soglie in `index-config` (chiave `weak_signal`), validate come `peak_sensitivity`. Default: `max_share=0.05`, `growth_threshold=50`, `neg_threshold=-0.4`, `focus="emergent"`. Retro-compat: config senza la chiave usano i default (lettura con `.get`).
- Emergenza **polarity-neutral**: un tema a basso volume in crescita è segnalato a prescindere dal sentiment (positivo o negativo).
- Frontend: **nessuna nuova dipendenza**; riuso `lib/deltaFormat`, `lib/sentimentTone`, `components/ui/*` (Card/Button/Skeleton), Recharts. Test frontend = **logica pura** (no render di componenti, come `dashboardData.test.ts`).
- Commit frequenti, un commit per task. Spec di riferimento: `docs/superpowers/specs/2026-06-24-onda2-intelligenza-tematica-design.md`.

---

## File Structure

**Backend (create):**
- `backend/app/models/project_themes.py` — modello `ProjectThemes`.
- `backend/alembic/versions/e5f6a7b8c9d0_onda2_project_themes.py` — migrazione tabella.
- `backend/app/ai/themes.py` — `ThemeGenerator` (Protocol), `LiteLLMThemeGenerator`, `FakeThemeGenerator`, `_coerce_taxonomy`, `sample_for_taxonomy`.
- `backend/app/metrics/themes.py` — `assign_themes`, `theme_breakdown` (+ helper puri).
- `backend/app/api/themes.py` — endpoint `POST /themes/generate`, `GET /themes`, dependency `get_theme_generator`.
- Test: `backend/tests/test_themes_unit.py`, `backend/tests/test_themes_metrics.py`, `backend/tests/test_themes_api.py`.

**Backend (modify):**
- `backend/app/models/__init__.py` — registra `ProjectThemes`.
- `backend/app/main.py` — `include_router(themes.router)`.
- `backend/app/metrics/indices.py` — `weak_signal` in `DEFAULT_INDEX_CONFIG`.
- `backend/app/api/analytics.py` — `_validate_config` valida `weak_signal`.
- `backend/tests/conftest.py` — override `get_theme_generator` con `FakeThemeGenerator`.

**Frontend (create):**
- `frontend/src/lib/themesView.ts` (+ `.test.ts`) — `weakSignals`, `sortByFocus`, `weakSignalLabel`.
- `frontend/src/components/themes/ThemeCard.tsx`, `WeakSignals.tsx`, `ThemesPanel.tsx`.

**Frontend (modify):**
- `frontend/src/api.ts` (+ `api.test.ts`) — tipi `Theme`/`ThemesResult`, `getThemes`, `generateThemes`, `IndexConfigData.weak_signal`.
- `frontend/src/components/layout/Sidebar.tsx` — `Section` + NAV con "temi".
- `frontend/src/App.tsx` — titolo + render sezione "temi".

---

## Task 1: Tabella `project_themes` (modello + migrazione)

**Files:**
- Create: `backend/app/models/project_themes.py`
- Modify: `backend/app/models/__init__.py`
- Create: `backend/alembic/versions/e5f6a7b8c9d0_onda2_project_themes.py`
- Test: `backend/tests/test_themes_metrics.py` (un test di round-trip qui; il resto del file arriva nei task successivi)

**Interfaces:**
- Produces: modello `ProjectThemes(id, project_id, themes: list, sample_size: int|None, model: str|None, created_at)`. **Non** unique su `project_id` (si conserva lo storico; l'ultima per `created_at`/`id` è quella attiva).

- [ ] **Step 1: Write the failing test**

In `backend/tests/test_themes_metrics.py`:
```python
from sqlalchemy.orm import sessionmaker

from app.models import Project, ProjectThemes


def test_project_themes_roundtrip(db_engine):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P"); s.add(p); s.flush()
        s.add(ProjectThemes(
            project_id=p.id,
            themes=[{"id": "a", "name": "A", "description": "", "keywords": ["x"]}],
            sample_size=3, model="m",
        ))
        s.commit()
        row = s.query(ProjectThemes).filter_by(project_id=p.id).one()
        assert row.themes[0]["name"] == "A"
        assert row.sample_size == 3
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/test_themes_metrics.py::test_project_themes_roundtrip -v`
Expected: FAIL with `ImportError: cannot import name 'ProjectThemes'`.

- [ ] **Step 3: Create the model**

`backend/app/models/project_themes.py`:
```python
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, Text, func
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

from app.db import Base


class ProjectThemes(Base):
    __tablename__ = "project_themes"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    themes: Mapped[list] = mapped_column(JSON)
    sample_size: Mapped[int | None] = mapped_column(Integer, default=None)
    model: Mapped[str | None] = mapped_column(Text, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
```

- [ ] **Step 4: Register the model**

In `backend/app/models/__init__.py`, add the import and `__all__` entry:
```python
from app.models.project import Project
from app.models.dataset import Dataset
from app.models.mention import Mention
from app.models.mapping_template import MappingTemplate
from app.models.index_config import IndexConfig
from app.models.ai_insight import AiInsight
from app.models.project_themes import ProjectThemes

__all__ = ["Project", "Dataset", "Mention", "MappingTemplate", "IndexConfig", "AiInsight", "ProjectThemes"]
```

- [ ] **Step 5: Run test to verify it passes**

Run: `cd backend && python -m pytest tests/test_themes_metrics.py::test_project_themes_roundtrip -v`
Expected: PASS (conftest's `create_all` builds the table from the registered model).

- [ ] **Step 6: Write the Alembic migration**

`backend/alembic/versions/e5f6a7b8c9d0_onda2_project_themes.py`:
```python
"""onda2: project_themes table

Revision ID: e5f6a7b8c9d0
Revises: d4e5f6a7b8c9
"""
from alembic import op
import sqlalchemy as sa

revision = "e5f6a7b8c9d0"
down_revision = "d4e5f6a7b8c9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "project_themes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("themes", sa.JSON(), nullable=False),
        sa.Column("sample_size", sa.Integer(), nullable=True),
        sa.Column("model", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_project_themes_project_id"), "project_themes", ["project_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_project_themes_project_id"), table_name="project_themes")
    op.drop_table("project_themes")
```

- [ ] **Step 7: Commit**

```bash
git add backend/app/models/project_themes.py backend/app/models/__init__.py \
        backend/alembic/versions/e5f6a7b8c9d0_onda2_project_themes.py \
        backend/tests/test_themes_metrics.py
git commit -m "feat(themes): tabella project_themes (modello + migrazione Alembic)"
```

---

## Task 2: Generatore di tassonomia (`app/ai/themes.py`)

**Files:**
- Create: `backend/app/ai/themes.py`
- Test: `backend/tests/test_themes_unit.py`

**Interfaces:**
- Consumes: `app.ingest.ai.llm.complete` (lazy import), `app.metrics.aggregate._bucket_sentiment`.
- Produces:
  - `ThemeGenerator` Protocol con `generate(self, sample: list[dict], model: str | None = None) -> list[dict]`.
  - `LiteLLMThemeGenerator`, `FakeThemeGenerator(themes: list[dict])`.
  - `_coerce_taxonomy(data: object) -> list[dict]` → lista di `{id,name,description,keywords[]}` (scarta voci senza `name` o senza `keywords`; `id` auto-slug se mancante).
  - `sample_for_taxonomy(rows: list[dict], cap: int = 400) -> list[dict]` → lista di `{"text": str}` (mix per sentiment, alta reach prima, testo troncato a 280).

- [ ] **Step 1: Write the failing tests**

`backend/tests/test_themes_unit.py`:
```python
from app.ai.themes import FakeThemeGenerator, _coerce_taxonomy, sample_for_taxonomy


def test_coerce_taxonomy_drops_invalid_and_autoslugs():
    out = _coerce_taxonomy({"themes": [
        {"id": "consegne", "name": "Consegne", "description": "d", "keywords": ["consegna", "ritardo"]},
        {"name": "NoKw", "keywords": []},      # scartato: niente keyword
        "garbage",                              # scartato: non dict
        {"name": "Auto Id", "keywords": ["x"]},  # tenuto: id auto-slug
    ])
    assert [t["id"] for t in out] == ["consegne", "auto-id"]
    assert out[0]["keywords"] == ["consegna", "ritardo"]


def test_coerce_taxonomy_accepts_bare_list():
    out = _coerce_taxonomy([{"name": "A", "keywords": ["k"]}])
    assert out[0]["id"] == "a"


def test_fake_theme_generator_returns_coerced():
    g = FakeThemeGenerator([{"name": "X", "keywords": ["k"]}])
    out = g.generate([{"text": "hello"}], model="anything")
    assert out[0]["name"] == "X" and out[0]["id"] == "x"


def test_sample_for_taxonomy_caps_and_has_text():
    rows = [{"id": i, "text": f"t{i}", "sentiment": 1.0 if i % 2 else -1.0, "reach": i} for i in range(50)]
    out = sample_for_taxonomy(rows, cap=10)
    assert len(out) == 10
    assert all(isinstance(s["text"], str) and s["text"] for s in out)


def test_sample_for_taxonomy_skips_textless_and_truncates():
    rows = [{"id": 1, "text": None, "reach": 99}, {"id": 2, "text": "x" * 400, "reach": 1}]
    out = sample_for_taxonomy(rows, cap=10)
    assert len(out) == 1 and len(out[0]["text"]) == 280
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && python -m pytest tests/test_themes_unit.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.ai.themes'`.

- [ ] **Step 3: Implement the module**

`backend/app/ai/themes.py`:
```python
from __future__ import annotations

import json
import re
from typing import Callable, Protocol

from app.metrics.aggregate import _bucket_sentiment

_JSON_BLOCK = re.compile(r"\{.*\}", re.DOTALL)
_SAMPLE_TRUNC = 280


class ThemeGenerator(Protocol):
    def generate(self, sample: list[dict], model: str | None = None) -> list[dict]: ...


def _slug(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return s or "tema"


def _coerce_taxonomy(data: object) -> list[dict]:
    items = data.get("themes") if isinstance(data, dict) else data
    out: list[dict] = []
    if not isinstance(items, list):
        return out
    for it in items:
        if not isinstance(it, dict):
            continue
        name = str(it.get("name") or "").strip()
        kws = it.get("keywords")
        keywords = [str(k).strip() for k in kws if str(k).strip()] if isinstance(kws, list) else []
        if not name or not keywords:
            continue
        tid = str(it.get("id") or "").strip() or _slug(name)
        out.append({
            "id": tid, "name": name,
            "description": str(it.get("description") or ""),
            "keywords": keywords,
        })
    return out


def sample_for_taxonomy(rows: list[dict], cap: int = 400) -> list[dict]:
    """Campione stratificato: mix per bucket sentiment, alta reach prima, testo troncato."""
    buckets: dict[str, list[dict]] = {"negative": [], "positive": [], "neutral": [], "unknown": []}
    for r in sorted(rows, key=lambda r: -float(r.get("reach") or 0)):
        if r.get("text"):
            buckets[_bucket_sentiment(r.get("sentiment"))].append(r)
    out: list[dict] = []
    idx = {k: 0 for k in buckets}
    order = ("negative", "positive", "neutral", "unknown")
    while len(out) < cap and any(idx[k] < len(buckets[k]) for k in buckets):
        for k in order:
            if len(out) >= cap:
                break
            if idx[k] < len(buckets[k]):
                r = buckets[k][idx[k]]
                idx[k] += 1
                out.append({"text": (r.get("text") or "")[:_SAMPLE_TRUNC]})
    return out


class FakeThemeGenerator:
    def __init__(self, themes: list[dict]) -> None:
        self._themes = themes

    def generate(self, sample: list[dict], model: str | None = None) -> list[dict]:
        return _coerce_taxonomy({"themes": self._themes})


class LiteLLMThemeGenerator:
    def __init__(self, complete_fn: Callable[..., str] | None = None) -> None:
        self._complete = complete_fn

    def _complete_fn(self) -> Callable[..., str]:
        if self._complete is not None:
            return self._complete
        from app.ingest.ai.llm import complete

        return complete

    def _build_prompt(self, sample: list[dict]) -> str:
        texts = [s["text"] for s in sample]
        return (
            "Sei un analista di social listening. Dai testi seguenti individua 8-15 TEMI di business "
            "ricorrenti (argomenti di cui si parla), in ITALIANO. Per ogni tema fornisci: un id breve "
            "(slug minuscolo), un nome leggibile, una descrizione di una frase, e 5-12 keyword/frasi-chiave "
            "(lemmi e varianti, italiano e inglese) utili a riconoscere il tema nei testi. "
            "Basati SOLO sui testi forniti.\n"
            f"Testi (campione):\n{json.dumps(texts, ensure_ascii=False)}\n\n"
            'Rispondi SOLO con JSON: {"themes":[{"id","name","description","keywords":[...]}]}'
        )

    def generate(self, sample: list[dict], model: str | None = None) -> list[dict]:
        raw = self._complete_fn()([{"role": "user", "content": self._build_prompt(sample)}], model=model)
        match = _JSON_BLOCK.search(raw or "")
        try:
            data = json.loads(match.group(0)) if match else {}
        except json.JSONDecodeError:
            data = {}
        return _coerce_taxonomy(data)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && python -m pytest tests/test_themes_unit.py -v`
Expected: PASS (5 tests).

- [ ] **Step 5: Commit**

```bash
git add backend/app/ai/themes.py backend/tests/test_themes_unit.py
git commit -m "feat(themes): generatore tassonomia LLM (+ Fake, coercizione, sampler)"
```

---

## Task 3: Assegnazione + metriche per tema (`app/metrics/themes.py`)

**Files:**
- Create: `backend/app/metrics/themes.py`
- Test: `backend/tests/test_themes_metrics.py` (aggiunge test alle funzioni; il round-trip del modello resta)

**Interfaces:**
- Consumes: `_bucket_sentiment`, `_num` (`app.metrics.aggregate`); `week_start` (`app.metrics.insights`).
- Produces:
  - `assign_themes(rows, taxonomy) -> tuple[dict[str, list[dict]], int]` → `({theme_id: [rows]}, classified_count)`. **Multi-label** (una mention può stare in più temi); `classified` conta le mention con ≥1 match.
  - `theme_breakdown(rows, prev_rows, taxonomy, config) -> dict` → `{"themes": [theme...], "classified", "unclassified", "total"}`, temi ordinati per `volume` desc. Ogni theme: `{id,name,description,volume,share,sentiment{pos,neu,neg},sentiment_score,delta_volume_pct,trend,reach_sum,engagement_avg,top_channel}`. **(`weak_signal` viene aggiunto nel Task 4.)** `prev_rows=None` → `delta_volume_pct=None`.

- [ ] **Step 1: Write the failing tests**

Append to `backend/tests/test_themes_metrics.py`:
```python
from app.metrics.themes import assign_themes, theme_breakdown

TAX = [
    {"id": "consegne", "name": "Consegne", "description": "", "keywords": ["consegna", "spedizione"]},
    {"id": "prezzi", "name": "Prezzi", "description": "", "keywords": ["prezzo", "costo"]},
]


def test_assign_themes_multilabel_and_unclassified():
    rows = [
        {"text": "consegna lenta e prezzo alto"},  # entrambi
        {"text": "prezzo ok"},                      # prezzi
        {"text": "nulla di rilevante"},             # nessuno
    ]
    by_theme, classified = assign_themes(rows, TAX)
    assert classified == 2
    assert len(by_theme["consegne"]) == 1
    assert len(by_theme["prezzi"]) == 2


def test_assign_word_boundary_no_substring_match():
    # "consegnare" NON deve matchare la keyword "consegna" (confine di parola)
    by_theme, classified = assign_themes([{"text": "vorrei consegnarexyz"}], TAX)
    assert classified == 0


def test_theme_breakdown_metrics_counts_and_delta():
    rows = [{"text": "consegna", "sentiment": -1.0, "reach": 10, "channel": "x",
             "published_at": "2026-05-04T00:00:00+00:00"} for _ in range(4)]
    prev = [{"text": "consegna", "sentiment": -1.0, "reach": 10, "channel": "x",
             "published_at": "2026-04-27T00:00:00+00:00"} for _ in range(2)]
    out = theme_breakdown(rows, prev, TAX, {})
    assert out["total"] == 4 and out["classified"] == 4 and out["unclassified"] == 0
    t = next(x for x in out["themes"] if x["id"] == "consegne")
    assert t["volume"] == 4
    assert t["sentiment"]["neg"] == 4
    assert t["sentiment_score"] == -1.0
    assert t["top_channel"] == "x"
    assert t["delta_volume_pct"] == 100  # 2 -> 4
    assert t["trend"] == [{"week_start": "2026-05-04", "volume": 4}]


def test_theme_breakdown_delta_none_without_previous():
    rows = [{"text": "consegna", "sentiment": 0.0, "published_at": "2026-05-04T00:00:00+00:00"}]
    out = theme_breakdown(rows, None, TAX, {})
    assert out["themes"][0]["delta_volume_pct"] is None
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && python -m pytest tests/test_themes_metrics.py -v`
Expected: FAIL with `ImportError: cannot import name 'assign_themes'`.

- [ ] **Step 3: Implement the module**

`backend/app/metrics/themes.py`:
```python
from __future__ import annotations

import re
from collections import Counter, defaultdict

from app.metrics.aggregate import _bucket_sentiment, _num
from app.metrics.insights import week_start


def _compile_matchers(taxonomy: list[dict]) -> list[tuple[str, re.Pattern]]:
    matchers: list[tuple[str, re.Pattern]] = []
    for t in taxonomy:
        kws = [re.escape(k) for k in t.get("keywords", []) if k]
        if not kws:
            continue
        pat = re.compile(r"(?<!\w)(?:%s)(?!\w)" % "|".join(kws), re.IGNORECASE | re.UNICODE)
        matchers.append((t["id"], pat))
    return matchers


def assign_themes(rows: list[dict], taxonomy: list[dict]) -> tuple[dict[str, list[dict]], int]:
    matchers = _compile_matchers(taxonomy)
    by_theme: dict[str, list[dict]] = {t["id"]: [] for t in taxonomy}
    classified = 0
    for r in rows:
        text = r.get("text") or ""
        matched = [tid for tid, pat in matchers if pat.search(text)]
        if matched:
            classified += 1
            for tid in matched:
                by_theme[tid].append(r)
    return by_theme, classified


def _theme_metrics(theme: dict, theme_rows: list[dict], classified: int) -> dict:
    pos = neg = neu = 0
    sent_sum = 0.0
    sent_cnt = 0
    reach_sum = eng_sum = 0.0
    channels: Counter = Counter()
    weeks: dict[str, int] = defaultdict(int)
    for r in theme_rows:
        b = _bucket_sentiment(r.get("sentiment"))
        if b == "positive":
            pos += 1
        elif b == "negative":
            neg += 1
        elif b == "neutral":
            neu += 1
        s = r.get("sentiment")
        if s is not None:
            sent_sum += float(s)
            sent_cnt += 1
        reach_sum += _num(r.get("reach"))
        eng_sum += _num(r.get("engagement"))
        ch = r.get("channel")
        if ch:
            channels[ch] += 1
        pub = r.get("published_at")
        if pub:
            weeks[week_start(pub)] += 1
    volume = len(theme_rows)
    return {
        "id": theme["id"], "name": theme["name"], "description": theme.get("description", ""),
        "volume": volume,
        "share": round(volume / classified, 4) if classified else 0.0,
        "sentiment": {"pos": pos, "neu": neu, "neg": neg},
        "sentiment_score": round(sent_sum / sent_cnt, 4) if sent_cnt else None,
        "delta_volume_pct": None,
        "trend": [{"week_start": w, "volume": v} for w, v in sorted(weeks.items())],
        "reach_sum": round(reach_sum),
        "engagement_avg": round(eng_sum / volume, 2) if volume else 0.0,
        "top_channel": channels.most_common(1)[0][0] if channels else None,
    }


def _delta_pct(cur: int, prev: int | None) -> int | None:
    if prev is None or prev <= 0:
        return None
    return round((cur - prev) / prev * 100)


def theme_breakdown(rows: list[dict], prev_rows: list[dict] | None, taxonomy: list[dict], config: dict) -> dict:
    by_theme, classified = assign_themes(rows, taxonomy)
    prev_by_theme = assign_themes(prev_rows, taxonomy)[0] if prev_rows is not None else None
    themes: list[dict] = []
    for t in taxonomy:
        m = _theme_metrics(t, by_theme[t["id"]], classified)
        prev_vol = len(prev_by_theme[t["id"]]) if prev_by_theme is not None else None
        m["delta_volume_pct"] = _delta_pct(m["volume"], prev_vol)
        themes.append(m)
    themes.sort(key=lambda m: -m["volume"])
    return {
        "themes": themes,
        "classified": classified,
        "unclassified": len(rows) - classified,
        "total": len(rows),
    }
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && python -m pytest tests/test_themes_metrics.py -v`
Expected: PASS (round-trip + 4 new tests).

- [ ] **Step 5: Commit**

```bash
git add backend/app/metrics/themes.py backend/tests/test_themes_metrics.py
git commit -m "feat(themes): assegnazione keyword multi-label + metriche/trend/delta per tema"
```

---

## Task 4: Segnali deboli (emergenza polarity-neutral + focus)

**Files:**
- Modify: `backend/app/metrics/themes.py`
- Modify: `backend/app/metrics/indices.py` (default config)
- Test: `backend/tests/test_themes_metrics.py` (nuovi test segnali deboli)

**Interfaces:**
- Consumes: il `theme_breakdown` del Task 3 e i conteggi `prev_by_theme`.
- Produces: ogni theme guadagna `weak_signal: {"is": bool, "reasons": list[str]}` con `reasons ⊆ {"emerging","very_negative","high_engagement"}`. Soglie da `config["weak_signal"]` con fallback ai default. `DEFAULT_INDEX_CONFIG["weak_signal"] = {"max_share":0.05,"growth_threshold":50,"neg_threshold":-0.4,"focus":"emergent"}`.
- Regola: `weak_signal.is` solo se `share < max_share` **e** almeno un marcatore. `emerging` è **polarity-neutral** (crescita: `prev_vol==0 and vol>0`, oppure `delta_volume_pct > growth_threshold`).

- [ ] **Step 1: Write the failing tests**

Append to `backend/tests/test_themes_metrics.py`:
```python
def test_weak_signal_emerging_is_polarity_neutral_positive():
    tax = [
        {"id": "big", "name": "Big", "keywords": ["bigkw"]},
        {"id": "small", "name": "Small", "keywords": ["smallkw"]},
    ]
    rows = [{"text": "bigkw", "sentiment": 0.0, "published_at": "2026-05-04T00:00:00+00:00"} for _ in range(20)]
    rows += [{"text": "smallkw great", "sentiment": 1.0, "published_at": "2026-05-04T00:00:00+00:00"} for _ in range(3)]
    prev = [{"text": "bigkw", "sentiment": 0.0, "published_at": "2026-04-27T00:00:00+00:00"} for _ in range(20)]
    prev += [{"text": "smallkw", "sentiment": 1.0, "published_at": "2026-04-27T00:00:00+00:00"} for _ in range(1)]
    out = theme_breakdown(rows, prev, tax, {"weak_signal": {"max_share": 0.5, "growth_threshold": 50}})
    small = next(t for t in out["themes"] if t["id"] == "small")
    assert small["weak_signal"]["is"] is True
    assert "emerging" in small["weak_signal"]["reasons"]
    assert small["sentiment_score"] > 0  # positivo, eppure flaggato


def test_weak_signal_requires_low_volume():
    tax = [{"id": "a", "name": "A", "keywords": ["akw"]}]
    rows = [{"text": "akw", "sentiment": -1.0, "published_at": "2026-05-04T00:00:00+00:00"} for _ in range(10)]
    prev = [{"text": "akw", "sentiment": -1.0, "published_at": "2026-04-27T00:00:00+00:00"} for _ in range(1)]
    # tema unico => share 1.0 => non "debole" anche se molto negativo e in crescita
    out = theme_breakdown(rows, prev, tax, {"weak_signal": {"max_share": 0.05}})
    assert out["themes"][0]["weak_signal"]["is"] is False


def test_weak_signal_very_negative_marker():
    tax = [
        {"id": "big", "name": "Big", "keywords": ["bigkw"]},
        {"id": "small", "name": "Small", "keywords": ["smallkw"]},
    ]
    rows = [{"text": "bigkw", "sentiment": 0.0, "published_at": "2026-05-04T00:00:00+00:00"} for _ in range(20)]
    rows += [{"text": "smallkw", "sentiment": -1.0, "published_at": "2026-05-04T00:00:00+00:00"} for _ in range(2)]
    out = theme_breakdown(rows, None, tax, {"weak_signal": {"max_share": 0.5, "neg_threshold": -0.4}})
    small = next(t for t in out["themes"] if t["id"] == "small")
    assert small["weak_signal"]["is"] is True
    assert "very_negative" in small["weak_signal"]["reasons"]
```

Also add a default-config test in `backend/tests/test_themes_metrics.py`:
```python
def test_default_index_config_has_weak_signal():
    from app.metrics.indices import DEFAULT_INDEX_CONFIG
    ws = DEFAULT_INDEX_CONFIG["weak_signal"]
    assert ws["focus"] == "emergent"
    assert ws["max_share"] == 0.05
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && python -m pytest tests/test_themes_metrics.py -k "weak_signal or default_index_config" -v`
Expected: FAIL (KeyError `weak_signal` on theme dict / missing default).

- [ ] **Step 3: Add the default config**

In `backend/app/metrics/indices.py`, extend `DEFAULT_INDEX_CONFIG`:
```python
DEFAULT_INDEX_CONFIG: dict = {
    "visibility_weights": {"reach": 0.40, "volume": 0.25, "audience": 0.20, "amplification": 0.15},
    "use_engagement_fallback": True,
    "authority_weighting": True,
    "peak_sensitivity": 2.0,
    "weak_signal": {"max_share": 0.05, "growth_threshold": 50, "neg_threshold": -0.4, "focus": "emergent"},
}
```

- [ ] **Step 4: Implement weak-signal logic in `app/metrics/themes.py`**

Add near the top (after imports):
```python
import statistics

_WEAK_DEFAULTS = {"max_share": 0.05, "growth_threshold": 50, "neg_threshold": -0.4, "focus": "emergent"}


def _weak_cfg(config: dict) -> dict:
    raw = config.get("weak_signal") or {}
    return {**_WEAK_DEFAULTS, **{k: raw[k] for k in _WEAK_DEFAULTS if k in raw}}


def _top_quartile(values: list[float]) -> float | None:
    vals = [v for v in values if v]
    if len(vals) < 4:
        return None
    return statistics.quantiles(sorted(vals), n=4)[2]


def _weak_signal(m: dict, prev_vol: int | None, eng_q: float | None, ws: dict) -> dict:
    if m["share"] >= ws["max_share"]:
        return {"is": False, "reasons": []}
    reasons: list[str] = []
    if prev_vol is not None:
        if prev_vol == 0 and m["volume"] > 0:
            reasons.append("emerging")
        elif (m["delta_volume_pct"] or 0) > ws["growth_threshold"]:
            reasons.append("emerging")
    ss = m["sentiment_score"]
    if ss is not None and ss < ws["neg_threshold"]:
        reasons.append("very_negative")
    if eng_q is not None and m["engagement_avg"] >= eng_q and m["engagement_avg"] > 0:
        reasons.append("high_engagement")
    return {"is": bool(reasons), "reasons": reasons}
```

Then update `theme_breakdown` to compute the flags (replace the loop + return):
```python
def theme_breakdown(rows: list[dict], prev_rows: list[dict] | None, taxonomy: list[dict], config: dict) -> dict:
    by_theme, classified = assign_themes(rows, taxonomy)
    prev_by_theme = assign_themes(prev_rows, taxonomy)[0] if prev_rows is not None else None
    ws = _weak_cfg(config)
    rows_built: list[tuple[dict, int | None]] = []
    for t in taxonomy:
        m = _theme_metrics(t, by_theme[t["id"]], classified)
        prev_vol = len(prev_by_theme[t["id"]]) if prev_by_theme is not None else None
        m["delta_volume_pct"] = _delta_pct(m["volume"], prev_vol)
        rows_built.append((m, prev_vol))
    eng_q = _top_quartile([m["engagement_avg"] for m, _ in rows_built])
    for m, prev_vol in rows_built:
        m["weak_signal"] = _weak_signal(m, prev_vol, eng_q, ws)
    themes = [m for m, _ in rows_built]
    themes.sort(key=lambda m: -m["volume"])
    return {
        "themes": themes,
        "classified": classified,
        "unclassified": len(rows) - classified,
        "total": len(rows),
    }
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `cd backend && python -m pytest tests/test_themes_metrics.py -v`
Expected: PASS (all, including the Task 3 tests which still pass since `weak_signal` is additive).

- [ ] **Step 6: Commit**

```bash
git add backend/app/metrics/themes.py backend/app/metrics/indices.py backend/tests/test_themes_metrics.py
git commit -m "feat(themes): segnali deboli (emergenza polarity-neutral + very_negative + high_engagement)"
```

---

## Task 5: Endpoint API + validazione config + router + conftest

**Files:**
- Create: `backend/app/api/themes.py`
- Modify: `backend/app/main.py`
- Modify: `backend/app/api/analytics.py` (`_validate_config`)
- Modify: `backend/tests/conftest.py`
- Test: `backend/tests/test_themes_api.py`

**Interfaces:**
- Consumes: `theme_breakdown` (Task 4), `sample_for_taxonomy` + `LiteLLMThemeGenerator`/`ThemeGenerator` (Task 2), `_fetch_rows`/`_get_or_seed_config`/`_require_project` (`app.api.analytics`), `previous_window` (`app.metrics.insights`), `ProjectThemes` (Task 1), `settings.llm_model`.
- Produces:
  - `get_theme_generator() -> ThemeGenerator` (dependency, override in test).
  - `POST /projects/{id}/themes/generate?model=` → `{themes, generated_at, model, sample_size}`; nessuna mention → 422; LLM error/empty → 502; persiste una riga `ProjectThemes`.
  - `GET /projects/{id}/themes?from&to&channel` → `{needs_generation, themes, classified, unclassified, total, meta}` (meta `{generated_at,model,count,focus}`); senza tassonomia → `needs_generation: true`.

- [ ] **Step 1: Write the failing tests**

`backend/tests/test_themes_api.py`:
```python
from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.models import Mention, Project


def _seed(db_engine):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P"); s.add(p); s.flush()
        # testi che contengono le keyword del FakeThemeGenerator del conftest (consegna / prezzo)
        s.add_all([
            Mention(project_id=p.id, text="consegna in ritardo", sentiment=-1.0, reach=10, channel="x",
                    published_at=datetime(2026, 5, 4, tzinfo=timezone.utc)),
            Mention(project_id=p.id, text="prezzo troppo alto", sentiment=-0.5, reach=5, channel="x",
                    published_at=datetime(2026, 5, 4, tzinfo=timezone.utc)),
        ])
        s.commit()
        return p.id


def test_get_themes_needs_generation_when_absent(client):
    p = client.post("/projects", json={"name": "x"}).json()
    body = client.get(f"/projects/{p['id']}/themes").json()
    assert body["needs_generation"] is True
    assert body["themes"] == []


def test_generate_then_get_themes(client, db_engine):
    pid = _seed(db_engine)
    gen = client.post(f"/projects/{pid}/themes/generate")
    assert gen.status_code == 200
    assert any(t["id"] == "consegne" for t in gen.json()["themes"])
    body = client.get(f"/projects/{pid}/themes").json()
    assert body["needs_generation"] is False
    assert body["total"] == 2
    consegne = next(t for t in body["themes"] if t["id"] == "consegne")
    assert consegne["volume"] == 1
    assert body["meta"]["focus"] == "emergent"


def test_generate_themes_empty_project_422(client):
    p = client.post("/projects", json={"name": "NoData"}).json()
    r = client.post(f"/projects/{p['id']}/themes/generate")
    assert r.status_code == 422


def test_generate_themes_llm_error_502(client, db_engine):
    from app.api.themes import get_theme_generator
    from app.ai.themes import FakeThemeGenerator
    from app.main import app

    pid = _seed(db_engine)

    class _Raising:
        def generate(self, sample, model=None):
            raise RuntimeError("no key")

    app.dependency_overrides[get_theme_generator] = lambda: _Raising()
    try:
        r = client.post(f"/projects/{pid}/themes/generate?model=foo/unknown")
        assert r.status_code == 502
    finally:
        app.dependency_overrides[get_theme_generator] = lambda: FakeThemeGenerator([
            {"id": "consegne", "name": "Consegne", "description": "", "keywords": ["consegna", "spedizione", "ritardo"]},
            {"id": "prezzi", "name": "Prezzi", "description": "", "keywords": ["prezzo", "costo", "caro"]},
        ])


def test_weak_signal_config_validation_rejects_bad_focus(client, db_engine):
    pid = _seed(db_engine)
    bad = {
        "visibility_weights": {"reach": 0.4, "volume": 0.25, "audience": 0.2, "amplification": 0.15},
        "weak_signal": {"focus": "nope"},
    }
    r = client.put(f"/projects/{pid}/index-config", json={"config": bad})
    assert r.status_code == 422
```

- [ ] **Step 2: Add the conftest override (so the API tests can run)**

In `backend/tests/conftest.py`, add imports and the override inside the `client` fixture (next to the existing overrides):
```python
from app.ai.themes import FakeThemeGenerator
from app.api.themes import get_theme_generator
```
and within `client`, after the insight override:
```python
    app.dependency_overrides[get_theme_generator] = lambda: FakeThemeGenerator([
        {"id": "consegne", "name": "Consegne", "description": "", "keywords": ["consegna", "spedizione", "ritardo"]},
        {"id": "prezzi", "name": "Prezzi", "description": "", "keywords": ["prezzo", "costo", "caro"]},
    ])
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `cd backend && python -m pytest tests/test_themes_api.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.api.themes'` (the conftest import itself fails, which is expected at this step).

- [ ] **Step 4: Implement the API module**

`backend/app/api/themes.py`:
```python
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.ai.themes import LiteLLMThemeGenerator, ThemeGenerator, sample_for_taxonomy
from app.api.analytics import _fetch_rows, _get_or_seed_config, _require_project
from app.config import settings
from app.db import get_db
from app.metrics.insights import previous_window
from app.metrics.themes import theme_breakdown
from app.models import ProjectThemes

router = APIRouter(tags=["themes"])


def get_theme_generator() -> ThemeGenerator:
    return LiteLLMThemeGenerator()


def _latest_taxonomy(db: Session, project_id: int) -> ProjectThemes | None:
    return (
        db.query(ProjectThemes)
        .filter(ProjectThemes.project_id == project_id)
        .order_by(ProjectThemes.created_at.desc(), ProjectThemes.id.desc())
        .first()
    )


@router.post("/projects/{project_id}/themes/generate")
def generate_themes(
    project_id: int,
    model: str | None = Query(None),
    db: Session = Depends(get_db),
    generator: ThemeGenerator = Depends(get_theme_generator),
) -> dict:
    _require_project(db, project_id)
    rows = _fetch_rows(db, project_id, None, None, None)  # tassonomia globale, stabile tra filtri
    if not rows:
        raise HTTPException(status_code=422, detail="Nessun dato per generare i temi.")
    sample = sample_for_taxonomy(rows)
    try:
        taxonomy = generator.generate(sample, model=model)
    except Exception:
        raise HTTPException(status_code=502, detail="Generazione temi non riuscita (LLM non disponibile o errore).")
    if not taxonomy:
        raise HTTPException(status_code=502, detail="Nessun tema prodotto dal modello.")
    row = ProjectThemes(project_id=project_id, themes=taxonomy,
                        sample_size=len(sample), model=model or settings.llm_model)
    db.add(row); db.commit(); db.refresh(row)
    return {"themes": taxonomy,
            "generated_at": row.created_at.isoformat() if row.created_at else None,
            "model": row.model, "sample_size": row.sample_size}


@router.get("/projects/{project_id}/themes")
def get_themes(
    project_id: int,
    frm: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    channel: str | None = Query(None),
    db: Session = Depends(get_db),
) -> dict:
    _require_project(db, project_id)
    tax_row = _latest_taxonomy(db, project_id)
    if tax_row is None:
        return {"needs_generation": True, "themes": [], "classified": 0,
                "unclassified": 0, "total": 0, "meta": None}
    config = _get_or_seed_config(db, project_id).config
    rows = _fetch_rows(db, project_id, frm, to, channel)
    prev_rows = None
    days = [r["published_at"][:10] for r in rows if r.get("published_at")]
    eff_start = frm or (min(days) if days else None)
    eff_end = to or (max(days) if days else None)
    if eff_start and eff_end:
        pf, pt = previous_window(eff_start, eff_end)
        prev_rows = _fetch_rows(db, project_id, pf, pt, channel)
    result = theme_breakdown(rows, prev_rows, tax_row.themes, config)
    result["needs_generation"] = False
    result["meta"] = {
        "generated_at": tax_row.created_at.isoformat() if tax_row.created_at else None,
        "model": tax_row.model, "count": len(tax_row.themes),
        "focus": (config.get("weak_signal") or {}).get("focus", "emergent"),
    }
    return result
```

- [ ] **Step 5: Register the router**

In `backend/app/main.py`:
```python
from app.api import projects, ingest, mentions, schema, analytics, output, themes
```
and after `app.include_router(output.router)`:
```python
app.include_router(themes.router)
```

- [ ] **Step 6: Extend `_validate_config`**

In `backend/app/api/analytics.py`, inside `_validate_config`, after the `peak_sensitivity` check:
```python
    ws = config.get("weak_signal")
    if ws is not None:
        if not isinstance(ws, dict):
            raise HTTPException(status_code=422, detail="weak_signal deve essere un oggetto")
        for k in ("max_share", "growth_threshold", "neg_threshold"):
            if k in ws and (not isinstance(ws[k], (int, float)) or isinstance(ws[k], bool)):
                raise HTTPException(status_code=422, detail=f"weak_signal.{k} deve essere numerico")
        if "focus" in ws and ws["focus"] not in ("emergent", "brand"):
            raise HTTPException(status_code=422, detail="weak_signal.focus deve essere 'emergent' o 'brand'")
```

- [ ] **Step 7: Run tests to verify they pass**

Run: `cd backend && python -m pytest tests/test_themes_api.py -v`
Expected: PASS (5 tests).

- [ ] **Step 8: Run the full backend suite (no regressions)**

Run: `cd backend && python -m pytest -q`
Expected: all green (previous 98 + new themes tests).

- [ ] **Step 9: Commit**

```bash
git add backend/app/api/themes.py backend/app/main.py backend/app/api/analytics.py \
        backend/tests/conftest.py backend/tests/test_themes_api.py
git commit -m "feat(themes): endpoint /themes/generate + /themes, validazione weak_signal, router"
```

---

## Task 6: Frontend — client API + tipi

**Files:**
- Modify: `frontend/src/api.ts`
- Test: `frontend/src/api.test.ts`

**Interfaces:**
- Produces:
  - `interface Theme { id; name; description; volume; share; sentiment{pos,neu,neg}; sentiment_score: number|null; delta_volume_pct: number|null; trend: WeeklyPoint[]; reach_sum; engagement_avg; top_channel: string|null; weak_signal: { is: boolean; reasons: string[] } }`
  - `interface ThemesResult { needs_generation: boolean; themes: Theme[]; classified; unclassified; total; meta: { generated_at: string|null; model: string|null; count: number; focus: string } | null }`
  - `getThemes(projectId, filters?) -> Promise<ThemesResult>`; `generateThemes(projectId, model?) -> Promise<{themes: ...; generated_at; model; sample_size}>`.
  - `IndexConfigData.weak_signal?: { max_share; growth_threshold; neg_threshold; focus: "emergent"|"brand" }`.

- [ ] **Step 1: Write the failing tests**

Append to `frontend/src/api.test.ts`:
```typescript
import { getThemes, generateThemes } from "./api";
import type { ThemesResult } from "./api";

test("getThemes fetches the themes endpoint with filters", async () => {
  const fake: ThemesResult = { needs_generation: false, themes: [], classified: 0, unclassified: 0, total: 0, meta: null };
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(fake), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  const out = await getThemes(4, { channel: "x" });
  expect(out.needs_generation).toBe(false);
  expect(spy).toHaveBeenCalledWith("/api/projects/4/analytics".replace("analytics", "themes") + "?channel=x");
});

test("generateThemes POSTs with optional model", async () => {
  const fake = { themes: [], generated_at: null, model: "m", sample_size: 0 };
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(fake), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  await generateThemes(5, "openai/gpt-4o");
  expect(spy).toHaveBeenCalledWith("/api/projects/5/themes/generate?model=openai%2Fgpt-4o", expect.objectContaining({ method: "POST" }));
});
```

> Note: the first test's URL is exactly `/api/projects/4/themes?channel=x`. The `.replace(...)` is just a readable way to write that string; use the literal `"/api/projects/4/themes?channel=x"` if you prefer.

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd frontend && npx vitest run src/api.test.ts`
Expected: FAIL — `getThemes`/`generateThemes` not exported.

- [ ] **Step 3: Implement the client additions**

In `frontend/src/api.ts`, add to `IndexConfigData`:
```typescript
export interface IndexConfigData {
  visibility_weights: { reach: number; volume: number; audience: number; amplification: number };
  use_engagement_fallback: boolean;
  authority_weighting: boolean;
  peak_sensitivity?: number;
  weak_signal?: { max_share: number; growth_threshold: number; neg_threshold: number; focus: "emergent" | "brand" };
}
```
and append (near the AI section):
```typescript
export interface Theme {
  id: string;
  name: string;
  description: string;
  volume: number;
  share: number;
  sentiment: { pos: number; neu: number; neg: number };
  sentiment_score: number | null;
  delta_volume_pct: number | null;
  trend: WeeklyPoint[];
  reach_sum: number;
  engagement_avg: number;
  top_channel: string | null;
  weak_signal: { is: boolean; reasons: string[] };
}

export interface ThemesMeta { generated_at: string | null; model: string | null; count: number; focus: string }

export interface ThemesResult {
  needs_generation: boolean;
  themes: Theme[];
  classified: number;
  unclassified: number;
  total: number;
  meta: ThemesMeta | null;
}

export async function getThemes(projectId: number, filters: AnalyticsFilters = {}): Promise<ThemesResult> {
  const r = await fetch(`${BASE}/projects/${projectId}/themes${qs(filters)}`);
  if (!r.ok) throw new Error(`getThemes failed: ${r.status}`);
  return r.json();
}

export interface GenerateThemesResult { themes: Theme[]; generated_at: string | null; model: string | null; sample_size: number }

export async function generateThemes(projectId: number, model?: string): Promise<GenerateThemesResult> {
  const s = model ? `?model=${encodeURIComponent(model)}` : "";
  const r = await fetch(`${BASE}/projects/${projectId}/themes/generate${s}`, { method: "POST" });
  if (!r.ok) throw new Error(`generateThemes failed: ${r.status}`);
  return r.json();
}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd frontend && npx vitest run src/api.test.ts`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/api.ts frontend/src/api.test.ts
git commit -m "feat(themes): client api.ts (Theme/ThemesResult, getThemes, generateThemes)"
```

---

## Task 7: Frontend — helper di vista puri (`lib/themesView.ts`)

**Files:**
- Create: `frontend/src/lib/themesView.ts`
- Test: `frontend/src/lib/themesView.test.ts`

**Interfaces:**
- Consumes: `Theme` (Task 6).
- Produces:
  - `weakSignals(themes: Theme[]) -> Theme[]` (filtra `weak_signal.is`).
  - `sortByFocus(themes: Theme[], focus: string) -> Theme[]` — `emergent`: per `delta_volume_pct` (desc) poi `volume`; `brand`: prima i `very_negative`, poi per `sentiment.neg`, poi `volume`.
  - `weakSignalLabel(reason: string) -> string`.

- [ ] **Step 1: Write the failing tests**

`frontend/src/lib/themesView.test.ts`:
```typescript
import { describe, it, expect } from "vitest";
import { sortByFocus, weakSignals, weakSignalLabel } from "./themesView";
import type { Theme } from "@/api";

function mk(p: Partial<Theme>): Theme {
  return {
    id: "x", name: "X", description: "", volume: 0, share: 0,
    sentiment: { pos: 0, neu: 0, neg: 0 }, sentiment_score: 0, delta_volume_pct: null,
    trend: [], reach_sum: 0, engagement_avg: 0, top_channel: null,
    weak_signal: { is: false, reasons: [] }, ...p,
  };
}

describe("themesView", () => {
  it("weakSignals keeps only flagged themes", () => {
    const a = mk({ id: "a", weak_signal: { is: true, reasons: ["emerging"] } });
    const b = mk({ id: "b" });
    expect(weakSignals([a, b]).map((t) => t.id)).toEqual(["a"]);
  });

  it("emergent focus ranks a positive fast-growing theme first", () => {
    const grow = mk({ id: "grow", delta_volume_pct: 200, sentiment_score: 1, volume: 3 });
    const flat = mk({ id: "flat", delta_volume_pct: 0, volume: 50 });
    expect(sortByFocus([flat, grow], "emergent").map((t) => t.id)).toEqual(["grow", "flat"]);
  });

  it("brand focus ranks the very_negative theme first", () => {
    const neg = mk({ id: "neg", weak_signal: { is: true, reasons: ["very_negative"] }, sentiment: { pos: 0, neu: 0, neg: 9 } });
    const grow = mk({ id: "grow", delta_volume_pct: 300, weak_signal: { is: true, reasons: ["emerging"] } });
    expect(sortByFocus([grow, neg], "brand").map((t) => t.id)).toEqual(["neg", "grow"]);
  });

  it("labels reasons in Italian", () => {
    expect(weakSignalLabel("emerging")).toBe("Tema emergente");
    expect(weakSignalLabel("very_negative")).toBe("Molto negativo");
    expect(weakSignalLabel("unknown")).toBe("unknown");
  });
});
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd frontend && npx vitest run src/lib/themesView.test.ts`
Expected: FAIL — module not found.

- [ ] **Step 3: Implement the helpers**

`frontend/src/lib/themesView.ts`:
```typescript
import { Theme } from "@/api";

export function weakSignals(themes: Theme[]): Theme[] {
  return themes.filter((t) => t.weak_signal.is);
}

export function sortByFocus(themes: Theme[], focus: string): Theme[] {
  const key = (t: Theme): number[] =>
    focus === "brand"
      ? [t.weak_signal.reasons.includes("very_negative") ? 1 : 0, t.sentiment.neg, t.volume]
      : [t.delta_volume_pct ?? 0, t.volume];
  return [...themes].sort((a, b) => {
    const ka = key(a);
    const kb = key(b);
    for (let i = 0; i < ka.length; i++) {
      if (kb[i] !== ka[i]) return kb[i] - ka[i];
    }
    return 0;
  });
}

const REASON_LABEL: Record<string, string> = {
  emerging: "Tema emergente",
  very_negative: "Molto negativo",
  high_engagement: "Alto engagement",
};

export function weakSignalLabel(reason: string): string {
  return REASON_LABEL[reason] ?? reason;
}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd frontend && npx vitest run src/lib/themesView.test.ts`
Expected: PASS (4 tests).

- [ ] **Step 5: Commit**

```bash
git add frontend/src/lib/themesView.ts frontend/src/lib/themesView.test.ts
git commit -m "feat(themes): helper di vista puri (weakSignals, sortByFocus, weakSignalLabel)"
```

---

## Task 8: Frontend — componenti + sezione "Temi"

**Files:**
- Create: `frontend/src/components/themes/ThemeCard.tsx`
- Create: `frontend/src/components/themes/WeakSignals.tsx`
- Create: `frontend/src/components/themes/ThemesPanel.tsx`
- Modify: `frontend/src/components/layout/Sidebar.tsx`
- Modify: `frontend/src/App.tsx`

**Interfaces:**
- Consumes: `getThemes`, `generateThemes`, `getAiModels`, `Theme`, `ThemesResult`, `AnalyticsFilters` (api); `weakSignals`, `sortByFocus`, `weakSignalLabel` (Task 7); `deltaLabel` (`lib/deltaFormat`); `Card`/`Button`/`Skeleton` (`components/ui`).
- Produces: `ThemesPanel({ projectId, filters }: { projectId: number; filters: AnalyticsFilters })`; `Section` union gains `"temi"`.

- [ ] **Step 1: Add the nav section**

In `frontend/src/components/layout/Sidebar.tsx`:
```typescript
import { BarChart3, Database, FileText, Tags } from "lucide-react";
```
```typescript
export type Section = "dati" | "dashboard" | "temi" | "report";

const NAV: { id: Section; label: string; icon: typeof Database }[] = [
  { id: "dati", label: "Dati", icon: Database },
  { id: "dashboard", label: "Dashboard", icon: BarChart3 },
  { id: "temi", label: "Temi", icon: Tags },
  { id: "report", label: "Report", icon: FileText },
];
```

- [ ] **Step 2: Create `ThemeCard.tsx`**

`frontend/src/components/themes/ThemeCard.tsx`:
```tsx
import { Theme } from "@/api";
import { Card, CardContent } from "@/components/ui/card";
import { deltaLabel } from "@/lib/deltaFormat";

const DELTA_TONE: Record<string, string> = {
  up: "bg-pos/15 text-pos",
  down: "bg-neg/15 text-neg",
  flat: "bg-muted text-muted-foreground",
};

export function ThemeCard({ theme }: { theme: Theme }) {
  const d = deltaLabel(theme.delta_volume_pct);
  const total = theme.sentiment.pos + theme.sentiment.neu + theme.sentiment.neg || 1;
  const pct = (n: number) => `${Math.round((n / total) * 100)}%`;
  return (
    <Card>
      <CardContent className="p-4">
        <div className="flex items-start justify-between gap-2">
          <div>
            <div className="text-sm font-semibold">{theme.name}</div>
            {theme.description && <p className="text-xs text-muted-foreground">{theme.description}</p>}
          </div>
          <div className="flex items-center gap-2">
            <span className="text-sm font-bold tabular-nums">{theme.volume}</span>
            {d && <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${DELTA_TONE[d.tone]}`} title="crescita vs periodo precedente">{d.text}</span>}
          </div>
        </div>
        <div className="mt-3 flex h-2 overflow-hidden rounded-full bg-muted">
          <span className="bg-pos" style={{ width: pct(theme.sentiment.pos) }} />
          <span className="bg-neu" style={{ width: pct(theme.sentiment.neu) }} />
          <span className="bg-neg" style={{ width: pct(theme.sentiment.neg) }} />
        </div>
        <div className="mt-2 flex items-center justify-between text-[11px] text-muted-foreground">
          <span>{theme.top_channel ?? "—"}</span>
          <span>{pct(theme.sentiment.pos)} pos · {pct(theme.sentiment.neg)} neg</span>
        </div>
      </CardContent>
    </Card>
  );
}
```

- [ ] **Step 3: Create `WeakSignals.tsx`**

`frontend/src/components/themes/WeakSignals.tsx`:
```tsx
import { Theme } from "@/api";
import { Card, CardContent } from "@/components/ui/card";
import { sortByFocus, weakSignalLabel, weakSignals } from "@/lib/themesView";

const REASON_TONE: Record<string, string> = {
  emerging: "bg-primary/15 text-primary",
  very_negative: "bg-neg/15 text-neg",
  high_engagement: "bg-amber-500/15 text-amber-700",
};

export function WeakSignals({ themes, focus }: { themes: Theme[]; focus: string }) {
  const flagged = sortByFocus(weakSignals(themes), focus).slice(0, 5);
  if (flagged.length === 0) return null;
  return (
    <Card>
      <CardContent className="p-4">
        <div className="text-xs font-medium uppercase tracking-wide text-muted-foreground">Segnali deboli</div>
        <div className="mt-3 grid gap-2 md:grid-cols-2">
          {flagged.map((t) => (
            <div key={t.id} className="rounded-lg border border-border p-3">
              <div className="flex items-center justify-between">
                <span className="text-sm font-semibold">{t.name}</span>
                <span className="text-xs text-muted-foreground tabular-nums">{t.volume} menzioni</span>
              </div>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {t.weak_signal.reasons.map((r) => (
                  <span key={r} className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${REASON_TONE[r] ?? "bg-muted text-muted-foreground"}`}>
                    {weakSignalLabel(r)}
                  </span>
                ))}
              </div>
            </div>
          ))}
        </div>
      </CardContent>
    </Card>
  );
}
```

- [ ] **Step 4: Create `ThemesPanel.tsx`**

`frontend/src/components/themes/ThemesPanel.tsx`:
```tsx
import { useEffect, useState } from "react";
import { AiModel, AnalyticsFilters, ThemesResult, generateThemes, getAiModels, getThemes } from "@/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { ThemeCard } from "./ThemeCard";
import { WeakSignals } from "./WeakSignals";

const TIER_LABEL: Record<string, string> = { top: "Migliori", balanced: "Bilanciati", cheap: "Economici", free: "Gratuiti" };
const TIER_ORDER = ["top", "balanced", "cheap", "free"];
const OTHER = "__other__";

export function ThemesPanel({ projectId, filters }: { projectId: number; filters: AnalyticsFilters }) {
  const [data, setData] = useState<ThemesResult | null>(null);
  const [models, setModels] = useState<AiModel[]>([]);
  const [model, setModel] = useState<string>("");
  const [custom, setCustom] = useState<string>("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => { setData(null); getThemes(projectId, filters).then(setData).catch(() => setData(null)); }, [projectId, filters]);
  useEffect(() => {
    getAiModels().then((r) => {
      setModels(r.models);
      setModel(r.models.some((m) => m.id === r.default) ? r.default : (r.models[0]?.id ?? OTHER));
    }).catch(() => { setModels([]); setModel(OTHER); });
  }, []);

  async function run() {
    setError(null);
    setBusy(true);
    const chosen = model === OTHER ? custom.trim() : model;
    try {
      await generateThemes(projectId, chosen || undefined);
      setData(await getThemes(projectId, filters));
    } catch {
      setError("Generazione non riuscita (LLM non disponibile o nessuna chiave provider).");
    } finally {
      setBusy(false);
    }
  }

  const grouped = TIER_ORDER
    .map((tier) => ({ tier, items: models.filter((m) => m.tier === tier) }))
    .filter((g) => g.items.length > 0);

  const selector = (
    <div className="flex items-center gap-2">
      <select className="h-8 max-w-[200px] rounded-md border border-input bg-background px-2 text-xs"
        value={model} onChange={(e) => setModel(e.target.value)} aria-label="Modello">
        {grouped.map((g) => (
          <optgroup key={g.tier} label={TIER_LABEL[g.tier] ?? g.tier}>
            {g.items.map((m) => <option key={m.id} value={m.id}>{m.label}</option>)}
          </optgroup>
        ))}
        <option value={OTHER}>Altro…</option>
      </select>
      <Button onClick={run} disabled={busy} size="sm">{busy ? "Genero…" : data && !data.needs_generation ? "Aggiorna temi" : "Genera temi"}</Button>
    </div>
  );

  if (!data) return <div className="grid gap-4 md:grid-cols-2">{Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-28 rounded-xl" />)}</div>;

  if (data.needs_generation) {
    return (
      <div className="space-y-3">
        {model === OTHER && (
          <input className="h-8 w-full rounded-md border border-input bg-background px-2 text-sm"
            placeholder="id modello LiteLLM (es. openrouter/...:free)" value={custom} onChange={(e) => setCustom(e.target.value)} />
        )}
        {error && <p className="text-sm text-destructive">{error}</p>}
        <Card><CardContent className="grid place-items-center gap-3 p-12 text-center">
          <p className="text-sm text-muted-foreground">Nessun tema ancora. Genera la mappa dei temi del progetto.</p>
          {selector}
        </CardContent></Card>
      </div>
    );
  }

  const coverage = data.total > 0 ? Math.round((data.unclassified / data.total) * 100) : 0;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="text-xs text-muted-foreground">
          {data.meta?.generated_at && <>Temi generati il {new Date(data.meta.generated_at).toLocaleDateString("it-IT")}{data.meta.model ? ` · ${data.meta.model}` : ""} · </>}
          {data.classified} di {data.total} menzioni classificate · {coverage}% non classificate
        </div>
        {selector}
      </div>
      {model === OTHER && (
        <input className="h-8 w-full rounded-md border border-input bg-background px-2 text-sm"
          placeholder="id modello LiteLLM (es. openrouter/...:free)" value={custom} onChange={(e) => setCustom(e.target.value)} />
      )}
      {error && <p className="text-sm text-destructive">{error}</p>}
      <WeakSignals themes={data.themes} focus={data.meta?.focus ?? "emergent"} />
      <div className="grid gap-4 md:grid-cols-2">
        {data.themes.map((t) => <ThemeCard key={t.id} theme={t} />)}
      </div>
    </div>
  );
}
```

- [ ] **Step 5: Wire the section into `App.tsx`**

In `frontend/src/App.tsx`, add the import:
```typescript
import { ThemesPanel } from "@/components/themes/ThemesPanel";
```
extend `TITLES`:
```typescript
const TITLES: Record<Section, string> = { dati: "Dati", dashboard: "Dashboard", temi: "Temi", report: "Report" };
```
and add the branch in the section ternary (between `dashboard` and the `report` fallback):
```tsx
        ) : section === "dashboard" ? (
          <Dashboard projectId={projectId} filters={filters} onFilters={setFilters} />
        ) : section === "temi" ? (
          <ThemesPanel projectId={projectId} filters={filters} />
        ) : (
          <Report projectId={projectId} filters={filters} onFilters={setFilters} channels={[]} />
        )}
```

- [ ] **Step 6: Typecheck + build + full frontend test run**

Run: `cd frontend && npx tsc --noEmit && npx vitest run && npm run build`
Expected: no TS errors; all vitest tests pass; build succeeds.

- [ ] **Step 7: Commit**

```bash
git add frontend/src/components/themes/ frontend/src/components/layout/Sidebar.tsx frontend/src/App.tsx
git commit -m "feat(themes): sezione Dashboard 'Temi' (segnali deboli + mappa temi + genera/aggiorna)"
```

---

## Task 9: Verifica end-to-end (manuale, Playwright)

**Files:** nessuno (verifica).

- [ ] **Step 1: Avvio dev (porte alternative)**

Backend verify su :8001 + DB :5433: `docker compose -f docker-compose.yml -f docker-compose.verify.yml up -d --build backend`. Frontend dev su porta libera (`frontend/vite.config.dev8001.mjs`, porta 5199, proxy `/api`→8001; assicurarsi che includa l'alias `@`). Applicare la migrazione (`alembic upgrade head`) sul DB verify.

- [ ] **Step 2: Percorso utente**

Con un progetto che ha mention ingerite: aprire la sezione **Temi** → stato empty con "Genera temi" → scegliere un modello (o "Altro…") → "Genera temi" → compaiono blocco **Segnali deboli** + **mappa dei temi** + riga di copertura. Cambiare un filtro (data/canale) → i temi si ri-assegnano senza ri-generare (nessuna nuova chiamata LLM). Verificare che un tema piccolo in crescita compaia tra i segnali deboli **anche se positivo**.

- [ ] **Step 3: Screenshot di verifica** con la skill/MCP Playwright (non è dipendenza dell'app).

---

## Self-Review (compilata)

**Spec coverage:**
- §2 Fase A (tassonomia LLM + sampler cap fisso) → Task 2. ✓
- §2 Fase B (assegnazione multi-label O(n) + metriche + delta `previous_window`) → Task 3. ✓
- §3 Persistenza `project_themes` (+ Alembic) → Task 1. ✓
- §4 API `/themes/generate` & `/themes` (needs_generation, 502 id ignoto, meta) → Task 5. ✓
- §5 Segnali deboli (emerging polarity-neutral, very_negative, high_engagement, soglie+focus in `index-config`, validazione, retro-compat) → Task 4 + Task 5. ✓
- §6 UX (sezione "Temi", segnali deboli in cima, mappa temi, riga copertura, selettore modello + "Altro…", riuso deltaFormat) → Task 7 + Task 8. ✓
- §7 Testing (pure functions, FakeThemeGenerator in conftest, endpoint, frontend logica pura) → Task 1–8. ✓
- §8 Multi-label + esposizione "non classificate" → Task 3 (`classified`/`unclassified`/`total`) + Task 8 (riga copertura). ✓
- Scala >57k: campione cap fisso (Task 2) + passata O(n) (Task 3). ✓

**Placeholder scan:** nessun TBD/TODO; ogni step ha codice/comando concreto. ✓

**Type consistency:** `generate(sample, model=None) -> list[dict]` (Task 2) usato in Task 5; `theme_breakdown(rows, prev_rows, taxonomy, config) -> {themes,classified,unclassified,total}` (Task 3/4) consumato in Task 5; `Theme`/`ThemesResult` (Task 6) consumati da `themesView` (Task 7) e componenti (Task 8); `weak_signal.reasons` valori `emerging|very_negative|high_engagement` coerenti tra backend (Task 4) e label frontend (Task 7). ✓

**Nota tag CSS sentiment:** i componenti usano `bg-pos/bg-neu/bg-neg` e `text-pos/text-neg` (token definiti in `index.css`, già usati da IndexCard). Se un token non esistesse, sostituire con la classe equivalente usata nei componenti dashboard esistenti.
