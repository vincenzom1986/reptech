# Executive summary LLM — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Un pannello lazy in cima alla Dashboard (sopra gli indici) con un bottone "Genera riepilogo" → un LLM sintetizza i segnali già calcolati dai pannelli Dashboard (momentum, picchi/estremi, indici, sentiment, canali) in `{headline, bullets}`.

**Architecture:** Backend: una funzione PURA `compress_signals` comprime gli output dei pannelli già cachati (`_cached_summary`/`_cached_momentum`/`_cached_indices`) in un digest compatto; un generator (`ExecutiveSummaryGenerator` Protocol + LiteLLM + Fake + DI, pattern `peak_summary.py`) lo trasforma in headline+bullet via `complete()`; un endpoint lazy `GET /analytics/executive-summary` orchestra riuso-pannelli → compress → generate, con cache in-memory dedicata. Frontend: card lazy `ExecutiveSummary.tsx` (pattern `WhatsChanging.tsx`).

**Tech Stack:** FastAPI + SQLAlchemy 2.0 (backend), LiteLLM (`app/ingest/ai/llm.py::complete`), React+TS+Vite+Tailwind + shadcn/ui (frontend), pytest + vitest.

## Global Constraints

- **Parità/riuso:** i numeri del digest vengono SOLO dai pannelli già cachati (`_cached_summary` con `lite=False`, `_cached_momentum`, `_cached_indices`) — nessun ricalcolo, nessuna query nuova, nessun GROUP BY nuovo.
- **VELOCITÀ (prima classe):** feature lazy dietro bottone (non tocca il primo paint); cache dedicata → rigenerazioni con stessi input gratis; NIENTE chiamate a `_cached_themes`/`entity_breakdown`/interaction-peak (scan pesanti a freddo) — il segnale-tema arriva da `momentum.movers` + temi di `weekly_extremes`/`sentiment_extremes`.
- **Nessuna migrazione, nessuna nuova dipendenza.**
- **Prompt in ITALIANO**, anti-invenzione ("NON inventare numeri, basati ESCLUSIVAMENTE sui segnali").
- **Errori endpoint:** dati vuoti → messaggio statico SENZA chiamare l'LLM (cachato); org senza provider → `NoProviderConfiguredError` risale (→ 409 handler globale); brand ignoto → `HTTPException(422)` risale (da `_resolve_brand_ids`); errore `complete()` o coerce completamente vuoto → 502 e NON cachato.
- **Frontend:** nessun component-test (no jsdom/testing-library) — solo `fetchExecutiveSummary` in `api.test.ts` + `npm run build`.
- **DI test:** override via `app.dependency_overrides[get_executive_summary_generator]` (pattern `test_peak_summary_api.py`); conftest fa `app.dependency_overrides.clear()`.
- **Smoke Postgres** obbligatorio (i `_cached_*` toccano PG) prima del merge; poi smoke live proj 50 (77k).
- **Commit trailer** (due `-m`): `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

## File Structure

- Create `backend/app/metrics/exec_signals.py` — pura `compress_signals` + `signals_have_data`.
- Create `backend/app/ai/executive_summary.py` — generator (Protocol/LiteLLM/Fake/DI) + `_parse`/`_coerce`.
- Modify `backend/app/metrics/graph_cache.py` — nuova istanza `exec_summary = LruCache(32)`.
- Modify `backend/app/api/analytics.py` — `_cached_executive_summary` + route `analytics_executive_summary`.
- Modify `backend/app/api/sentiment.py` — clear `exec_summary` a fine job.
- Modify `backend/tests/conftest.py` — clear `exec_summary` nel fixture `client`.
- Create `backend/tests/test_exec_signals.py` — unit `compress_signals`/`signals_have_data`.
- Create `backend/tests/test_executive_summary_gen.py` — unit `_parse`/`_coerce`/Fake.
- Create `backend/tests/test_executive_summary_api.py` — endpoint (DI Fake).
- Modify `frontend/src/api.ts` — `ExecutiveSummary` type + `fetchExecutiveSummary`.
- Create `frontend/src/components/dashboard/ExecutiveSummary.tsx` — card lazy.
- Modify `frontend/src/components/dashboard/Dashboard.tsx` — montaggio in cima.
- Modify `frontend/src/api.test.ts` — test `fetchExecutiveSummary`.

---

### Task 1: `compress_signals` (pura) — `app/metrics/exec_signals.py`

**Files:**
- Create: `backend/app/metrics/exec_signals.py`
- Test: `backend/tests/test_exec_signals.py`

**Interfaces:**
- Consumes: nulla (pura). Riceve i dict-output dei pannelli.
- Produces:
  - `compress_signals(*, filters: dict, summary: dict, momentum: dict, indices: dict) -> dict`
  - `signals_have_data(signals: dict) -> bool`
  - Shape del digest prodotto (usato da Task 3):
    ```
    {"window": {from,to,channel,brand,exclude_spam,exclude_duplicates},
     "totals": {"mentions": int, "interactions": number|None},
     "sentiment_split": {"positive_pct": float, "neutral_pct": float, "negative_pct": float},
     "momentum": {"kpis": [{key,label,kind,current,delta}], "themes_rising": [{name,delta_volume_pct,volume}], "themes_falling": [...]},
     "indices": {"visibility": {value,delta}, "reputational": {value,delta,coverage}},
     "peaks": {"volume": {week_start,theme}|None, "sentiment_positive": {...}|None, "sentiment_negative": {...}|None},
     "top_channels": [{channel,volume,sentiment:{pos,neu,neg}}]}
    ```

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/test_exec_signals.py
from app.metrics.exec_signals import compress_signals, signals_have_data

_SUMMARY = {
    "total_mentions": 200, "total_interactions": 1500,
    "sentiment_breakdown": {"positive": 100, "neutral": 60, "negative": 40, "unknown": 0},
    "channel_breakdown": [
        {"channel": "twitter", "volume": 120, "sentiment": {"pos": 40, "neu": 50, "neg": 30}},
        {"channel": "instagram", "volume": 80, "sentiment": {"pos": 60, "neu": 15, "neg": 5}},
    ],
    "weekly_extremes": {"max": {"week_start": "2026-02-02", "volume": 90, "theme": "Colazione"},
                        "min": {"week_start": "2026-03-09", "volume": 5, "theme": None}},
    "sentiment_extremes": {"positive": {"week_start": "2026-05-11", "count": 30, "theme": "Ricette"},
                           "negative": {"week_start": "2026-02-02", "count": 25, "theme": "Qualità"}},
}
_MOMENTUM = {
    "kpis": [
        {"key": "mentions", "label": "Menzioni", "kind": "count", "current": 200, "previous": 150, "delta": 33.3},
        {"key": "positive_pct", "label": "% Positivi", "kind": "share", "current": 50.0, "previous": 45.0, "delta": 5.0},
    ],
    "movers": {"rising": [{"id": "t1", "name": "Senza Zucchero", "volume": 40, "delta_volume_pct": 56.0, "sentiment_score": 0.4}],
               "falling": [{"id": "t2", "name": "Locale Sano", "volume": 10, "delta_volume_pct": -57.0, "sentiment_score": -0.1}]},
    "needs_generation": False,
}
_INDICES = {
    "visibility": {"value": 74.0, "delta": 2.0, "series": []},
    "reputational_impact": {"value": 59.0, "delta": -3.0, "coverage": 0.62, "series": []},
}
_FILTERS = {"from": "2026-05-01", "to": "2026-05-31", "channel": None, "brand": None,
            "exclude_spam": True, "exclude_duplicates": True}


def test_compress_signals_full():
    s = compress_signals(filters=_FILTERS, summary=_SUMMARY, momentum=_MOMENTUM, indices=_INDICES)
    assert s["totals"] == {"mentions": 200, "interactions": 1500}
    assert s["sentiment_split"] == {"positive_pct": 50.0, "neutral_pct": 30.0, "negative_pct": 20.0}
    assert s["window"]["from"] == "2026-05-01" and s["window"]["exclude_spam"] is True
    assert [k["key"] for k in s["momentum"]["kpis"]] == ["mentions", "positive_pct"]
    assert s["momentum"]["kpis"][0] == {"key": "mentions", "label": "Menzioni", "kind": "count", "current": 200, "delta": 33.3}
    assert s["momentum"]["themes_rising"] == [{"name": "Senza Zucchero", "delta_volume_pct": 56.0, "volume": 40}]
    assert s["momentum"]["themes_falling"] == [{"name": "Locale Sano", "delta_volume_pct": -57.0, "volume": 10}]
    assert s["indices"] == {"visibility": {"value": 74.0, "delta": 2.0},
                            "reputational": {"value": 59.0, "delta": -3.0, "coverage": 0.62}}
    assert s["peaks"]["volume"] == {"week_start": "2026-02-02", "theme": "Colazione"}
    assert s["peaks"]["sentiment_positive"] == {"week_start": "2026-05-11", "theme": "Ricette"}
    assert s["peaks"]["sentiment_negative"] == {"week_start": "2026-02-02", "theme": "Qualità"}
    assert s["top_channels"][0] == {"channel": "twitter", "volume": 120, "sentiment": {"pos": 40, "neu": 50, "neg": 30}}
    assert len(s["top_channels"]) == 2


def test_compress_signals_needs_generation_and_empty_extremes():
    mom = {"kpis": _MOMENTUM["kpis"], "movers": {"rising": [], "falling": []}, "needs_generation": True}
    summ = {**_SUMMARY, "weekly_extremes": None, "sentiment_extremes": None}
    s = compress_signals(filters=_FILTERS, summary=summ, momentum=mom, indices=_INDICES)
    assert s["momentum"]["themes_rising"] == [] and s["momentum"]["themes_falling"] == []
    assert s["peaks"] == {"volume": None, "sentiment_positive": None, "sentiment_negative": None}


def test_signals_have_data():
    full = compress_signals(filters=_FILTERS, summary=_SUMMARY, momentum=_MOMENTUM, indices=_INDICES)
    assert signals_have_data(full) is True
    empty_summary = {"total_mentions": 0, "total_interactions": 0, "sentiment_breakdown": {},
                     "channel_breakdown": [], "weekly_extremes": None, "sentiment_extremes": None}
    empty_mom = {"kpis": [], "movers": {"rising": [], "falling": []}, "needs_generation": False}
    empty = compress_signals(filters=_FILTERS, summary=empty_summary, momentum=empty_mom, indices=_INDICES)
    assert signals_have_data(empty) is False
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/test_exec_signals.py -v`
Expected: FAIL con `ModuleNotFoundError: No module named 'app.metrics.exec_signals'`.

