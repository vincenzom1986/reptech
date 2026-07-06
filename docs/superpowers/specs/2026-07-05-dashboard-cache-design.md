# Dashboard cache: navigazione quasi in tempo reale — Design

> **STATO (agg. 2026-07-05, post-integrazione split):** nel frattempo è stato integrato lo SPLIT progressivo del summary fatto fuori sessione (`lite` + `/analytics/overview` + `/analytics/audience`, indici DB, paginazione Dati — vedi commit di integrazione). QUESTA SPEC VA RIDISEGNATA sopra la nuova struttura prima dell'implementazione: l'elenco endpoint e le chiavi cambiano (overview/audience/summary-lite/summary-full da cacheare; il fix cache brand-ids resta valido e URGENTE — con lo split una dashboard brand-filtrata paga il resolve 3× al primo paint: overview+summary+indices).

**Data:** 2026-07-05
**Branch:** `dashboard-cache` (off `main` @3bb0520)
**Contesto:** valutazione perf richiesta dall'utente, decisa la direzione "A+B ora, C (metrics_daily) come milestone successiva". Numeri misurati: summary ~21s su 47-57k (ricalcolo di ~20 pannelli a ogni apertura), sentiment-peak 6-31s a card (auto-load), wordcloud ~10s, brand filter +~15s A OGNI request (`_resolve_brand_ids` riscandisce i testi). Il pattern cache esiste già in casa: `graph_cache` (LRU in-memory, chiave con data_ver/tax_ver, hit 0,3s sulla rete dei temi, in produzione da giorni).

## Obiettivo
Prima apertura invariata; **ogni consultazione successiva ~0,3s** (cambio tab, ritorno alla dashboard, on/off filtri già visti); il costo del filtro brand pagato una volta per brand, non a ogni richiesta. Zero cambi ai valori calcolati (cache = memorizzazione dell'output esatto, parity-safe per costruzione).

## Decisioni
- Riuso/generalizzazione del modulo esistente, NIENTE dipendenze (no redis: cache per-processo come oggi per i temi; si svuota al riavvio del container — accettato).
- Endpoint cacheati (8): `summary`, `indices`, `wordcloud`, `entities`, `momentum`, `interaction-peak`, `sentiment-peak`, `brand-comparison`. **Esclusi**: `peak-summary` (LLM: costo per token, già cache per-mount nel frontend), `theme-network` (già cacheato, invariato), tutto il resto (mentions, export, ask, temi).
- Nessun cambio UX: le card picchi restano auto-load (istantanee dalla 2ª visita).

## Componenti

### 1. `app/metrics/graph_cache.py` → classe + tre istanze (retro-compat totale)
Il modulo diventa:
```python
class LruCache:
    def __init__(self, maxsize: int) -> None: ...   # OrderedDict + Lock, stessi metodi di oggi
    def get(self, key: tuple) -> dict | None: ...
    def put(self, key: tuple, value: dict) -> None: ...
    def clear(self) -> None: ...

graph = LruCache(32)       # rete dei temi (comportamento attuale)
panels = LruCache(64)      # pannelli dashboard (payload ~100-500KB l'uno → ≤ ~30MB)
brand_ids = LruCache(16)   # liste id per brand (liste int anche grandi → cap piccolo)

# API modulo esistente preservata (call-site e test theme-network INVARIATI):
def get(key): return graph.get(key)
def put(key, value): graph.put(key, value)
def clear(): graph.clear()
```

### 2. Chiave dei pannelli (in `app/api/analytics.py`)
Helper `_panel_cache_key(endpoint: str, project_id, db, config, **params) -> tuple`:
```
(endpoint, project_id, frm, to, channel, exclude_spam, exclude_duplicates, brand,
 <parametri propri: week_start/polarity/...>, data_ver, tax_ver, config_hash)
```
- `data_ver` = `count(Mention.id)` del progetto (come graph_cache) → un import invalida da solo;
- `tax_ver` = `max(ProjectThemes.id)` del progetto (i pannelli con tema nei picchi/estremi dipendono dalla tassonomia; uniformare su TUTTI i pannelli: query banale);
- `config_hash` = hash breve di `json.dumps(config, sort_keys=True)` (l'index-config influenza pesi/soglie/brand → cambi config invalidano da soli; niente colonna versione, niente migrazione).
Ogni endpoint cacheato: calcola la chiave → `panels.get` → hit: `return {**cached}` (o copia equivalente per shape non-dict) → miss: calcola come oggi + `panels.put`. La cache AVVOLGE il calcolo, non lo tocca.

### 3. Cache brand-ids (in `_resolve_brand_ids`)
Chiave `(project_id, brand.lower(), data_ver, hash(tuple(keywords)))` → lista id. Hit: niente scan. Miss: scan+match come oggi + put. Nota shape: la lista va salvata/riletta senza mutazione (gli endpoint la usano read-only in `in_()`).

## Error handling / edge cases
- Cache-hit ritorna una COPIA shallow (`{**cached}`) come theme-network → nessuna mutazione del valore cacheato.
- Progetto senza config → `_get_or_seed_config` come oggi (il hash si calcola sul config effettivo).
- Edge NOTO e documentato (ereditato da graph_cache): un futuro update in-place che non cambia `count(Mention.id)` né config non invaliderebbe (es. backfill SQL manuale) → riavvio container o import successivo risolve; identico al comportamento attuale dei temi.
- Concorrenza: Lock come oggi; peggio che succede su corsa = doppio calcolo, ultimo put vince (idempotente).
- Niente TTL: l'invalidazione è per versione, non per tempo.

## Testing
- **Unit LruCache**: get/put/clear/eviction/move_to_end (adattamento dei test graph_cache esistenti alla classe; test theme-network INVARIATI = retro-compat provata).
- **Per endpoint (campione: summary + entities + sentiment-peak + brand-comparison)**: (a) doppia chiamata → seconda identica full-body E il calcolo sottostante eseguito UNA volta (monkeypatch con contatore su sql_summary/entity_breakdown/...); (b) INSERT di una mention → data_ver cambia → ricalcolo; (c) PUT index-config → config_hash cambia → ricalcolo; (d) parametri diversi (brand/week_start) → chiavi diverse.
- **Brand-ids**: contatore sul resolve (monkeypatch assign_themes) → 2 richieste filtrate = 1 scan; import → nuovo scan.
- **SMOKE POSTGRES** (count/max/query invariati ma da esercitare) + suite piena.
- **Misura live (accettazione)**: su Test01 (~100k): summary 1ª apertura ~Xs → 2ª **<1s**; cambio tab e ritorno <1s; brand attivo 2ª richiesta senza +15s.

## Scope
**In:** classe LruCache + 3 istanze (retro-compat modulo) · chiave `_panel_cache_key` · wrap degli 8 endpoint · cache brand-ids · test + smoke + misura live.
**Fuori:** metrics_daily (milestone C, registrata in roadmap) · cache di peak-summary/ask/export · redis/cache condivisa multi-processo · prefetch frontend · cambi UX.

## Open questions
Nessuna (direzione, endpoint inclusi/esclusi, chiavi e invalidazione decisi col pattern esistente).
