# Brand tracciati per progetto — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Configuri i brand del progetto (nome + keyword) in Impostazioni; chips "Tutti | ADM | …" nei filtri Dashboard ricalcolano TUTTI i pannelli sul subset del brand; nuovo pannello lazy "Confronto brand tracciati" (deterministico, no LLM).

**Architecture:** Il brand si risolve UNA volta per request in `list[int]` di mention id (`_resolve_brand_ids`, match via `assign_themes` — stesso motore dei temi) e viaggia come condizione `Mention.id.in_(ids)` nei due chokepoint esistenti: `_summary_where` (SQL: summary, indici, peak-*) e `_fetch_rows` (puro: wordcloud, entità, momentum). Percorso senza brand INVARIATO. Config in `index-config` (nessuna migrazione).

**Tech Stack:** FastAPI + SQLAlchemy (backend), React + TS (frontend). Nessuna dipendenza nuova.

## Global Constraints
- NO migrazione, NO dipendenza, NO LLM nel nuovo endpoint confronto. Percorso senza `brand` byte-identico a oggi.
- Match = motore ESISTENTE `assign_themes` (lookaround `(?<!\w)kw(?!\w)`, IGNORECASE|UNICODE, re.escape — themes.py:46-49). NON scrivere un matcher nuovo, NON toccare la semantica di assign_themes.
- Validazione `tracked_brands`: assente→ok; lista cap **10**; ogni voce `{name: str non vuota, unica case-insensitive; keywords: lista 1-20 str non vuote}`; violazioni→422.
- Brand sconosciuto nel query param → **422 "Brand non configurato"**. Brand senza match → `in_([])` → pannelli vuoti (non errore).
- Endpoint confronto senza brand tracciati → **422 "Nessun brand tracciato: configurali in Impostazioni indici"**.
- Frontend: NIENTE component-test (no jsdom) → vitest api/puri + `npm run build`. Chips visibili SOLO se `tracked_brands` non vuoto.
- **SMOKE POSTGRES OBBLIGATORIO** in Task 2 (nuova condizione `in_` dentro query GROUP BY esistenti): container throwaway :5544, driver `postgresql+psycopg://` (v3), readiness `pg_isready` in loop (NO sleep fisso).
- Commit con due `-m` (subject + trailer), MAI printf con `\"`. Trailer ESATTO: `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

## File Structure
- `backend/app/metrics/brands.py` — `_as_entries` + `brand_comparison` esteso a dict.
- `backend/app/metrics/indices.py:7` — `DEFAULT_INDEX_CONFIG` += `"tracked_brands": []`.
- `backend/app/api/analytics.py` — validazione `tracked_brands` in `_validate_config` (:51); `_resolve_brand_ids`; param `brand` su 8 endpoint; `ids` in `_fetch_rows` (:107); nuovo endpoint `analytics_brand_comparison`.
- `backend/app/metrics/sql_summary.py` — `ids` in `_summary_where` (:24) e forward in `sql_summary` (:556), `peak_context` (:347), `interaction_peak_context`, `sentiment_peak_context`.
- `backend/app/metrics/sql_indices.py` — `ids` in `sql_indices` (:140).
- `backend/tests/test_tracked_brands.py` — nuovo (validazione, resolve, endpoint, parità no-brand).
- Frontend: `api.ts` (tipi+qs+fetch), `components/dashboard/Filters.tsx` (chips), `Dashboard.tsx` (fetch brand names + mount pannello), `components/BrandComparisonTable.tsx` (estratto da AskPanel), `components/ask/AskPanel.tsx` (riusa la table), `components/dashboard/TrackedBrands.tsx` (pannello lazy), `IndexSettings.tsx` (sezione editor), `api.test.ts`.

---

### Task 1: Backend core — `_as_entries` + validazione config + `brand_comparison` esteso

**Files:**
- Modify: `backend/app/metrics/brands.py` (funzione `brand_comparison` a riga 35: oggi costruisce `entries = [{"id": f"brand{i}", "name": b, "keywords": [b]} …]` e chiama `assign_themes(rows, entries)` a riga 42)
- Modify: `backend/app/metrics/indices.py:7` (`DEFAULT_INDEX_CONFIG`)
- Modify: `backend/app/api/analytics.py:51` (`_validate_config`)
- Test: `backend/tests/test_tracked_brands.py` (nuovo)

**Interfaces:**
- Consumes: `assign_themes(rows, taxonomy) -> tuple[dict, …]` (esistente, themes.py); `_validate_config(config) -> None` che alza `HTTPException(422, …)` (pattern `influencer_weights` a analytics.py:73-83).
- Produces: `_as_entries(brands: list) -> list[dict]` (brands.py); `brand_comparison(rows, brands)` che accetta `list[str] | list[dict{name,keywords}]`; `_validate_config` che valida `tracked_brands`; `DEFAULT_INDEX_CONFIG["tracked_brands"] == []`.

- [ ] **Step 1: Write the failing tests**

Crea `backend/tests/test_tracked_brands.py`:

```python
from app.metrics.brands import _as_entries, brand_comparison