- [ ] **Step 3: Write minimal implementation**

```python
# backend/app/metrics/exec_signals.py
from __future__ import annotations

_WINDOW_KEYS = ("from", "to", "channel", "brand", "exclude_spam", "exclude_duplicates")


def _pct(part, total) -> float:
    return round(100.0 * float(part) / float(total), 1) if total else 0.0


def _peak(d):
    if not d:
        return None
    return {"week_start": d.get("week_start"), "theme": d.get("theme")}


def _movers(items):
    return [{"name": m.get("name"), "delta_volume_pct": m.get("delta_volume_pct"),
             "volume": m.get("volume")} for m in (items or [])[:3]]


def compress_signals(*, filters: dict, summary: dict, momentum: dict, indices: dict) -> dict:
    """Comprime gli output dei pannelli Dashboard in un digest compatto per l'LLM.
    Tutti i numeri vengono dai pannelli (parità con lo schermo); nessun ricalcolo.
    Difensivo su chiavi mancanti (needs_generation, extremes None, filtri senza periodo)."""
    sb = summary.get("sentiment_breakdown") or {}
    total = summary.get("total_mentions") or 0
    kpis = [{"key": k.get("key"), "label": k.get("label"), "kind": k.get("kind"),
             "current": k.get("current"), "delta": k.get("delta")}
            for k in (momentum.get("kpis") or [])]
    movers = momentum.get("movers") or {}
    we = summary.get("weekly_extremes") or {}
    se = summary.get("sentiment_extremes") or {}
    channels = sorted((summary.get("channel_breakdown") or []),
                      key=lambda c: -(c.get("volume") or 0))[:5]
    vis = indices.get("visibility") or {}
    rep = indices.get("reputational_impact") or {}
    return {
        "window": {k: filters.get(k) for k in _WINDOW_KEYS},
        "totals": {"mentions": total, "interactions": summary.get("total_interactions")},
        "sentiment_split": {
            "positive_pct": _pct(sb.get("positive", 0), total),
            "neutral_pct": _pct(sb.get("neutral", 0), total),
            "negative_pct": _pct(sb.get("negative", 0), total),
        },
        "momentum": {"kpis": kpis, "themes_rising": _movers(movers.get("rising")),
                     "themes_falling": _movers(movers.get("falling"))},
        "indices": {"visibility": {"value": vis.get("value"), "delta": vis.get("delta")},
                    "reputational": {"value": rep.get("value"), "delta": rep.get("delta"),
                                     "coverage": rep.get("coverage")}},
        "peaks": {"volume": _peak(we.get("max")),
                  "sentiment_positive": _peak(se.get("positive")),
                  "sentiment_negative": _peak(se.get("negative"))},
        "top_channels": [{"channel": c.get("channel"), "volume": c.get("volume"),
                          "sentiment": c.get("sentiment")} for c in channels],
    }


def signals_have_data(signals: dict) -> bool:
    return bool((signals.get("totals") or {}).get("mentions"))
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd backend && python -m pytest tests/test_exec_signals.py -v`
Expected: PASS (3 test).

