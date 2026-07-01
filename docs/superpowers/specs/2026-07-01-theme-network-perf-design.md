# Performance endpoint theme-network — Design

**Data:** 2026-07-01
**Branch:** `theme-network-perf` (off `main` @ e35bbd5)

## Goal
Ridurre il tempo di `GET /projects/{id}/analytics/theme-network` (~57s su 45k mention, proj 44) che degrada la feature grafo appena spedita. **Parity-safe** (output byte-identico), nessuna migrazione, nessun LLM/dipendenza nuova.

## Profiling reale (proj 44, 45.434 righe, 8 temi, 45 keyword)
| Fase | Tempo |
|---|---|
| `_load_taxonomy` | 0.4s |
| `_fetch_rows` (23 colonne) | **24.3s** |
| `assign_themes` (nodi+archi) | 15.0s |
| `subnodes` rescan (45 keyword) | **24.6s** |

Due colli: (1) `_fetch_rows` carica 23 colonne ma `theme_network` ne usa **5** (`text/sentiment/reach/media_type/post_type`); (2) i `subnodes` (24.6s) sono calcolati **sempre** anche se il toggle "Mostra sottotemi" è **default OFF**.

## Contesto (stato attuale)
- Endpoint in `app/api/analytics.py`: `_require_project` → `_load_taxonomy` (needs_generation se assente) → `_fetch_rows` (tutte le 23 `_MENTION_COLUMNS`) → `theme_network(rows, taxonomy, name_by_id, min_weight)` → `{**risultato, needs_generation: False}`. Nessun LLM.
- `theme_network` (PURA, `app/metrics/themes.py`): `assign_themes` (per-tema regex word-boundary su tutte le righe) → nodi (volume/reach/sentiment/media/post_types), archi (co-occorrenza via `id(r)`), stats, **subnodes** (per ogni tema per ogni keyword ricompila un regex e riconta su `by_theme[tid]`).
- La tassonomia cambia solo su `POST /themes/generate` (nuova riga `ProjectThemes`); le mention solo all'ingest.
- Frontend `components/themes/ThemeNetwork.tsx`: lazy (bottone), cache per-mount, toggle "Mostra sottotemi" (default OFF) che usa `subnodes`/`subedges` già presenti nel payload. `api.ts::fetchThemeNetwork(projectId, filters)`.