def _row(text, sent=0.5):
    return {"text": text, "sentiment": sent, "reach": 0}


# ---------------------------------------------------------------------------
# _as_entries
# ---------------------------------------------------------------------------

def test_as_entries_normalizes_strings_and_dicts():
    entries = _as_entries(["Eni", {"name": "ADM", "keywords": ["adm", "agenzia dogane"]}])
    assert entries[0] == {"id": "brand0", "name": "Eni", "keywords": ["Eni"]}
    assert entries[1] == {"id": "brand1", "name": "ADM", "keywords": ["adm", "agenzia dogane"]}


# ---------------------------------------------------------------------------
# brand_comparison con keywords (e retro-compat nomi-soli)
# ---------------------------------------------------------------------------

def test_brand_comparison_matches_on_keywords_not_only_name():
    rows = [
        _row("l'agenzia dogane ha pubblicato il bando"),   # matcha ADM via alias
        _row("post su ADM e controlli", -0.9),              # matcha ADM via acronimo
        _row("admin di sistema"),                            # NON matcha (parola intera)
        _row("nulla a che vedere"),
        _row("Eni presenta i risultati"),                    # matcha Eni
    ]
    out = brand_comparison(rows, [
        {"name": "ADM", "keywords": ["adm", "agenzia dogane"]},
        {"name": "Eni", "keywords": ["eni"]},
    ])
    by_name = {b["brand"]: b for b in out}
    assert by_name["ADM"]["volume"] == 2
    assert by_name["Eni"]["volume"] == 1
    # SoV normalizzata sui volumi dei brand: 2/3 e 1/3
    assert by_name["ADM"]["share_of_voice"] > by_name["Eni"]["share_of_voice"]


def test_brand_comparison_string_input_backwards_compatible():
    rows = [_row("Eni annuncia"), _row("plenitude cresce")]
    out = brand_comparison(rows, ["Eni", "Plenitude"])
    by_name = {b["brand"]: b for b in out}
    assert by_name["Eni"]["volume"] == 1
    assert by_name["Plenitude"]["volume"] == 1
```

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_tracked_brands.py -o addopts="" -q`
Expected: FAIL/collection error — `ImportError: cannot import name '_as_entries'`.

- [ ] **Step 3: Implement `_as_entries` + estendi `brand_comparison`**

In `backend/app/metrics/brands.py`, PRIMA di `brand_comparison` aggiungi:

```python
def _as_entries(brands: list) -> list[dict]:
    """Normalizza l'input in entries per assign_themes: un nome semplice diventa
    un brand con quella sola keyword; un dict {name, keywords} passa com'e'."""
    entries: list[dict] = []
    for i, b in enumerate(brands):
        if isinstance(b, dict):
            entries.append({"id": f"brand{i}", "name": b["name"], "keywords": list(b["keywords"])})
        else:
            entries.append({"id": f"brand{i}", "name": b, "keywords": [b]})
    return entries
```

In `brand_comparison`: sostituisci la costruzione inline delle entries (riga ~40) con `entries = _as_entries(brands)`, e nel corpo usa SEMPRE `e["name"]` dell'entry (non la stringa `b`) per nome visualizzato e per `_drivers_and_examples`. Leggi il corpo attuale (35-70) e adatta i riferimenti — la shape di ritorno NON cambia (`{"brand": name, "volume", "share_of_voice", "sentiment", "drivers", "examples"}`).

- [ ] **Step 4: Run to verify they pass**

Run: `cd backend && .venv/bin/python -m pytest tests/test_tracked_brands.py -o addopts="" -q`
Expected: PASS (3 test). Poi verifica il call-site retro-compat: `.venv/bin/python -m pytest tests/ -k "ask" -o addopts="" -q` → PASS (ask.py:126 passa ancora `list[str]`).

- [ ] **Step 5: `DEFAULT_INDEX_CONFIG` + validazione**

(a) In `backend/app/metrics/indices.py:7` aggiungi la chiave in coda al dict:
```python
    "tracked_brands": [],
```

(b) In `backend/app/api/analytics.py`, dentro `_validate_config` (dopo il blocco `influencer_weights`, ~riga 83), aggiungi:

```python
    tb = config.get("tracked_brands")
    if tb is not None:
        if not isinstance(tb, list) or len(tb) > 10:
            raise HTTPException(status_code=422, detail="tracked_brands deve essere una lista di massimo 10 brand")
        seen: set[str] = set()
        for b in tb:
            if not isinstance(b, dict):
                raise HTTPException(status_code=422, detail="ogni brand deve essere un oggetto {name, keywords}")
            name, kws = b.get("name"), b.get("keywords")
            if not isinstance(name, str) or not name.strip():
                raise HTTPException(status_code=422, detail="ogni brand deve avere un nome non vuoto")
            if name.strip().lower() in seen:
                raise HTTPException(status_code=422, detail=f"brand duplicato: {name}")
            seen.add(name.strip().lower())
            if (not isinstance(kws, list) or not kws or len(kws) > 20
                    or any(not isinstance(k, str) or not k.strip() for k in kws)):
                raise HTTPException(status_code=422, detail=f"brand {name}: keywords deve essere una lista di 1-20 stringhe non vuote")
```