- [ ] **Step 5: Commit**

```bash
git add backend/app/metrics/exec_signals.py backend/tests/test_exec_signals.py
git commit -m "feat(exec-summary): compress_signals puro (digest dai pannelli cachati)" \
  -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

### Task 2: generator — `app/ai/executive_summary.py`

**Files:**
- Create: `backend/app/ai/executive_summary.py`
- Test: `backend/tests/test_executive_summary_gen.py`

**Interfaces:**
- Consumes: `compress_signals` output (Task 1) come `signals`; `app.ingest.ai.llm.complete`.
- Produces:
  - `ExecutiveSummaryGenerator` (Protocol): `generate(signals: dict, *, model=None, db=None, org_id=None) -> dict` → `{"headline": str, "bullets": list[str]}`.
  - `LiteLLMExecutiveSummaryGenerator(complete_fn=None)`, `FakeExecutiveSummaryGenerator(result: dict)`, `get_executive_summary_generator() -> ExecutiveSummaryGenerator`.
  - Helper `_parse(raw: str) -> dict`, `_coerce(data) -> dict`.

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/test_executive_summary_gen.py
from app.ai.executive_summary import (
    LiteLLMExecutiveSummaryGenerator, FakeExecutiveSummaryGenerator, _parse, _coerce,
)


def test_coerce_valid():
    out = _coerce({"headline": "  Titolo ", "bullets": ["a", "", "  b ", 3]})
    assert out == {"headline": "Titolo", "bullets": ["a", "b", "3"]}


def test_coerce_garbage():
    assert _coerce(None) == {"headline": "", "bullets": []}
    assert _coerce({"headline": 5, "bullets": "nope"}) == {"headline": "5", "bullets": []}


def test_parse_json_block_in_prose():
    raw = 'Ecco il riepilogo:\n{"headline": "H", "bullets": ["x", "y"]}\nfine.'
    assert _parse(raw) == {"headline": "H", "bullets": ["x", "y"]}


def test_parse_broken_json():
    assert _parse("non è json") == {"headline": "", "bullets": []}


def test_litellm_generator_uses_complete_fn():
    calls = {}
    def fake_complete(messages, *, model=None, db=None, org_id=None):
        calls["messages"] = messages
        calls["model"] = model
        return '{"headline": "H", "bullets": ["b1", "b2"]}'
    gen = LiteLLMExecutiveSummaryGenerator(complete_fn=fake_complete)
    out = gen.generate({"totals": {"mentions": 10}}, model="openai/gpt-4o", db=None, org_id=None)
    assert out == {"headline": "H", "bullets": ["b1", "b2"]}
    assert calls["model"] == "openai/gpt-4o"
    # prompt IT + anti-invenzione presenti nel system message
    assert "ESCLUSIVAMENTE" in calls["messages"][0]["content"]


def test_fake_generator_coerces():
    gen = FakeExecutiveSummaryGenerator({"headline": "F", "bullets": ["z", ""]})
    assert gen.generate({}, model=None) == {"headline": "F", "bullets": ["z"]}
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/test_executive_summary_gen.py -v`
Expected: FAIL con `ModuleNotFoundError: No module named 'app.ai.executive_summary'`.

