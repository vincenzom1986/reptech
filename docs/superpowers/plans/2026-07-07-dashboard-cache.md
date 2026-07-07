# Dashboard cache — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Le visite successive alla Dashboard costano ~0,3s (cache LRU dell'output di 10 endpoint, invalidata da import/temi/config) e il filtro brand paga lo scan una volta per brand, non 4× a paint.

**Architecture:** `graph_cache.py` diventa una classe `LruCache` con TRE istanze (`graph` retro-compat per la rete dei temi, `panels` per i 10 endpoint, `brand_ids` per le liste id). In `analytics.py` un helper `_panel_cache_key` produce la chiave (endpoint + filtri + extra + `data_ver` + `tax_ver` + `config_hash`); ogni endpoint fa get→hit `{**cached}` / miss→calcolo invariato+put. `_resolve_brand_ids` consulta `brand_ids` prima dello scan.

**Tech Stack:** stdlib (OrderedDict/Lock/hashlib/json). Nessuna dipendenza, migrazione o modifica frontend.

## Global Constraints
- Retro-compat TOTALE del modulo `graph_cache`: le funzioni `get/put/clear` E l'attributo `_MAXSIZE` restano a livello modulo (i test esistenti li referenziano e devono passare INVARIATI); il call-site theme-network NON cambia.
- Guardie PRIMA della cache: `_require_project` sempre; validazioni formato (week_start/polarity) prima della chiave; il 422 brand-sconosciuto emerge sul MISS (un brand rimosso dalla config cambia `config_hash` → mai servito da una chiave stantia).
- Cache-hit ritorna COPIA shallow `{**cached}`; il valore cacheato non va mai mutato.
- `peak-summary` (LLM) e `theme-network` (già cacheato) NON toccati.
- **Anti-inquinamento test**: il fixture `client` in conftest.py pulisce `graph_cache.graph/panels/brand_ids` a inizio test (i DB in-memory freschi riusano gli stessi project id → una cache process-global servirebbe payload di un test all'altro).
- **SMOKE POSTGRES OBBLIGATORIO** in Task 2 (:5544, `postgresql+psycopg://` v3, `pg_isready` in loop).
- Commit con due `-m`. Trailer ESATTO: `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

## File Structure
- `backend/app/metrics/graph_cache.py` — classe + 3 istanze + wrapper retro-compat.
- `backend/tests/test_graph_cache.py` — esistenti INVARIATI + append test istanze.
- `backend/app/api/analytics.py` — `_panel_cache_key`, wrap dei 10 endpoint, cache in `_resolve_brand_ids`.
- `backend/tests/conftest.py` — clear delle 3 cache nel fixture `client`.
- `backend/tests/test_panel_cache.py` — nuovo (test cache endpoint + brand-ids).

---

### Task 1: `LruCache` + 3 istanze (retro-compat)

**Files:**
- Modify: `backend/app/metrics/graph_cache.py` (intero file, 35 righe)
- Test: `backend/tests/test_graph_cache.py` (append SOLO)

**Interfaces:**
- Consumes: niente.
- Produces: `class LruCache(maxsize)` con `.get(key: tuple) -> dict | None`, `.put(key: tuple, value: dict) -> None`, `.clear() -> None`; istanze `graph` (32), `panels` (64), `brand_ids` (16); wrapper modulo `get/put/clear` che delegano a `graph`; `_MAXSIZE = 32` preservato a livello modulo.

- [ ] **Step 1: Riscrivi il modulo**

Sostituisci il contenuto di `backend/app/metrics/graph_cache.py` con:

```python
"""Cache LRU in-memory (per-processo) per risultati analitici costosi.

Zero rischio parity: memorizza l'output esatto; la chiave include versioni di
dati/tassonomia/config così ingest, rigenerazione temi o modifiche config la
invalidano naturalmente. Tre istanze: `graph` (rete dei temi, API modulo
retro-compat), `panels` (pannelli dashboard), `brand_ids` (liste id brand).
"""
from __future__ import annotations

from collections import OrderedDict
from threading import Lock


class LruCache:
    def __init__(self, maxsize: int) -> None:
        self._cache: "OrderedDict[tuple, dict]" = OrderedDict()
        self._lock = Lock()
        self._maxsize = maxsize

    def get(self, key: tuple) -> dict | None:
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
                return self._cache[key]
        return None

    def put(self, key: tuple, value: dict) -> None:
        with self._lock:
            self._cache[key] = value
            self._cache.move_to_end(key)
            while len(self._cache) > self._maxsize:
                self._cache.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._cache.clear()


_MAXSIZE = 32  # preservato: i test esistenti lo referenziano

graph = LruCache(_MAXSIZE)
panels = LruCache(64)
brand_ids = LruCache(16)


# API modulo storica (rete dei temi): delega all'istanza `graph`.
def get(key: tuple) -> dict | None:
    return graph.get(key)


def put(key: tuple, value: dict) -> None:
    graph.put(key, value)


def clear() -> None:
    graph.clear()
```

- [ ] **Step 2: Run existing tests unchanged**

Run: `cd backend && .venv/bin/python -m pytest tests/test_graph_cache.py -o addopts="" -q`
Expected: PASS (5 test esistenti, NESSUNA modifica a quel file finora) — retro-compat provata.

- [ ] **Step 3: Append instance tests**

Appendi a `backend/tests/test_graph_cache.py`:

```python
def test_instances_are_isolated():
    graph_cache.panels.clear()
    graph_cache.brand_ids.clear()
    graph_cache.clear()
    graph_cache.panels.put(("k",), {"v": "panel"})
    graph_cache.brand_ids.put(("k",), {"v": "brand"})
    assert graph_cache.get(("k",)) is None            # istanza graph non contaminata
    assert graph_cache.panels.get(("k",)) == {"v": "panel"}
    assert graph_cache.brand_ids.get(("k",)) == {"v": "brand"}


def test_instance_eviction_respects_own_maxsize():
    graph_cache.brand_ids.clear()
    for i in range(16 + 3):
        graph_cache.brand_ids.put((i,), {"v": i})
    assert graph_cache.brand_ids.get((0,)) is None
    assert graph_cache.brand_ids.get((18,)) == {"v": 18}


def test_instance_get_protects_from_eviction():
    graph_cache.panels.clear()
    for i in range(64):
        graph_cache.panels.put((i,), {"v": i})
    graph_cache.panels.get((0,))
    graph_cache.panels.put(("new",), {"v": "new"})
    assert graph_cache.panels.get((0,)) == {"v": 0}
    assert graph_cache.panels.get((1,)) is None
```

- [ ] **Step 4: Run + full suite**

Run: `cd backend && .venv/bin/python -m pytest tests/test_graph_cache.py -o addopts="" -q` → PASS (8).
Poi `.venv/bin/python -m pytest -o addopts="" -q` → PASS (475 = 472 + 3; nessuna regressione: theme-network usa i wrapper).

- [ ] **Step 5: Commit**

```bash
git add backend/app/metrics/graph_cache.py backend/tests/test_graph_cache.py
git commit -m 'refactor(cache): LruCache a istanze (graph retro-compat, panels, brand_ids)' -m 'Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>'
```

---

### Task 2: chiave pannelli + wrap 10 endpoint + cache brand-ids

**Files:**
- Modify: `backend/app/api/analytics.py` (helper + 10 endpoint + `_resolve_brand_ids` :53-68)
- Modify: `backend/tests/conftest.py` (clear cache nel fixture `client`)
- Test: `backend/tests/test_panel_cache.py` (nuovo)

**Interfaces:**
- Consumes: `graph_cache.panels` / `graph_cache.brand_ids` (`LruCache`, Task 1); `_get_or_seed_config(db, project_id) -> IndexConfig` (riga :43); pattern versioni dal blocco theme-network (:312-313: `tax_ver = db.query(func.max(ProjectThemes.id))…`, `data_ver = db.query(func.count(Mention.id))…` — `func`/`ProjectThemes`/`Mention` GIÀ importati).
- Produces: `_panel_cache_key(db, endpoint: str, project_id: int, config: dict, *extra) -> tuple`; i 10 endpoint cache-wrapped; `_resolve_brand_ids` con cache.

- [ ] **Step 1: conftest — anti-inquinamento**

In `backend/tests/conftest.py`, nel fixture `client`, PRIMA dello yield (accanto agli override), aggiungi:
```python
    from app.metrics import graph_cache
    graph_cache.clear()
    graph_cache.panels.clear()
    graph_cache.brand_ids.clear()
```
(I DB in-memory freschi riusano gli stessi project id: senza clear, la cache process-global servirebbe il payload di un test all'altro.)

- [ ] **Step 2: Write the failing tests**

Crea `backend/tests/test_panel_cache.py`:

```python
from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

import app.api.analytics as analytics_mod
from app.models import Mention, Project


def _seed(db_engine, org_id, n=3):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="CacheProj", org_id=org_id)
        s.add(p)
        s.flush()
        for i in range(n):
            s.add(Mention(project_id=p.id, text=f"post numero {i} su adm", author_handle=f"@u{i}",
                          url=f"http://x/{i}", sentiment=0.5, channel="tw", reach=10,
                          published_at=datetime(2026, 1, 10 + i, tzinfo=timezone.utc)))
        s.commit()
        return p.id