- [ ] **Step 6: Test di validazione (append a test_tracked_brands.py)**

I test endpoint usano il fixture `client` di conftest (role owner). Segui il pattern dei test esistenti che seedano un progetto via API (`client.post("/projects", json={"name": …})` come in test_ingest_preview_api.py):

```python
def _mk_project(client, name="BrandCfg"):
    return client.post("/projects", json={"name": name}).json()["id"]


def test_config_tracked_brands_accept_and_reject(client):
    pid = _mk_project(client)
    cfg = client.get(f"/projects/{pid}/index-config").json()["config"]
    ok = {**cfg, "tracked_brands": [{"name": "ADM", "keywords": ["adm", "agenzia dogane"]}]}
    assert client.put(f"/projects/{pid}/index-config", json={"config": ok}).status_code == 200
    # nome vuoto
    bad = {**cfg, "tracked_brands": [{"name": " ", "keywords": ["x"]}]}
    assert client.put(f"/projects/{pid}/index-config", json={"config": bad}).status_code == 422
    # keywords vuote
    bad = {**cfg, "tracked_brands": [{"name": "X", "keywords": []}]}
    assert client.put(f"/projects/{pid}/index-config", json={"config": bad}).status_code == 422
    # duplicato case-insensitive
    bad = {**cfg, "tracked_brands": [{"name": "ADM", "keywords": ["a"]}, {"name": "adm", "keywords": ["b"]}]}
    assert client.put(f"/projects/{pid}/index-config", json={"config": bad}).status_code == 422
    # cap 10
    bad = {**cfg, "tracked_brands": [{"name": f"B{i}", "keywords": ["k"]} for i in range(11)]}
    assert client.put(f"/projects/{pid}/index-config", json={"config": bad}).status_code == 422
    # assente -> ok (retro-compat)
    no_tb = {k: v for k, v in cfg.items() if k != "tracked_brands"}
    assert client.put(f"/projects/{pid}/index-config", json={"config": no_tb}).status_code == 200
```

- [ ] **Step 7: Run tests + full suite**

Run: `cd backend && .venv/bin/python -m pytest tests/test_tracked_brands.py -o addopts="" -q` → PASS.
Poi: `.venv/bin/python -m pytest -o addopts="" -q` → PASS (432+, nessuna regressione — in particolare i test index-config esistenti).

- [ ] **Step 8: Commit**

```bash
git add backend/app/metrics/brands.py backend/app/metrics/indices.py backend/app/api/analytics.py backend/tests/test_tracked_brands.py
git commit -m 'feat(brands): tracked_brands in config + brand_comparison con keywords' -m 'Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>'
```

---

### Task 2: Backend threading — `ids` nei chokepoint + param `brand` su 8 endpoint + endpoint confronto

**Files:**
- Modify: `backend/app/metrics/sql_summary.py` (`_summary_where` :24, `sql_summary` :556, `peak_context` :347, `interaction_peak_context`, `sentiment_peak_context` — le ultime due sono nello stesso file, costruiscono `conds` via `_summary_where`)
- Modify: `backend/app/metrics/sql_indices.py` (`sql_indices` :140, forward a `_summary_where` :143)
- Modify: `backend/app/api/analytics.py` (`_fetch_rows` :107; endpoint: summary :134, wordcloud :150, entities :166, momentum :214, indices :243, peak-summary :259, interaction-peak :297, sentiment-peak :318; nuovo `_resolve_brand_ids` + nuovo endpoint)
- Test: `backend/tests/test_tracked_brands.py` (append)

**Interfaces:**
- Consumes: `_as_entries` e la validazione dal Task 1; `assign_themes(rows, taxonomy)` (themes.py); `_get_or_seed_config(db, project_id)` (analytics.py:41, ritorna la riga IndexConfig con `.config`); `brand_comparison(rows, brands_dicts)`.
- Produces: `_summary_where(project_id, frm, to, channel, exclude_spam=True, exclude_duplicates=True, ids: list[int] | None = None) -> list`; `_fetch_rows(…, ids: list[int] | None = None)`; `sql_summary/sql_indices/peak_context/interaction_peak_context/sentiment_peak_context(…, ids=None)`; param `brand` sugli 8 endpoint; `GET /projects/{id}/analytics/brand-comparison` → `{"brands": [...]}`.

- [ ] **Step 1: Write the failing endpoint tests (append a test_tracked_brands.py)**