- [ ] **Step 3: Write minimal implementation**

```python
# backend/app/ai/executive_summary.py
from __future__ import annotations

import json
import re
from typing import Callable, Protocol, TYPE_CHECKING

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

_JSON_BLOCK = re.compile(r"\{.*\}", re.DOTALL)
_MAX_BULLETS = 8


def _coerce(data: object) -> dict:
    out = {"headline": "", "bullets": []}
    if not isinstance(data, dict):
        return out
    out["headline"] = str(data.get("headline") or "").strip()
    bullets = data.get("bullets")
    if isinstance(bullets, list):
        clean = []
        for b in bullets:
            s = str(b if b is not None else "").strip()
            if s:
                clean.append(s)
            if len(clean) >= _MAX_BULLETS:
                break
        out["bullets"] = clean
    return out


def _parse(raw: str) -> dict:
    match = _JSON_BLOCK.search(raw or "")
    try:
        data = json.loads(match.group(0)) if match else {}
    except json.JSONDecodeError:
        data = {}
    return _coerce(data)


def _build_messages(signals: dict) -> list[dict]:
    system = (
        "Sei un analista di social/web listening. Scrivi un EXECUTIVE SUMMARY in ITALIANO "
        "basato ESCLUSIVAMENTE sui segnali forniti (metriche pre-calcolate della dashboard). "
        "NON inventare numeri e non aggiungere dati non presenti; ignora i segnali assenti o nulli. "
        "Produci 1 headline (una frase, la sintesi principale) e 4-6 bullet, ciascuno ancorato "
        "a un segnale (volume/momentum, sentiment, un picco, un indice, un tema, un canale). "
        "Conciso, adatto a un dirigente. "
        'Rispondi SOLO con JSON: {"headline": "...", "bullets": ["...", "..."]}'
    )
    user = "Segnali JSON:\n" + json.dumps(signals, ensure_ascii=False, default=str)
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


class ExecutiveSummaryGenerator(Protocol):
    def generate(self, signals: dict, *, model: str | None = None,
                 db: "Session | None" = None, org_id: int | None = None) -> dict: ...


class LiteLLMExecutiveSummaryGenerator:
    def __init__(self, complete_fn: Callable[..., str] | None = None) -> None:
        self._complete = complete_fn

    def _complete_fn(self) -> Callable[..., str]:
        if self._complete is not None:
            return self._complete
        from app.ingest.ai.llm import complete
        return complete

    def generate(self, signals: dict, *, model: str | None = None,
                 db: "Session | None" = None, org_id: int | None = None) -> dict:
        raw = self._complete_fn()(_build_messages(signals), model=model, db=db, org_id=org_id)
        return _parse(raw)


class FakeExecutiveSummaryGenerator:
    def __init__(self, result: dict) -> None:
        self._result = result

    def generate(self, signals: dict, *, model: str | None = None,
                 db: "Session | None" = None, org_id: int | None = None) -> dict:
        return _coerce(self._result)


def get_executive_summary_generator() -> ExecutiveSummaryGenerator:
    return LiteLLMExecutiveSummaryGenerator()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd backend && python -m pytest tests/test_executive_summary_gen.py -v`