def _add_mention(db_engine, pid):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        s.add(Mention(project_id=pid, text="nuovo post", author_handle="@new",
                      url="http://x/new", sentiment=0.1, channel="tw",
                      published_at=datetime(2026, 1, 20, tzinfo=timezone.utc)))
        s.commit()


def _counting(monkeypatch, name):
    real = getattr(analytics_mod, name)
    calls = {"n": 0}

    def wrapper(*args, **kwargs):
        calls["n"] += 1
        return real(*args, **kwargs)

    monkeypatch.setattr(analytics_mod, name, wrapper)
    return calls


def test_summary_second_call_is_cached_and_identical(client, db_engine, db_org_id, monkeypatch):
    pid = _seed(db_engine, db_org_id)
    calls = _counting(monkeypatch, "sql_summary")
    b1 = client.get(f"/projects/{pid}/analytics/summary").json()
    b2 = client.get(f"/projects/{pid}/analytics/summary").json()
    assert b1 == b2
    assert calls["n"] == 1


def test_summary_lite_and_full_have_distinct_cache_keys(client, db_engine, db_org_id, monkeypatch):
    pid = _seed(db_engine, db_org_id)
    calls = _counting(monkeypatch, "sql_summary")
    client.get(f"/projects/{pid}/analytics/summary?lite=true")
    client.get(f"/projects/{pid}/analytics/summary")
    client.get(f"/projects/{pid}/analytics/summary?lite=true")
    client.get(f"/projects/{pid}/analytics/summary")
    assert calls["n"] == 2  # una per variante, poi cache