Per i seed diretti su DB riusa il pattern di test_momentum.py (`sessionmaker(bind=db_engine)`, `Project`/`Mention` con `org_id`/`published_at` tz-aware):

```python
from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.models import Mention, Organization, Project


def _seed_brand_project(db_engine, org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="BrandProj", org_id=org_id)
        s.add(p)
        s.flush()
        for i, (text, sent) in enumerate([
            ("l'agenzia dogane pubblica il bando", 0.9),
            ("controlli ADM in porto", -0.9),
            ("admin di sistema aggiornato", 0.1),      # NON matcha (parola intera)
            ("giornata di sole", 0.5),
        ]):
            s.add(Mention(project_id=p.id, text=text, author_handle=f"@u{i}",
                          url=f"http://x/{i}", sentiment=sent, channel="tw",
                          published_at=datetime(2026, 1, 10 + i, tzinfo=timezone.utc)))
        s.commit()
        return p.id


def _set_brands(client, pid, brands):
    cfg = client.get(f"/projects/{pid}/index-config").json()["config"]
    r = client.put(f"/projects/{pid}/index-config", json={"config": {**cfg, "tracked_brands": brands}})
    assert r.status_code == 200


ADM = {"name": "ADM", "keywords": ["adm", "agenzia dogane"]}


def test_summary_with_brand_filters_all_panels(client, db_engine, db_org_id):
    pid = _seed_brand_project(db_engine, db_org_id)
    _set_brands(client, pid, [ADM])
    r = client.get(f"/projects/{pid}/analytics/summary?brand=ADM")
    assert r.status_code == 200
    body = r.json()
    assert body["total_mentions"] == 2            # solo le 2 righe che citano ADM
    assert body["sentiment_breakdown"]["positive"] == 1
    assert body["sentiment_breakdown"]["negative"] == 1


def test_summary_unknown_brand_422(client, db_engine, db_org_id):
    pid = _seed_brand_project(db_engine, db_org_id)
    _set_brands(client, pid, [ADM])
    assert client.get(f"/projects/{pid}/analytics/summary?brand=Ignoto").status_code == 422


def test_summary_brand_matching_everything_equals_no_brand(client, db_engine, db_org_id):
    # Parita': un brand che matcha TUTTE le righe deve produrre lo stesso summary
    # del percorso senza brand (id-list totale == nessun filtro).
    pid = _seed_brand_project(db_engine, db_org_id)
    _set_brands(client, pid, [{"name": "Tutto", "keywords": ["dogane", "adm", "admin", "sole"]}])
    with_brand = client.get(f"/projects/{pid}/analytics/summary?brand=Tutto").json()
    without = client.get(f"/projects/{pid}/analytics/summary").json()
    assert with_brand == without


def test_brand_with_no_matches_returns_empty_not_error(client, db_engine, db_org_id):
    pid = _seed_brand_project(db_engine, db_org_id)
    _set_brands(client, pid, [{"name": "Ghost", "keywords": ["inesistente"]}])
    r = client.get(f"/projects/{pid}/analytics/summary?brand=Ghost")
    assert r.status_code == 200
    assert r.json()["total_mentions"] == 0


def test_entities_and_wordcloud_respect_brand(client, db_engine, db_org_id):
    pid = _seed_brand_project(db_engine, db_org_id)
    _set_brands(client, pid, [ADM])
    wc = client.get(f"/projects/{pid}/analytics/wordcloud?brand=ADM").json()["terms"]
    assert all("sole" not in t["term"] for t in wc)   # la riga non-ADM e' esclusa
    r = client.get(f"/projects/{pid}/analytics/entities?brand=ADM")
    assert r.status_code == 200


def test_brand_comparison_endpoint(client, db_engine, db_org_id):
    pid = _seed_brand_project(db_engine, db_org_id)
    _set_brands(client, pid, [ADM, {"name": "Meteo", "keywords": ["sole"]}])
    r = client.get(f"/projects/{pid}/analytics/brand-comparison")
    assert r.status_code == 200
    by_name = {b["brand"]: b for b in r.json()["brands"]}
    assert by_name["ADM"]["volume"] == 2
    assert by_name["Meteo"]["volume"] == 1


def test_brand_comparison_endpoint_no_brands_422(client, db_engine, db_org_id):
    pid = _seed_brand_project(db_engine, db_org_id)
    assert client.get(f"/projects/{pid}/analytics/brand-comparison").status_code == 422


def test_brand_comparison_cross_org_404(client, db_engine, db_org_id):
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
    assert client.get(f"/projects/{opid}/analytics/brand-comparison").status_code == 404
```

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_tracked_brands.py -o addopts="" -q`
Expected: i test endpoint nuovi FAIL (param `brand` ignorato da FastAPI → summary NON filtrato → total_mentions 4 ≠ 2; brand-comparison → 404 route inesistente). I test del Task 1 PASS.

- [ ] **Step 3: `ids` nei chokepoint**

(a) `backend/app/metrics/sql_summary.py:24` — `_summary_where` guadagna il kwarg e la condizione:
```python
def _summary_where(project_id: int, frm: str | None, to: str | None, channel: str | None,
                   exclude_spam: bool = True, exclude_duplicates: bool = True,
                   ids: list[int] | None = None) -> list:
```
e in coda alla costruzione delle condizioni:
```python
    if ids is not None:
        conds.append(Mention.id.in_(ids))
```

(b) Stesso file: `sql_summary` (:556), `peak_context` (:347), `interaction_peak_context`, `sentiment_peak_context` guadagnano `ids: list[int] | None = None` e lo inoltrano alla loro chiamata `_summary_where(…)`. NESSUN altro cambiamento nei corpi.

(c) `backend/app/metrics/sql_indices.py:140` — `sql_indices` guadagna `ids: list[int] | None = None` e lo inoltra a `_summary_where` (:143).

(d) `backend/app/api/analytics.py:107` — `_fetch_rows` guadagna `ids: list[int] | None = None`; dove costruisce il WHERE inline aggiungi:
```python
    if ids is not None:
        conds.append(Mention.id.in_(ids))
```
(adatta al nome reale della lista/chain di condizioni del corpo).

- [ ] **Step 4: `_resolve_brand_ids` + param `brand` sugli 8 endpoint + endpoint confronto**

(a) In `backend/app/api/analytics.py` (dopo `_get_or_seed_config`), aggiungi:
```python
def _resolve_brand_ids(db: Session, project_id: int, brand: str | None) -> list[int] | None:
    """Risolve il filtro brand in lista di mention id (None = nessun filtro).

    Match con lo STESSO motore dei temi (assign_themes: parola intera,
    case-insensitive) cosi' filtro, confronto e temi contano gli stessi post."""
    if not brand:
        return None
    config = _get_or_seed_config(db, project_id).config or {}
    entry = next((b for b in (config.get("tracked_brands") or [])
                  if isinstance(b, dict) and str(b.get("name", "")).strip().lower() == brand.strip().lower()), None)
    if entry is None:
        raise HTTPException(status_code=422, detail="Brand non configurato")
    rows = [{"id": i, "text": t} for i, t in db.execute(
        select(Mention.id, Mention.text).where(Mention.project_id == project_id))]
    by_brand, _ = assign_themes(rows, [{"id": "b0", "name": entry["name"], "keywords": entry["keywords"]}])
    return [r["id"] for r in by_brand.get("b0", [])]
```
Import: `assign_themes` da `app.metrics.themes` (verifica se già importato nel file; `select`/`Mention` già presenti).

(b) Ognuno degli 8 endpoint (summary :134, wordcloud :150, entities :166, momentum :214, indices :243, peak-summary :259, interaction-peak :297, sentiment-peak :318) guadagna il param `brand: str | None = Query(None)` e, come PRIMA riga dopo `_require_project`, `ids = _resolve_brand_ids(db, project_id, brand)`; poi inoltra `ids=ids` alla propria chiamata (`sql_summary`/`sql_indices`/`_fetch_rows`/`peak_context`/`interaction_peak_context`/`sentiment_peak_context`). NB momentum: `ids=ids` su ENTRAMBE le `_fetch_rows` (finestra corrente e precedente — gli id sono globali del progetto, le date filtrano in AND).

(c) Nuovo endpoint (specchio degli altri, dopo entities):
```python
@router.get("/projects/{project_id}/analytics/brand-comparison")
def analytics_brand_comparison(
    project_id: int,
    frm: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    channel: str | None = Query(None),
    exclude_spam: bool = Query(True),
    exclude_duplicates: bool = Query(True),
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(get_current_user),
) -> dict:
    _require_project(db, project_id, ctx)
    tracked = (_get_or_seed_config(db, project_id).config or {}).get("tracked_brands") or []
    if not tracked:
        raise HTTPException(status_code=422, detail="Nessun brand tracciato: configurali in Impostazioni indici")
    rows = _fetch_rows(db, project_id, frm, to, channel,
                       exclude_spam=exclude_spam, exclude_duplicates=exclude_duplicates)
    return {"brands": brand_comparison(rows, tracked)}