Expected: PASS (6 test).

- [ ] **Step 5: Commit**

```bash
git add backend/app/ai/executive_summary.py backend/tests/test_executive_summary_gen.py
git commit -m "feat(exec-summary): generator LiteLLM/Fake (headline+bullets, coerce difensivo)" \
  -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

### Task 3: endpoint + cache + wiring — `analytics.py`, `graph_cache.py`, `sentiment.py`, `conftest.py`

**Files:**
- Modify: `backend/app/metrics/graph_cache.py` (dopo riga 43, `brand_ids = LruCache(16)`)
- Modify: `backend/app/api/analytics.py` (import + `_cached_executive_summary` + route, accanto a momentum/indices ~riga 542)
- Modify: `backend/app/api/sentiment.py` (blocco clear cache ~righe 73-75)
- Modify: `backend/tests/conftest.py` (blocco clear cache ~righe 94-96)
- Test: `backend/tests/test_executive_summary_api.py`

**Interfaces:**
- Consumes: `compress_signals`, `signals_have_data` (Task 1); `ExecutiveSummaryGenerator`, `get_executive_summary_generator`, `FakeExecutiveSummaryGenerator` (Task 2); esistenti `_cached_summary(db,pid,config,frm,to,channel,exclude_spam,exclude_duplicates,brand,lite)`, `_cached_momentum(...,brand)`, `_cached_indices(...,brand)`, `_require_project`, `_get_or_seed_config`, `graph_cache`, `_panel_cache_key`, `NoProviderConfiguredError`.
- Produces: `GET /projects/{id}/analytics/executive-summary` → `{"headline": str, "bullets": [str], "needs_generation": bool}`; `graph_cache.exec_summary` (LruCache).

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/test_executive_summary_api.py
from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.main import app
from app.models import Project, Mention
from app.api.analytics import get_executive_summary_generator
from app.ai.executive_summary import FakeExecutiveSummaryGenerator
from app.ai.models import NoProviderConfiguredError


class CountingFake:
    def __init__(self, result):
        self.result = result
        self.calls = 0
    def generate(self, signals, **kw):
        self.calls += 1
        return dict(self.result)


class NoProviderGen:
    def generate(self, signals, **kw):
        raise NoProviderConfiguredError("no provider")


def _seed(db_engine, db_org_id, *, n=5):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="ExecP", org_id=db_org_id)
        s.add(p); s.flush()
        for i in range(n):
            s.add(Mention(project_id=p.id, text=f"colazione {i}", channel="twitter",
                          sentiment=0.5, published_at=datetime(2026, 1, 7, 12, i, tzinfo=timezone.utc)))
        s.commit()
        return p.id


def test_exec_summary_ok(client, db_engine, db_org_id):
    fake = CountingFake({"headline": "H", "bullets": ["b1", "b2"]})
    app.dependency_overrides[get_executive_summary_generator] = lambda: fake
    pid = _seed(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/analytics/executive-summary")
    assert r.status_code == 200
    body = r.json()
    assert body["headline"] == "H"
    assert body["bullets"] == ["b1", "b2"]
    assert "needs_generation" in body
    assert fake.calls == 1
    app.dependency_overrides.pop(get_executive_summary_generator, None)


def test_exec_summary_cache_hit_no_rebill(client, db_engine, db_org_id):
    fake = CountingFake({"headline": "H", "bullets": ["b1"]})
    app.dependency_overrides[get_executive_summary_generator] = lambda: fake
    pid = _seed(db_engine, db_org_id)
    client.get(f"/projects/{pid}/analytics/executive-summary")
    client.get(f"/projects/{pid}/analytics/executive-summary")
    assert fake.calls == 1   # 2ª chiamata dalla cache, generator NON richiamato
    app.dependency_overrides.pop(get_executive_summary_generator, None)


def test_exec_summary_empty_is_static_no_llm(client, db_engine, db_org_id):
    fake = CountingFake({"headline": "H", "bullets": ["b1"]})
    app.dependency_overrides[get_executive_summary_generator] = lambda: fake
    pid = _seed(db_engine, db_org_id)
    # canale inesistente → zero righe → statico, generator NON chiamato
    r = client.get(f"/projects/{pid}/analytics/executive-summary", params={"channel": "nope"})
    assert r.status_code == 200
    assert r.json()["bullets"] == []
    assert fake.calls == 0
    app.dependency_overrides.pop(get_executive_summary_generator, None)


def test_exec_summary_no_provider_409(client, db_engine, db_org_id):
    app.dependency_overrides[get_executive_summary_generator] = lambda: NoProviderGen()
    pid = _seed(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/analytics/executive-summary")
    assert r.status_code == 409
    app.dependency_overrides.pop(get_executive_summary_generator, None)


def test_exec_summary_empty_coerce_502_not_cached(client, db_engine, db_org_id):
    fake = CountingFake({"headline": "", "bullets": []})
    app.dependency_overrides[get_executive_summary_generator] = lambda: fake
    pid = _seed(db_engine, db_org_id)
    r1 = client.get(f"/projects/{pid}/analytics/executive-summary")
    assert r1.status_code == 502
    r2 = client.get(f"/projects/{pid}/analytics/executive-summary")
    assert r2.status_code == 502
    assert fake.calls == 2   # non cachato → generator richiamato al retry
    app.dependency_overrides.pop(get_executive_summary_generator, None)


def test_exec_summary_unknown_brand_422(client, db_engine, db_org_id):
    app.dependency_overrides[get_executive_summary_generator] = lambda: FakeExecutiveSummaryGenerator({"headline": "H", "bullets": ["b"]})
    pid = _seed(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/analytics/executive-summary", params={"brand": "Inesistente"})
    assert r.status_code == 422
    app.dependency_overrides.pop(get_executive_summary_generator, None)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/test_executive_summary_api.py -v`