def test_overview_and_indices_cached(client, db_engine, db_org_id, monkeypatch):
    pid = _seed(db_engine, db_org_id)
    c_over = _counting(monkeypatch, "sql_overview")
    c_idx = _counting(monkeypatch, "sql_indices")
    for _ in range(2):
        client.get(f"/projects/{pid}/analytics/overview")
        client.get(f"/projects/{pid}/analytics/indices")
    assert c_over["n"] == 1 and c_idx["n"] == 1


def test_new_mention_invalidates(client, db_engine, db_org_id, monkeypatch):
    pid = _seed(db_engine, db_org_id)
    calls = _counting(monkeypatch, "sql_summary")
    client.get(f"/projects/{pid}/analytics/summary")
    _add_mention(db_engine, pid)
    client.get(f"/projects/{pid}/analytics/summary")
    assert calls["n"] == 2  # data_ver cambiato -> ricalcolo


def test_config_change_invalidates(client, db_engine, db_org_id, monkeypatch):
    pid = _seed(db_engine, db_org_id)
    calls = _counting(monkeypatch, "sql_summary")
    client.get(f"/projects/{pid}/analytics/summary")
    cfg = client.get(f"/projects/{pid}/index-config").json()["config"]
    cfg["peak_sensitivity"] = 3.0
    assert client.put(f"/projects/{pid}/index-config", json={"config": cfg}).status_code == 200
    client.get(f"/projects/{pid}/analytics/summary")
    assert calls["n"] == 2  # config_hash cambiato -> ricalcolo


def test_sentiment_peak_key_includes_params(client, db_engine, db_org_id, monkeypatch):
    pid = _seed(db_engine, db_org_id)
    calls = _counting(monkeypatch, "sentiment_peak_context")
    wk = "2026-01-05"
    for _ in range(2):
        client.get(f"/projects/{pid}/analytics/sentiment-peak?week_start={wk}&polarity=negative")
    client.get(f"/projects/{pid}/analytics/sentiment-peak?week_start={wk}&polarity=positive")
    assert calls["n"] == 2  # stessa combinazione cacheata; polarity diversa = chiave diversa
    # validazione formato resta PRIMA della cache
    assert client.get(f"/projects/{pid}/analytics/sentiment-peak?week_start=boh&polarity=negative").status_code == 422