```
Import `brand_comparison` da `app.metrics.brands`.

- [ ] **Step 5: Run tests**

Run: `cd backend && .venv/bin/python -m pytest tests/test_tracked_brands.py -o addopts="" -q` → PASS (tutti).
Poi full suite: `.venv/bin/python -m pytest -o addopts="" -q` → PASS (nessuna regressione: il default `ids=None` non aggiunge condizioni).

- [ ] **Step 6: SMOKE POSTGRES (obbligatorio)**

```bash
docker rm -f ri-citest-db 2>/dev/null; docker run -d --name ri-citest-db -e POSTGRES_PASSWORD=pg -e POSTGRES_DB=citest -p 5544:5432 postgres:16
for i in $(seq 1 20); do docker exec ri-citest-db pg_isready -U postgres >/dev/null 2>&1 && break; sleep 1; done
cd backend && TEST_DATABASE_URL="postgresql+psycopg://postgres:pg@localhost:5544/citest" .venv/bin/python -m pytest tests/test_tracked_brands.py -o addopts="" -q
docker rm -f ri-citest-db
```
Expected: PASS (tutti i test del file su Postgres reale).

- [ ] **Step 7: Commit**

```bash
git add backend/app/metrics/sql_summary.py backend/app/metrics/sql_indices.py backend/app/api/analytics.py backend/tests/test_tracked_brands.py
git commit -m 'feat(analytics): filtro brand su summary/indici/pannelli + endpoint confronto brand tracciati' -m 'Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>'
```

---

### Task 3: Frontend — chips filtro + editor Impostazioni + pannello confronto

**Files:**
- Modify: `frontend/src/api.ts` (AnalyticsFilters :128, qs :230, IndexConfigData :220, + fetch nuovo; `BrandComparisonRow` esiste già a :446)
- Modify: `frontend/src/components/dashboard/Filters.tsx` (chips)
- Modify: `frontend/src/components/dashboard/Dashboard.tsx` (fetch brand names + mount pannello)
- Create: `frontend/src/components/BrandComparisonTable.tsx` (estratto da AskPanel :73-106)
- Modify: `frontend/src/components/ask/AskPanel.tsx` (riusa la table)
- Create: `frontend/src/components/dashboard/TrackedBrands.tsx` (pannello lazy)
- Modify: `frontend/src/components/dashboard/IndexSettings.tsx` (sezione editor)
- Test: `frontend/src/api.test.ts` (append)

**Interfaces:**
- Consumes: `GET /analytics/brand-comparison` → `{"brands": BrandComparisonRow[]}`; param `brand` su summary & co. (via qs); `tracked_brands` in index-config.
- Produces: `AnalyticsFilters.brand?: string`; `fetchBrandComparison(projectId, filters) -> Promise<BrandComparisonRow[]>`; `<Filters brands?: string[]>`; `<BrandComparisonTable rows>`; `<TrackedBrands projectId filters>`.

- [ ] **Step 1: Write the failing api tests (append a `api.test.ts`, pattern vi.spyOn esistente)**

```ts
import { fetchBrandComparison } from "./api";