Expected: FAIL — `ImportError: cannot import name 'get_executive_summary_generator' from 'app.api.analytics'`.

- [ ] **Step 3a: Add the cache instance**

In `backend/app/metrics/graph_cache.py`, subito dopo `brand_ids = LruCache(16)` (riga 43):

```python
exec_summary = LruCache(32)
```

- [ ] **Step 3b: Add endpoint + helper in analytics.py**

In `backend/app/api/analytics.py`, aggiungere agli import in testa al file (accanto agli import `app.ai.*` esistenti, es. dopo la riga `from app.ai.peak_summary import ...`):

```python
from app.ai.executive_summary import ExecutiveSummaryGenerator, get_executive_summary_generator
from app.metrics.exec_signals import compress_signals, signals_have_data
```

Poi, subito dopo la route `analytics_indices` (~riga 542), aggiungere:

```python
def _cached_executive_summary(db, project_id, config, frm, to, channel,
                              exclude_spam, exclude_duplicates, brand, model,
                              generator, org_id) -> dict:
    key = _panel_cache_key(db, "exec-summary", project_id, config,
                           frm, to, channel, exclude_spam, exclude_duplicates, brand, model)
    cached = graph_cache.exec_summary.get(key)
    if cached is not None:
        return {**cached}
    # riuso dei pannelli GIÀ cachati (nessun ricalcolo). Il full summary (lite=False) porta
    # weekly_extremes/sentiment_extremes con tema.
    summary = _cached_summary(db, project_id, config, frm, to, channel,
                              exclude_spam, exclude_duplicates, brand, False)
    momentum = _cached_momentum(db, project_id, config, frm, to, channel,
                                exclude_spam, exclude_duplicates, brand)
    indices = _cached_indices(db, project_id, config, frm, to, channel,
                              exclude_spam, exclude_duplicates, brand)
    filters = {"from": frm, "to": to, "channel": channel, "brand": brand,
               "exclude_spam": exclude_spam, "exclude_duplicates": exclude_duplicates}
    signals = compress_signals(filters=filters, summary=summary, momentum=momentum, indices=indices)
    needs_generation = bool(momentum.get("needs_generation"))
    if not signals_have_data(signals):
        result = {"headline": "Nessun dato per i filtri selezionati.",
                  "bullets": [], "needs_generation": needs_generation}
        graph_cache.exec_summary.put(key, result)
        return {**result}
    out = generator.generate(signals, model=model, db=db, org_id=org_id)
    if not out["headline"] and not out["bullets"]:
        raise HTTPException(status_code=502,
                            detail="Generazione riepilogo non riuscita (risposta LLM non valida).")
    result = {"headline": out["headline"], "bullets": out["bullets"], "needs_generation": needs_generation}
    graph_cache.exec_summary.put(key, result)
    return {**result}


@router.get("/projects/{project_id}/analytics/executive-summary")
def analytics_executive_summary(
    project_id: int,
    frm: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    channel: str | None = Query(None),
    exclude_spam: bool = Query(True),
    exclude_duplicates: bool = Query(True),
    brand: str | None = Query(None),
    model: str | None = Query(None),
    db: Session = Depends(get_db),
    generator: ExecutiveSummaryGenerator = Depends(get_executive_summary_generator),
    ctx: AuthCtx = Depends(get_current_user),
) -> dict:
    _require_project(db, project_id, ctx)
    config = _get_or_seed_config(db, project_id).config
    try:
        return _cached_executive_summary(db, project_id, config, frm, to, channel,
                                         exclude_spam, exclude_duplicates, brand, model,
                                         generator, ctx.org_id)
    except NoProviderConfiguredError:
        raise
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=502,
                            detail="Generazione riepilogo non riuscita (LLM non disponibile o errore).")
```