## Decisioni (brainstorming)
1. **Subnodes lazy** con **refetch al toggle** (la 1ª attivazione carica).
2. **Cache in-memory** inclusa (riaperture istantanee).
3. Byte-parity obbligatoria; niente migrazione/LLM. Non toccare la semantica di match di `assign_themes` (l'~15s resta il "core", fuori scope abbassarlo).

---

## Componenti

### 1. Subnodes lazy — `theme_network` gated (`app/metrics/themes.py`)
`theme_network(rows, taxonomy, name_by_id, min_weight=1, include_subnodes=True)`: il blocco `subnodes`/`subedges` gira solo se `include_subnodes`; altrimenti `subnodes=[]`, `subedges=[]`. Il resto (nodi/archi/stats) invariato. **Default `True`** → i test e i chiamanti esistenti restano identici; l'endpoint passa `include_subnodes=subnodes`. Quando richiesto, il calcolo è byte-identico a oggi.

### 2. Fetch snello — `_fetch_rows(..., columns=…)` (`app/api/analytics.py`)
Parametrizzare: `def _fetch_rows(db, project_id, frm, to, channel, exclude_spam=True, exclude_duplicates=True, columns=_MENTION_COLUMNS)`. `cols = [getattr(Mention, c) for c in columns]`; `row = dict(zip(columns, record))`; il fix datetime diventa condizionale: `if "published_at" in row and row["published_at"] is not None: …`. Nuova costante `_NETWORK_COLUMNS = ("text", "sentiment", "reach", "media_type", "post_type")`. L'endpoint theme-network passa `columns=_NETWORK_COLUMNS`. **Parity**: default `_MENTION_COLUMNS` → comportamento identico per summary/insight/export/ask; `theme_network` non ha mai usato le altre 18 colonne.

### 3. Cache in-memory — `app/metrics/graph_cache.py` (nuovo)
LRU thread-safe minimale (stdlib):
```python
from collections import OrderedDict
from threading import Lock

_CACHE: "OrderedDict[tuple, dict]" = OrderedDict()
_LOCK = Lock()
_MAXSIZE = 32

def get(key: tuple) -> dict | None:
    with _LOCK:
        if key in _CACHE:
            _CACHE.move_to_end(key)
            return _CACHE[key]
    return None

def put(key: tuple, value: dict) -> None:
    with _LOCK:
        _CACHE[key] = value
        _CACHE.move_to_end(key)
        while len(_CACHE) > _MAXSIZE:
            _CACHE.popitem(last=False)

def clear() -> None:      # per i test
    with _LOCK:
        _CACHE.clear()
```
Chiave = `(project_id, frm, to, channel, exclude_spam, exclude_duplicates, min_weight, subnodes, tax_ver, data_ver)` — tutti hashable. `tax_ver = max(ProjectThemes.id) per progetto` (rigenerare i temi inserisce una riga nuova → cambia); `data_ver = count(Mention.id) per progetto` (unfiltered; ogni ingest aggiunge righe → cambia; delete dataset → cambia). Due query cheap (max/count indicizzati, ~ms). Il flag `subnodes` è nella chiave → payload con/senza subnodes cachati separatamente. Cache per-processo (persa al riavvio container); LRU bound 32; output identico → **zero rischio parity**.

### 4. Endpoint theme-network (`app/api/analytics.py`)
```python
@router.get("/projects/{project_id}/analytics/theme-network")
def analytics_theme_network(project_id, frm=..., to=..., channel=..., exclude_spam=Query(True),
                            exclude_duplicates=Query(True), min_weight=Query(1, ge=1),
                            subnodes: bool = Query(False), db=..., ctx=...):
    _require_project(db, project_id, ctx)
    taxonomy, name_by_id = _load_taxonomy(db, project_id)
    if not taxonomy:
        return {"nodes": [], "edges": [], "stats": {...}, "subnodes": [], "subedges": [], "needs_generation": True}
    tax_ver = db.query(func.max(ProjectThemes.id)).filter(ProjectThemes.project_id == project_id).scalar()
    data_ver = db.query(func.count(Mention.id)).filter(Mention.project_id == project_id).scalar()
    key = (project_id, frm, to, channel, exclude_spam, exclude_duplicates, min_weight, subnodes, tax_ver, data_ver)
    cached = graph_cache.get(key)
    if cached is not None:
        return {**cached, "needs_generation": False}
    rows = _fetch_rows(db, project_id, frm, to, channel, exclude_spam=exclude_spam,
                       exclude_duplicates=exclude_duplicates, columns=_NETWORK_COLUMNS)
    result = theme_network(rows, taxonomy, name_by_id, min_weight, include_subnodes=subnodes)
    graph_cache.put(key, result)
    return {**result, "needs_generation": False}
```
Il `needs_generation:True` (no taxonomy) mantiene la shape con `subnodes:[]`/`subedges:[]` (invariata). Import aggiuntivi: `func` (sqlalchemy), `ProjectThemes` (models), `graph_cache`.

### 5. Frontend — `fetchThemeNetwork` + refetch lazy
- `api.ts`: `fetchThemeNetwork(projectId, filters = {}, subnodes = false)` → URL `/…/theme-network${qs(filters)}` + (`subnodes` ? `${qs?'&':'?'}subnodes=1` : ""). Firma retro-compatibile (default false).
- `components/themes/ThemeNetwork.tsx`: `load()` chiama `fetchThemeNetwork(projectId, filters)` (senza subnodes → veloce). Nuovi stati `subLoaded` (bool) + `subLoading` (bool). Quando l'utente attiva "Mostra sottotemi" e `!subLoaded`: `setSubLoading(true)`; `fetchThemeNetwork(projectId, filters, true).then(d => { setState({loading:false, data:d}); setSubLoaded(true); }).finally(()=>setSubLoading(false))`. Il `layout` (`useMemo` keyed `[state.data, showSub]`) si ricalcola coi subnodes quando `state.data` viene rimpiazzato col payload completo. Piccolo indicatore accanto al toggle quando `subLoading` (es. "…"). Zoom/pan/tooltip invariati.

## Data flow
Apertura default → endpoint (`subnodes=False`) → cache miss → fetch snello (5 col) + `theme_network(include_subnodes=False)` (nodi/archi/stats) → cache put → risposta. Riapertura stessi filtri → cache hit istantaneo. Toggle "Mostra sottotemi" → refetch (`subnodes=1`) → cache miss → calcolo completo (incl. subnodes) → cache put; toggle successivi (stesso mount/filtri) → hit.

## Error handling / edge cases
- No taxonomy → `needs_generation:True` (shape invariata, nessun fetch/calcolo).
- Cache: chiave con `tax_ver`/`data_ver` → rigenerazione temi o ingest cambiano la chiave (vecchie entry evitate + evinte per LRU). Riavvio container → cache vuota (ricalcola). Concorrenza → `Lock`.
- Fetch snello: `published_at` non in `_NETWORK_COLUMNS` → il guard `"published_at" in row` salta il processing (il grafo non lo usa).
- Subnodes lazy: toggle ON mentre carica → `subLoading` (nessun doppio fetch: guard `!subLoaded && !subLoading`); errore refetch → mantiene il grafo senza subnodes (nessun crash).
- `min_weight`/filtri diversi → chiavi diverse (già nel key).

## Testing
- **`graph_cache`** (unit, no DB): `get` su chiave assente → None; `put`+`get` → valore; LRU evicts oltre `_MAXSIZE` (la meno-recente sparisce, `move_to_end` su get la protegge); chiavi diverse isolate; `clear()`.
- **Endpoint** (`tests/test_theme_network.py` o nuovo, via `client`): (a) `subnodes` assente/false → `subnodes==[]` e `subedges==[]`, `nodes`/`edges` presenti; (b) `subnodes=1` → `subnodes` popolati (parità col comportamento storico); (c) **cache hit**: monkeypatch di `app.api.analytics.theme_network` con wrapper contatore + `graph_cache.clear()` all'inizio → due chiamate identiche ⇒ il calcolo gira **una** volta (2ª da cache); (d) shape `needs_generation:True` invariata quando no taxonomy.
- **`theme_network(include_subnodes=False)`** (unit pura): stessi nodi/archi/stats del default ma `subnodes==[]`/`subedges==[]` (non tautologico: verifica che con `True` i subnodes ci sono e con `False` no, a parità di nodi/archi).
- **Frontend** `api.test.ts`: `fetchThemeNetwork(pid,{},true)` → URL contiene `subnodes=1`; `fetchThemeNetwork(pid,{},false)` → non lo contiene; con filtri → `&subnodes=1`. NIENTE component-test (no jsdom) → resto via `npm run build` + smoke live.
- Suite backend intera verde. **Smoke Postgres consigliato** sull'endpoint (tocca `_fetch_rows` condiviso) ma **nessun SQL/GROUP BY nuovo** (solo `max`/`count` banali + selezione colonne) → non obbligatorio.
- **Live smoke** (proj 44): apertura default (subnodes off) tempo << 57s; toggle sottotemi → carica e mostra i 42 sotto-nodi; riapertura → istantanea; valori nodi/archi identici a prima.

## Scope
**In:** subnodes lazy (`include_subnodes` + param endpoint + refetch frontend); fetch snello (`columns` param + `_NETWORK_COLUMNS`); cache in-memory LRU (`graph_cache`) con chiave versionata; test.
**Fuori:** abbassare `assign_themes` (~15s, tocca la semantica di match → rischio parity); precompute/materializzazione con storage+migrazione; cache persistente/multi-worker (Redis); ottimizzazione di summary/wordcloud (già ok / lazy).

## Open questions
Nessuna (subnodes lazy + cache decisi in brainstorming; parity e no-migrazione vincolanti).