test("qs includes brand filter", async () => {
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify({ hashtags: [], mentions: [] }),
      { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  const { fetchEntities } = await import("./api");
  await fetchEntities(7, { channel: "x", brand: "ADM" });
  const url = String(spy.mock.calls[0][0]);
  expect(url).toContain("brand=ADM");
  expect(url).toContain("channel=x");
  spy.mockRestore();
});

test("fetchBrandComparison builds URL and unwraps brands", async () => {
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify({ brands: [{ brand: "ADM", volume: 2 }] }),
      { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  const out = await fetchBrandComparison(7, { from: "2026-01-01" });
  const url = String(spy.mock.calls[0][0]);
  expect(url).toContain("/projects/7/analytics/brand-comparison");
  expect(url).toContain("from=2026-01-01");
  expect(out[0].brand).toBe("ADM");
  spy.mockRestore();
});
```

- [ ] **Step 2: Run to verify they fail**

Run: `cd frontend && npx vitest run src/api.test.ts`
Expected: FAIL (`brand` non nel tipo AnalyticsFilters → errore TS in test run, e `fetchBrandComparison` non esportata).

- [ ] **Step 3: api.ts — tipi + qs + fetch**

(a) `AnalyticsFilters` (:128) += `brand?: string;`
(b) `qs` (:230) += (dopo la riga `channel`): `if (filters.brand) p.set("brand", filters.brand);`
(c) `IndexConfigData` (:220) += `tracked_brands?: { name: string; keywords: string[] }[];`
(d) Nuova fetch accanto a `fetchMomentum`:
```ts
export async function fetchBrandComparison(projectId: number, filters: AnalyticsFilters = {}): Promise<BrandComparisonRow[]> {
  const r = await apiFetch(`/projects/${projectId}/analytics/brand-comparison${qs(filters)}`);
  if (!r.ok) throw new Error(`fetchBrandComparison failed: ${r.status}`);
  return (await r.json()).brands;
}
```
(NB: se `filters.brand` è settato, qs lo include; l'endpoint non ha quel param e FastAPI lo ignora — innocuo.)

- [ ] **Step 4: Run api tests to verify they pass**

Run: `cd frontend && npx vitest run src/api.test.ts` → PASS.

- [ ] **Step 5: `BrandComparisonTable` estratto + AskPanel riusa**

Crea `frontend/src/components/BrandComparisonTable.tsx` spostando il markup INTERNO del blocco comparison di `AskPanel.tsx` (righe 73-106; il map con barra sentiment pos/neu/neg, SoV, drivers, examples — riproduci byte-for-byte il contenuto del `.map`):
```tsx
import { BrandComparisonRow } from "@/api";

export function BrandComparisonTable({ rows }: { rows: BrandComparisonRow[] }) {
  return (
    <div className="space-y-2">
      {rows.map((b) => {
        const tot = b.sentiment.positive + b.sentiment.neutral + b.sentiment.negative || 1;
        const pct = (n: number) => `${Math.round((n / tot) * 100)}%`;
        return (
          /* …corpo del map IDENTICO all'attuale AskPanel (div key={b.brand} …)… */
        );
      })}
    </div>
  );
}
```
In `AskPanel.tsx` il blocco diventa:
```tsx
{result.comparison && result.comparison.length > 0 && (
  <div className="space-y-2">
    <div className="text-xs font-medium uppercase tracking-wide text-muted-foreground">Confronto brand</div>
    <BrandComparisonTable rows={result.comparison} />
  </div>
)}
```

- [ ] **Step 6: pannello lazy `TrackedBrands` + mount in Dashboard**

Crea `frontend/src/components/dashboard/TrackedBrands.tsx` (pattern EntityPanel/WhatsChanging):
```tsx
import { useState } from "react";
import { AnalyticsFilters, BrandComparisonRow, fetchBrandComparison } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { BrandComparisonTable } from "@/components/BrandComparisonTable";

export function TrackedBrands({ projectId, filters }: { projectId: number; filters: AnalyticsFilters }) {
  const [data, setData] = useState<BrandComparisonRow[] | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(false);
  function load() {
    setLoading(true); setError(false);
    fetchBrandComparison(projectId, filters)
      .then(setData)
      .catch(() => setError(true))
      .finally(() => setLoading(false));
  }
  return (
    <Card>
      <CardHeader className="pb-2 flex flex-row items-center justify-between">
        <CardTitle className="text-sm font-medium">Confronto brand tracciati</CardTitle>
        {!data && (
          <button onClick={load} disabled={loading}
            className="text-xs rounded-md border border-border px-2 py-1 hover:bg-muted disabled:opacity-50">
            {loading ? "Carico…" : "Confronta"}
          </button>
        )}
      </CardHeader>
      <CardContent>
        {error && <p className="text-sm text-muted-foreground">Nessun brand tracciato o dati non disponibili. Configura i brand in Impostazioni indici.</p>}
        {!data && !error && <p className="text-xs text-muted-foreground">Volume, share of voice e sentiment dei brand configurati per il progetto.</p>}
        {data && <BrandComparisonTable rows={data} />}
      </CardContent>
    </Card>
  );
}
```
In `Dashboard.tsx`: import + monta `<TrackedBrands projectId={projectId} filters={filters} />` subito DOPO `<WhatsChanging projectId={projectId} filters={filters} />` (riga ~87).

- [ ] **Step 7: chips brand in `Filters.tsx` + fetch nomi in Dashboard**

(a) `Filters.tsx` — nuova prop opzionale e riga chips in coda ai controlli esistenti:
```tsx
export function Filters({
  value, channels, brands = [], onChange,
}: { value: AnalyticsFilters; channels: string[]; brands?: string[]; onChange: (f: AnalyticsFilters) => void }) {
```
```tsx
      {brands.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="text-xs font-medium text-muted-foreground">Brand:</span>
          {["Tutti", ...brands].map((b, i) => {
            const val = i === 0 ? undefined : b;
            const active = (value.brand ?? undefined) === val;
            return (
              <button key={`${i}-${b}`} type="button" onClick={() => onChange({ ...value, brand: val })}
                className={`rounded-full border px-2.5 py-0.5 text-xs ${active
                  ? "border-primary bg-primary/10 font-medium text-primary"
                  : "border-border text-muted-foreground hover:bg-muted"}`}>
                {b}
              </button>
            );
          })}
        </div>
      )}
```
(b) `Dashboard.tsx` — stato + fetch nomi (si aggiorna anche dopo "Salva" in IndexSettings via `reloadKey` già esistente):
```tsx
const [brandNames, setBrandNames] = useState<string[]>([]);
useEffect(() => {
  getIndexConfig(projectId)
    .then((c) => setBrandNames((c.tracked_brands ?? []).map((b) => b.name)))
    .catch(() => setBrandNames([]));
}, [projectId, reloadKey]);
```
e passa `brands={brandNames}` a ENTRAMBI i render di `<Filters …>` (righe ~62 e ~70). Import `getIndexConfig` se non presente.

- [ ] **Step 8: sezione "Brand tracciati" in `IndexSettings.tsx`**

Aggiungi (prima del bottone Salva; segue il pattern delle sezioni esistenti — stato in `config`, salvataggio via `save()` già presente):
```tsx
{/* Brand tracciati */}
<div className="space-y-2 border-t border-border pt-3">
  <div className="text-sm font-medium">Brand tracciati</div>
  <p className="text-xs text-muted-foreground">
    I post che citano una keyword (parola intera, maiuscole ignorate) contano per il brand.
    I brand compaiono come filtri nella Dashboard.
  </p>
  {(config.tracked_brands ?? []).map((b, i) => (
    <div key={i} className="flex items-center gap-2">
      <input className="h-8 w-32 rounded-md border border-input bg-background px-2 text-sm" placeholder="Nome"
        value={b.name}
        onChange={(e) => setConfig((c) => c && ({ ...c, tracked_brands: (c.tracked_brands ?? []).map((x, j) => j === i ? { ...x, name: e.target.value } : x) }))} />
      <input className="h-8 flex-1 rounded-md border border-input bg-background px-2 text-sm" placeholder="keyword, separate, da virgola"
        value={kwText[i] ?? b.keywords.join(", ")}
        onChange={(e) => onKwChange(i, e.target.value)} />
      <button type="button" className="text-xs text-muted-foreground hover:text-destructive"
        onClick={() => { setKwText({}); setConfig((c) => c && ({ ...c, tracked_brands: (c.tracked_brands ?? []).filter((_, j) => j !== i) })); }}>
        Rimuovi
      </button>
    </div>
  ))}
  {(config.tracked_brands ?? []).length < 10 && (
    <button type="button" className="text-xs font-medium text-primary hover:underline"
      onClick={() => setConfig((c) => c && ({ ...c, tracked_brands: [...(c.tracked_brands ?? []), { name: "", keywords: [] }] }))}>
      + Aggiungi brand
    </button>
  )}
</div>
```
con, in cima al componente:
```tsx
const [kwText, setKwText] = useState<Record<number, string>>({});
function onKwChange(i: number, text: string) {
  setKwText((m) => ({ ...m, [i]: text }));
  const kws = text.split(",").map((t) => t.trim()).filter(Boolean);
  setConfig((c) => c && ({ ...c, tracked_brands: (c.tracked_brands ?? []).map((b, j) => (j === i ? { ...b, keywords: kws } : b)) }));
}
```
e in `save()`, PRIMA della PUT, scarta le righe incomplete (evita 422 su righe a metà):
```tsx
const clean = { ...config, tracked_brands: (config.tracked_brands ?? []).filter((b) => b.name.trim() && b.keywords.length > 0) };
await updateIndexConfig(projectId, clean);
```

- [ ] **Step 9: full vitest + build**

Run: `cd frontend && npx vitest run && npm run build`
Expected: vitest verde (incl. i 2 nuovi), build tsc/vite exit 0 (solo l'avviso Rollup chunk-size pre-esistente).

- [ ] **Step 10: Commit**

```bash
git add frontend/src/api.ts frontend/src/api.test.ts frontend/src/components/BrandComparisonTable.tsx frontend/src/components/ask/AskPanel.tsx frontend/src/components/dashboard/TrackedBrands.tsx frontend/src/components/dashboard/Filters.tsx frontend/src/components/dashboard/Dashboard.tsx frontend/src/components/dashboard/IndexSettings.tsx
git commit -m 'feat(dashboard): chips brand tracciati + editor impostazioni + pannello confronto' -m 'Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>'
```

---

## Self-Review (controller)

**Spec coverage:** §1 motore riusato (assign_themes, nessun matcher nuovo) → T1 `_as_entries` + T2 `_resolve_brand_ids` ✓; §2 config+validazione+DEFAULT → T1 Step 5-6 ✓; §3 resolve+threading 8 endpoint+chokepoint ids → T2 Step 3-4 ✓ (peak-* via kwarg nelle 3 context, momentum su entrambe le finestre); §4 confronto (estensione dict + endpoint deterministico + table estratta + pannello lazy) → T1 Step 3 + T2 Step 4c + T3 Step 5-6 ✓; §5 frontend (brand in filters/qs, chips gated, editor, precompilato) → T3 ✓; edge (422 sconosciuto, vuoto→empty, retro-compat assente, escape via re.escape esistente) → test T1/T2 ✓; parità brand-matcha-tutto == no-brand → T2 test ✓; smoke Postgres → T2 Step 6 ✓; live ADM → fase finishing.

**Placeholder scan:** un solo riferimento deliberato a codice esistente ("corpo del map IDENTICO all'attuale AskPanel") — è un'ESTRAZIONE byte-for-byte, l'implementer ha il file sorgente sotto gli occhi; tutto il resto è codice completo. Nessun TODO/TBD.

**Type consistency:** `ids: list[int] | None = None` identico su _summary_where/_fetch_rows/sql_summary/sql_indices/peak_context/interaction_peak_context/sentiment_peak_context; `_resolve_brand_ids(db, project_id, brand) -> list[int] | None`; `tracked_brands: {name, keywords[]}[]` identico in validazione (T1), resolve (T2), IndexConfigData/editor (T3); `fetchBrandComparison -> BrandComparisonRow[]` = shape endpoint `{"brands": [...]}` unwrappata; `brands?: string[]` prop Filters = `brandNames` Dashboard.