Note per l'implementer: verifica che `HTTPException`, `Query`, `Depends`, `Session`, `AuthCtx`, `get_db`, `get_current_user`, `NoProviderConfiguredError`, `graph_cache`, `_panel_cache_key` siano già importati in `analytics.py` (lo sono — usati da momentum/peak-summary). `_cached_summary`/`_cached_momentum`/`_cached_indices` sono definiti PRIMA nel file (il nuovo helper va dopo `_cached_indices`).

- [ ] **Step 3c: Clear the cache at sentiment-job end**

In `backend/app/api/sentiment.py`, nel blocco clear (~righe 73-75), aggiungere l'ultima riga:

```python
        graph_cache.panels.clear()
        graph_cache.brand_ids.clear()
        graph_cache.clear()
        graph_cache.exec_summary.clear()
```

- [ ] **Step 3d: Clear the cache in the conftest `client` fixture**

In `backend/tests/conftest.py`, nel blocco clear (~righe 94-96), aggiungere:

```python
    graph_cache.clear()
    graph_cache.panels.clear()
    graph_cache.brand_ids.clear()
    graph_cache.exec_summary.clear()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd backend && python -m pytest tests/test_executive_summary_api.py -v`
Expected: PASS (6 test).

- [ ] **Step 5: Run the whole backend suite (regression)**

Run: `cd backend && python -m pytest -q`
Expected: tutta la suite verde (nessuna regressione).

- [ ] **Step 6: Commit**

```bash
git add backend/app/metrics/graph_cache.py backend/app/api/analytics.py \
        backend/app/api/sentiment.py backend/tests/conftest.py \
        backend/tests/test_executive_summary_api.py
git commit -m "feat(exec-summary): endpoint lazy /analytics/executive-summary + cache dedicata" \
  -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

### Task 4: frontend — `api.ts`, `ExecutiveSummary.tsx`, `Dashboard.tsx`, `api.test.ts`

**Files:**
- Modify: `frontend/src/api.ts` (type + `fetchExecutiveSummary`, accanto a `fetchMomentum` ~riga 737)
- Create: `frontend/src/components/dashboard/ExecutiveSummary.tsx`
- Modify: `frontend/src/components/dashboard/Dashboard.tsx` (montaggio dopo `<Filters>` nel render principale ~riga 109)
- Modify: `frontend/src/api.test.ts` (test `fetchExecutiveSummary`)

**Interfaces:**
- Consumes: endpoint `GET /projects/{id}/analytics/executive-summary` (Task 3); `apiFetch`, `qs`, `addQueryParam`, `AnalyticsFilters` (esistenti in `api.ts`); `Card` shadcn (esistente).
- Produces: `ExecutiveSummary` type + `fetchExecutiveSummary(projectId, filters, model?)`; componente `<ExecutiveSummary projectId filters />`.

- [ ] **Step 1: Write the failing test**

In `frontend/src/api.test.ts`, aggiungere in fondo (mirror del test indices ~riga 56):

```ts
import { fetchExecutiveSummary } from "./api";