def test_brand_ids_scan_runs_once(client, db_engine, db_org_id, monkeypatch):
    pid = _seed(db_engine, db_org_id)
    cfg = client.get(f"/projects/{pid}/index-config").json()["config"]
    cfg["tracked_brands"] = [{"name": "ADM", "keywords": ["adm"]}]
    assert client.put(f"/projects/{pid}/index-config", json={"config": cfg}).status_code == 200
    calls = _counting(monkeypatch, "assign_themes")
    client.get(f"/projects/{pid}/analytics/overview?brand=ADM")
    client.get(f"/projects/{pid}/analytics/wordcloud?brand=ADM")
    client.get(f"/projects/{pid}/analytics/entities?brand=ADM")
    assert calls["n"] == 1  # un solo scan per brand/data_ver, condiviso tra endpoint
    assert client.get(f"/projects/{pid}/analytics/overview?brand=Ignoto").status_code == 422


def test_cross_org_404_unchanged(client, db_engine, db_org_id):
    from app.models import Organization
    S = sessionmaker(bind=db_engine)
    with S() as s:
        other = Organization(name="AltraOrg")
        s.add(other)
        s.flush()
        p = Project(name="Altrui", org_id=other.id)
        s.add(p)
        s.flush()
        opid = p.id
        s.commit()
    assert client.get(f"/projects/{opid}/analytics/summary").status_code == 404
```

Run: `cd backend && .venv/bin/python -m pytest tests/test_panel_cache.py -o addopts="" -q`
Expected: FAIL — i contatori valgono 2 dove atteso 1 (nessuna cache ancora); il test cross-org e i 422 passano già.

- [ ] **Step 3: `_panel_cache_key` + cache in `_resolve_brand_ids`**

In `backend/app/api/analytics.py` (import: aggiungi `hashlib` e `json` se assenti; `func`/`ProjectThemes`/`Mention`/`graph_cache` già importati):

```python
def _panel_cache_key(db: Session, endpoint: str, project_id: int, config: dict | None, *extra) -> tuple:
    """Chiave cache pannello: filtri espliciti + versioni implicite.

    data_ver (count mention) invalida sugli import; tax_ver (max ProjectThemes.id)
    sulla rigenerazione temi; config_hash su ogni modifica di index-config
    (pesi, soglie, brand tracciati). Stesso schema del theme-network."""
    data_ver = db.query(func.count(Mention.id)).filter(Mention.project_id == project_id).scalar()
    tax_ver = db.query(func.max(ProjectThemes.id)).filter(ProjectThemes.project_id == project_id).scalar() or 0
    config_hash = hashlib.sha1(
        json.dumps(config or {}, sort_keys=True, default=str).encode()
    ).hexdigest()[:12]
    return (endpoint, project_id, *extra, data_ver, tax_ver, config_hash)
```

In `_resolve_brand_ids` (:53-68), DOPO il lookup `entry`/422 e PRIMA dello scan:
```python
    data_ver = db.query(func.count(Mention.id)).filter(Mention.project_id == project_id).scalar()
    bkey = (project_id, brand.strip().lower(), data_ver, tuple(entry["keywords"]))
    hit = graph_cache.brand_ids.get(bkey)
    if hit is not None:
        return list(hit["ids"])
```
e in coda, prima del `return`:
```python
    result = [r["id"] for r in by_brand.get("b0", [])]
    graph_cache.brand_ids.put(bkey, {"ids": result})
    return result
```

- [ ] **Step 4: wrap dei 10 endpoint**

Pattern (mostrato per intero su `analytics_summary`; la config va calcolata PRIMA della chiave):
```python
    _require_project(db, project_id, ctx)
    config = _get_or_seed_config(db, project_id).config
    key = _panel_cache_key(db, "summary", project_id, config,
                           frm, to, channel, exclude_spam, exclude_duplicates, brand, lite)
    cached = graph_cache.panels.get(key)
    if cached is not None:
        return {**cached}
    ids = _resolve_brand_ids(db, project_id, brand)
    result = sql_summary(db, project_id, frm, to, channel, config,
                         exclude_spam=exclude_spam, exclude_duplicates=exclude_duplicates,
                         ids=ids, include_audience=not lite, include_theme_context=not lite)
    graph_cache.panels.put(key, result)
    return {**result}
