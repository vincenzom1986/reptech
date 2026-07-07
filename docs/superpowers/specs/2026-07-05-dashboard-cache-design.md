# Dashboard cache: navigazione quasi in tempo reale — Design (RIDISEGNATO sopra lo split)

**Data:** 2026-07-05 · **Ridisegno:** 2026-07-07 (post-integrazione perf-split @5a53994)
**Branch:** `dashboard-cache` (off `main` @ead1e44)
**Contesto:** direzione approvata dall'utente ("A+B ora, C metrics_daily come milestone"). Nel frattempo è stato integrato lo **split progressivo** (summary `lite` + `/overview` + `/audience` + indici DB + lazy frontend): la PRIMA apertura è già migliorata (Test01 77k: overview 6,5s → paint progressivo; lite 1,7s; full-idratazione 9,9s in background). Questa ondata completa il quadro: **le visite successive diventano ~0,3s** cacheando l'output dei pannelli, e il filtro brand smette di pagare lo scan a ogni richiesta. Pattern già in produzione: `graph_cache` della rete dei temi (LRU in-memory, chiave con versioni, hit 0,3s).

## Obiettivo
Prima apertura invariata (già progressiva); **ogni consultazione successiva ~0,3s** (ritorni alla dashboard, cambio tab, on/off di filtri già visti, idratazione ripetuta); brand-ids risolti UNA volta per brand per versione-dati (oggi un primo paint brand-filtrato paga lo scan **4×**: overview + summary lite + summary full [idratazione] + indices). Zero cambi ai valori (la cache memorizza l'output esatto: parity-safe per costruzione).

## Decisioni
- Riuso/generalizzazione del modulo esistente, NIENTE dipendenze (no redis; per-processo, si svuota al riavvio — come oggi per i temi, accettato).
- **Endpoint cacheati (10):** `overview`, `summary` (con `lite` nella CHIAVE: lite e full sono voci distinte), `audience`, `indices`, `wordcloud`, `entities`, `momentum`, `interaction-peak`, `sentiment-peak`, `brand-comparison`.
- **Esclusi:** `peak-summary` (LLM: costo per token, cache per-mount frontend già presente), `theme-network` (già cacheato, invariato), mentions/export/ask/temi.
- Nessun cambio UX né frontend: la cache è interamente lato server.

## Componenti

### 1. `app/metrics/graph_cache.py` → classe + tre istanze (retro-compat totale)
```python
class LruCache:
    def __init__(self, maxsize: int) -> None: ...   # OrderedDict + Lock, semantica identica a oggi
    def get(self, key: tuple) -> dict | None: ...   # move_to_end su hit
    def put(self, key: tuple, value: dict) -> None: ...
    def clear(self) -> None: ...

graph = LruCache(32)       # rete dei temi (comportamento attuale)
panels = LruCache(64)      # pannelli dashboard (payload 100-500KB → ≤ ~30MB)
brand_ids = LruCache(16)   # liste id per brand (possono essere grandi → cap piccolo)

# API modulo preservata (call-site e test theme-network INVARIATI):
def get(key): return graph.get(key)
def put(key, value): graph.put(key, value)
def clear(): graph.clear()
```

### 2. Chiave dei pannelli (helper in `app/api/analytics.py`)
`_panel_cache_key(endpoint: str, project_id, db, config, **params) -> tuple`:
```
(endpoint, project_id, frm, to, channel, exclude_spam, exclude_duplicates, brand,
 <extra per endpoint: lite | week_start | week_start+polarity | …>,
 data_ver, tax_ver, config_hash)
```
- `data_ver` = `count(Mention.id)` del progetto → un import invalida da solo (pattern graph_cache);
- `tax_ver` = `max(ProjectThemes.id) or 0` → rigenerazione temi invalida (i temi compaiono in picchi/estremi del summary full e nei peak-detail; uniformato su TUTTI i pannelli: query banale);
- `config_hash` = hash breve di `json.dumps(config, sort_keys=True)` → cambi pesi/soglie/brand invalidano da soli (niente colonna versione, niente migrazione). `summary`/`audience`/`indices` hanno già `config` in mano; gli altri lo caricano via `_get_or_seed_config` (PK query) solo per il hash.
Pattern per endpoint: chiave → `panels.get` → hit: `return {**cached}` (tutti i 10 ritornano dict) → miss: calcolo INVARIATO + `panels.put`.

### 3. Cache brand-ids (in `_resolve_brand_ids`)
Chiave `(project_id, brand.strip().lower(), data_ver, tuple(keywords))` → lista id (avvolta in dict `{"ids": [...]}` per l'interfaccia LruCache; in lettura si usa la lista senza mutarla). Hit: niente scan/assign_themes. Miss: percorso attuale + put. Il 422 per brand sconosciuto resta PRIMA della cache (si valuta sulla config).

## Error handling / edge cases
- Cache-hit → copia shallow `{**cached}` (mai mutare il valore cacheato; i consumer non mutano — pattern theme-network).
- Corsa concorrente → doppio calcolo, ultimo put vince (idempotente; Lock già nel modulo).
- Edge NOTO ereditato: update in-place che non tocca `count(Mention.id)` né config non invalida (es. backfill SQL manuale) → riavvio container/import successivo; identico ai temi, documentato. **NB (post-review): con questa ondata il raggio dell'edge si allarga da theme-network a TUTTI i 10 pannelli + brand-ids — se in futuro arriva una feature di mutazione in-place (es. "segna come spam" senza righe nuove), il fix invalidazione (colonna versione o clear esplicito) va scopato INSIEME a quella feature.**
- Niente TTL: invalidazione solo per versione.

## Testing
- **Unit LruCache**: istanze indipendenti, get/put/clear/eviction/move_to_end; i test `graph_cache` esistenti passano INVARIATI (retro-compat provata).
- **Endpoint (campione: overview + summary lite/full + indices + sentiment-peak + brand-comparison)**: (a) doppia chiamata → full-body identico E calcolo sottostante 1 volta (monkeypatch contatore su sql_overview/sql_summary/sql_indices/sentiment_peak_context/brand_comparison); (b) `lite=true` e full → chiavi DIVERSE (2 calcoli, poi 0); (c) INSERT mention → ricalcolo; (d) PUT index-config → ricalcolo; (e) brand/week_start diversi → chiavi diverse; (f) cross-org 404 e brand sconosciuto 422 INVARIATI (la cache sta dopo le guardie).
- **Brand-ids**: monkeypatch `assign_themes` con contatore → 2 richieste filtrate = 1 scan; dopo INSERT → nuovo scan.
- **SMOKE POSTGRES** + suite piena.
- **Misura live (accettazione, Test01 77k)**: 1ª apertura ~come oggi; **2ª apertura: overview+lite+full+indices tutti <1s totali**; brand ADM attivo: 2ª richiesta senza scan (log timing).

## Scope
**In:** classe LruCache + 3 istanze (retro-compat modulo) · `_panel_cache_key` · wrap dei 10 endpoint · cache brand-ids · test + smoke + misura live.
**Fuori:** metrics_daily (milestone C in roadmap) · cache peak-summary/ask/export · redis/multi-processo · prefetch frontend · cambi UX.

## Open questions
Nessuna (endpoint aggiornati allo split; resto ereditato dal design già approvato).