test("fetchExecutiveSummary builds url with filters", async () => {
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    { ok: true, json: async () => ({ headline: "H", bullets: ["a"], needs_generation: false }) } as Response,
  );
  const out = await fetchExecutiveSummary(3, { channel: "x" });
  expect(out.headline).toBe("H");
  expect(out.bullets).toEqual(["a"]);
  expect(spy).toHaveBeenCalledWith(
    "/api/projects/3/analytics/executive-summary?channel=x",
    expect.objectContaining({ credentials: "include" }),
  );
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend && npx vitest run src/api.test.ts`
Expected: FAIL — `fetchExecutiveSummary` non esportato.

- [ ] **Step 3a: Add type + fetcher in api.ts**

In `frontend/src/api.ts`, accanto a `fetchMomentum` (~riga 733-740):

```ts
export interface ExecutiveSummary { headline: string; bullets: string[]; needs_generation: boolean }

export async function fetchExecutiveSummary(
  projectId: number, filters: AnalyticsFilters = {}, model?: string,
): Promise<ExecutiveSummary> {
  let query = qs(filters);
  if (model) query = addQueryParam(query, "model", model);
  const r = await apiFetch(`/projects/${projectId}/analytics/executive-summary${query}`);
  if (!r.ok) throw new Error(`fetchExecutiveSummary failed: ${r.status}`);
  return r.json();
}
```

- [ ] **Step 3b: Create the component**

```tsx
// frontend/src/components/dashboard/ExecutiveSummary.tsx
import { useState } from "react";
import { AnalyticsFilters, ExecutiveSummary as ExecSummary, fetchExecutiveSummary } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export function ExecutiveSummary({ projectId, filters }: { projectId: number; filters: AnalyticsFilters }) {
  const [data, setData] = useState<ExecSummary | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(false);

  function load() {
    setLoading(true); setError(false);
    fetchExecutiveSummary(projectId, filters)
      .then((d) => setData(d))
      .catch(() => setError(true))
      .finally(() => setLoading(false));
  }

  return (
    <Card>
      <CardHeader className="pb-2 flex flex-row items-center justify-between">
        <CardTitle className="text-sm font-medium">Executive summary</CardTitle>
        <button onClick={load} disabled={loading}
          className="text-xs rounded-md border border-border px-2 py-1 hover:bg-muted disabled:opacity-50">
          {loading ? "Genero…" : data ? "Rigenera" : "Genera riepilogo"}
        </button>
      </CardHeader>
      <CardContent>
        {error && <p className="text-sm text-muted-foreground">Riepilogo non disponibile.</p>}
        {!data && !error && (
          <p className="text-xs text-muted-foreground">
            Sintesi AI dei dati filtrati (momentum, picchi, indici, sentiment, canali).
          </p>
        )}
        {data && (
          <div className="space-y-3">
            <p className="text-base font-semibold leading-snug">{data.headline}</p>
            <ul className="space-y-1">
              {data.bullets.map((b, i) => (
                <li key={i} className="flex gap-2 text-sm text-muted-foreground">
                  <span className="text-primary">•</span><span>{b}</span>
                </li>
              ))}
            </ul>
            {data.needs_generation && (
              <p className="text-xs text-muted-foreground">
                Genera la tassonomia (tab Temi) per un riepilogo più ricco.
              </p>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
```

- [ ] **Step 3c: Mount in Dashboard.tsx**

In `frontend/src/components/dashboard/Dashboard.tsx`:

1. Aggiungere l'import accanto agli altri import di `./` (es. dopo `import { WhatsChanging } from "./WhatsChanging";`):
```tsx
import { ExecutiveSummary } from "./ExecutiveSummary";
```

2. Nel render principale (il `return (` ~riga 107), subito dopo `<Filters ... />` (~riga 109) e PRIMA della grid KPI, inserire:
```tsx
      <ExecutiveSummary projectId={projectId} filters={filters} />
```

(Posizione = primo blocco dopo i filtri → "in cima alla Dashboard, sopra gli indici".)

- [ ] **Step 4: Run the frontend test + build**

Run: `cd frontend && npx vitest run src/api.test.ts && npm run build`
Expected: test PASS + build senza errori TS (verifica che l'import di `ExecutiveSummary` in Dashboard non abbia typo e che il componente compili).

- [ ] **Step 5: Commit**

```bash
git add frontend/src/api.ts frontend/src/api.test.ts \
        frontend/src/components/dashboard/ExecutiveSummary.tsx \
        frontend/src/components/dashboard/Dashboard.tsx
git commit -m "feat(exec-summary): card lazy in cima alla Dashboard + fetchExecutiveSummary" \
  -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Verifica finale (dopo tutti i task)

- [ ] **Suite backend intera su SQLite:** `cd backend && python -m pytest -q` → verde.
- [ ] **Smoke Postgres** (container throwaway `ri-citest-db` :5544, MAI il DB reale): `TEST_DATABASE_URL=postgresql+psycopg://postgres:pg@127.0.0.1:5544/citest python -m pytest tests/test_executive_summary_api.py tests/test_exec_signals.py -q` → verde (i `_cached_*` toccano PG).
- [ ] **Frontend:** `cd frontend && npx vitest run && npm run build` → verde.
- [ ] **Smoke live** (proj 50, 77k, dopo rebuild container backend+frontend): apri Dashboard → click "Genera riepilogo" → headline+bullet coerenti coi numeri a schermo; 2° click stessi filtri → risposta ~istantanea (cache); toggle brand ADM → riepilogo brand-scoped; org Internal solo-openrouter → nessun 409 (default org-aware). Nota tempo di risposta 1ª generazione (dominato dalla singola call LLM; i pannelli sono cachati/warm).

## Self-Review (svolto in fase di scrittura)

1. **Spec coverage:** compress_signals+signals_have_data → Task 1; generator/prompt/coerce → Task 2; endpoint/cache/409/422/502/empty-static/clear → Task 3; frontend card+api+mount → Task 4. Tutte le sezioni dello spec hanno un task.
2. **Placeholder scan:** nessun TBD/TODO; ogni step ha codice reale + comandi + output atteso.
3. **Type consistency:** `compress_signals(*, filters, summary, momentum, indices)` e la shape digest sono identiche in Task 1 (produce), Task 3 (consuma); `generate(signals, *, model, db, org_id) -> {headline,bullets}` identica in Task 2/3; `get_executive_summary_generator` importato in analytics (Task 3) come nel test (Task 3 test) e nel pattern peak-summary; `fetchExecutiveSummary(projectId, filters, model?)` identica in Task 4 api/test/component; `graph_cache.exec_summary` = `LruCache(32)` creato in Task 3a e usato in 3b/3c/3d.
4. **Perf refinements applicati:** nessuna chiamata a `_cached_themes`/entity/interaction-peak; segnale-tema da movers + extremes; summary chiamato con `lite=False` (serve extremes con tema).