```
Applica lo STESSO pattern (config per il hash via `_get_or_seed_config(db, project_id).config` dove non già caricata; `cached`/`put` attorno al calcolo esistente INVARIATO) con questi nomi/extra ESATTI:

| endpoint (1° arg chiave) | extra dopo `config` | note |
|---|---|---|
| `"summary"` | `frm, to, channel, exclude_spam, exclude_duplicates, brand, lite` | mostrato sopra |
| `"overview"` | `frm, to, channel, exclude_spam, exclude_duplicates, brand` | corpo attuale :195-211 |
| `"audience"` | `frm, to, channel, exclude_spam, exclude_duplicates, brand` | config già caricata nel corpo |
| `"indices"` | `frm, to, channel, exclude_spam, exclude_duplicates, brand` | config già caricata |
| `"wordcloud"` | `frm, to, channel, exclude_spam, exclude_duplicates, brand` | il valore cacheato è `{"terms": ...}` (l'intero return) |
| `"entities"` | `frm, to, channel, exclude_spam, exclude_duplicates, brand` | |
| `"momentum"` | `frm, to, channel, exclude_spam, exclude_duplicates, brand` | si cachea il dict di RITORNO (entrambi i rami, incl. `needs_generation`); tax_ver in chiave copre la generazione temi |
| `"interaction-peak"` | `frm, to, channel, exclude_spam, exclude_duplicates, brand, week_start` | la validazione `date.fromisoformat` resta PRIMA della chiave |
| `"sentiment-peak"` | `frm, to, channel, exclude_spam, exclude_duplicates, brand, week_start, polarity` | validazioni formato PRIMA |
| `"brand-comparison"` | `frm, to, channel, exclude_spam, exclude_duplicates` | niente param brand; il check `tracked` vuoti→422 resta PRIMA della chiave (config_hash copre i cambi brand) |

NON toccare: `analytics_theme_network` (:293-322, ha già la sua cache) e `peak_summary` (:375, LLM).

- [ ] **Step 5: Run tests + full suite**

Run: `cd backend && .venv/bin/python -m pytest tests/test_panel_cache.py -o addopts="" -q` → PASS (9).
Poi `.venv/bin/python -m pytest -o addopts="" -q` → PASS (~484; gli analytics test esistenti restano verdi grazie al clear in conftest).

- [ ] **Step 6: SMOKE POSTGRES (obbligatorio)**

```bash
docker rm -f ri-citest-db 2>/dev/null; docker run -d --name ri-citest-db -e POSTGRES_PASSWORD=pg -e POSTGRES_DB=citest -p 5544:5432 postgres:16
for i in $(seq 1 20); do docker exec ri-citest-db pg_isready -U postgres >/dev/null 2>&1 && break; sleep 1; done
cd backend && TEST_DATABASE_URL="postgresql+psycopg://postgres:pg@localhost:5544/citest" .venv/bin/python -m pytest tests/test_panel_cache.py tests/test_graph_cache.py tests/test_analytics_summary_api.py tests/test_tracked_brands.py -o addopts="" -q
docker rm -f ri-citest-db
```
Expected: PASS su Postgres reale.

- [ ] **Step 7: Commit**

```bash
git add backend/app/api/analytics.py backend/tests/conftest.py backend/tests/test_panel_cache.py
git commit -m 'perf(analytics): cache LRU output dei 10 pannelli dashboard + cache brand-ids' -m 'Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>'
```

---

## Self-Review (controller)

**Spec coverage:** §1 classe+3 istanze retro-compat (incl. `_MAXSIZE` modulo, scoperto dai test esistenti) → T1 ✓; §2 chiave (endpoint+filtri+extra+data/tax/config-ver) e pattern hit/miss → T2 Step 3-4 (tabella con extra ESATTI per tutti e 10, `lite` nella chiave del summary) ✓; §3 brand-ids cache (chiave con keywords tuple, 422 prima, `{"ids": ...}`) → T2 Step 3 + test scan-once su 3 endpoint ✓; guardie prima della cache (404/422/format) → pattern + test ✓; esclusi theme-network/peak-summary → dichiarato in Step 4 ✓; testing (identità full-body, lite-vs-full, invalidazioni insert/config, chiavi per parametro, PG smoke) → T2 Step 2/6 ✓; misura live Test01 → finishing ✓. AGGIUNTA oltre spec (necessaria, scoperta dal fact-check): clear delle cache nel fixture `client` (inquinamento cross-test con DB freschi e pid riusati).

**Placeholder scan:** la tabella di Step 4 accompagna un pattern COMPLETO mostrato due volte (summary nel testo, brand-ids con codice); gli extra sono enumerati esatti per ogni endpoint — nessun TBD.

**Type consistency:** `_panel_cache_key(db, endpoint, project_id, config, *extra) -> tuple` identica tra definizione e 10 call-site; `LruCache.get/put/clear` fra T1 e T2 (`graph_cache.panels`, `graph_cache.brand_ids`); monkeypatch su `app.api.analytics.<nome>` (import diretti verificati: sql_summary/sql_overview/sql_indices/sentiment_peak_context/assign_themes tutti importati per nome in analytics.py).
