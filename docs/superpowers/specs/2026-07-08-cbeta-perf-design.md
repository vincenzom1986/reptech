# C-beta: ≤15s percepiti ovunque (brand materializzato + dieta colonne + cache warmer) — Design

**Data:** 2026-07-08
**Branch:** `cbeta-perf` (off `main` @56ff28e)
**Contesto:** requisito di prodotto fissato dall'utente dopo l'esperienza live: **nessun caricamento oltre 10-15 secondi**, inteso come *percepito dall'utente* (il ricalcolo una-tantum post-import può avvenire in background). Misure su Test01 (77k) post C-alfa: selezione brand ADM nella Dashboard = **253s** (scan `_resolve_brand_ids` su (id,text): il fetch dei testi da solo è ~96s perché `text` pesa 353MB; la Dashboard spara 4 richieste in parallelo che NON si vedono → scan concorrenti); momentum 1ª **163s** e theme-network 1ª **110s** (il matching è materializzato da C-alfa, il residuo è il fetch di `text` che quei percorsi non usano); Temi 1ª 97s / wordcloud 183s / entities 54s / audience 37s (usano davvero i testi o restano GROUP BY pesanti). Ripetute: <1s ovunque (cache panels). ADM matcha 52.713/77k mention (68%): l'IN-list a valle NON è il problema (0,18-0,40s misurati) — il problema è lo scan.

## Obiettivo (accettazione live su Test01)
- **Cambio brand: mai più scan a richiesta** — <5s in ogni scenario con store valido; il ricalcolo del match avviene SOLO al salvataggio brand / import / self-heal, in background o serializzato.
- **Momentum 1ª: ≤15s** (oggi 163s); **theme-network 1ª (default, senza sottotemi): ≤15s** (oggi 110s) — strutturali, senza cache.
- **Temi / wordcloud / entities / audience**: precalcolati dal warmer dopo import/riavvio/cambio config → percepiti <1s a warm completato; se l'utente arriva prima del warmer vede il caricamento di oggi (raro, una tantum).
- Ripetute <1s ovunque (invariato). Parità: output byte-identico ai percorsi attuali per ogni componente.

## Componente A — Brand materializzato (`mention_brand`)

Pattern IDENTICO a `mention_theme` (C-alfa, collaudato).

**Modello** (`app/models/mention_brand.py`, tabella `mention_brand`):
```
id          int PK
project_id  int FK projects.id, index
mention_id  int FK mentions.id ondelete=CASCADE, index
brand_key   Text   # nome brand strip().lower()
```
UNIQUE `uq_mention_brand_pair (project_id, mention_id, brand_key)`; indice `(project_id, brand_key)`.

**Staleness marker**: 2 colonne nullable su `index_config`: `brands_sig` (sha1 del JSON di `tracked_brands` con sort_keys) e `brand_data_ver` (count(Mention) del progetto al popolamento). Store valido SOLO se `brands_sig == firma attuale` E `brand_data_ver == count attuale`.

**Modulo** `app/metrics/brand_store.py` (mirror di `theme_store.py`):
- `load_brand_ids(db, project_id, brand_name) -> list[int]`: se store valido → `SELECT mention_id FROM mention_brand WHERE project_id=? AND brand_key=?` (52k id <1s); se stantio/assente → self-heal.
- `rebuild_brand_assignments(db, project_id)`: **lock `with_for_update` sulla riga `index_config` + re-check marker** (healer concorrenti serializzano; il 2° è no-op — stesso anti-doppioni di C-alfa, UNIQUE come rete DB). UNA sola scansione per TUTTI i brand insieme: `assign_themes(rows, pseudo_taxonomy)` dove la pseudo-taxonomy ha una voce per brand (`{"id": brand_key, "name": name, "keywords": keywords}`) — l'oracolo resta lo STESSO motore di oggi (parola intera, case-insensitive). DELETE del progetto → bulk insert batch 1000 → aggiorna `brands_sig`+`brand_data_ver` nello stesso commit.
- `append_brand_assignments(db, project_id, dataset_ids)`: al confirm ingest, SOLO sulle nuove mention, tutti i brand, stesso sig; RIFIUTA su marker stantio (il self-heal farà rebuild; mai marker valido con buchi).

**Lettura** — `_resolve_brand_ids` conserva firma, guardie (brand non configurato → 422 PRIMA di tutto) e la cache in-memory `brand_ids`; al miss chiama `load_brand_ids` invece dello scan. **L'architettura id-list a valle è INVARIATA** (nessun cambio ai pannelli/`_summary_where`/`_fetch_rows`).

**Scritture (3 momenti)**: (1) `PUT /index-config` con `tracked_brands` cambiati (firma diversa) → risponde subito e accoda rebuild+warm in background (via warmer, Componente C); (2) ingest confirm → append accanto a `append_assignments`; (3) self-heal pigro nel resolve.

**Parità**: id dalla tabella == id dallo scan live attuale (stesso oracolo per costruzione) — test full-body con store popolato vs scan forzato.

## Componente B — Dieta colonne (momentum + theme-network)

La dieta è UNA sola cosa: **togliere `text` dal fetch dove non serve** (è il 99% del peso: 353MB; le altre colonne sono piccole). Nessuna altra colonna viene toccata.

- **Momentum**: `momentum_kpis` non usa `text`; `theme_movers` usa solo `delta_volume_pct`. Nuovo kwarg `include_diversity: bool = True` su `theme_breakdown` — default invariato → TUTTI i chiamanti attuali byte-identici; con `False` salta l'INTERO blocco diversità (nessun accesso a `row["text"]`; campi `low_diversity=False`/`diversity_reason=""` (gli stessi valori neutri che il blocco produce oggi quando volume<20), che i movers comunque non leggono). L'endpoint momentum fetcha `_MENTION_COLUMNS` meno `text` (entrambe le finestre) e passa `include_diversity=False`. Vincolo: il percorso momentum richiede assignments materializzati; se `load_theme_assignments` restituisse None (senza taxonomy) il percorso è già `needs_generation` (invariato).
- **Theme-network**: `text` serve SOLO ai sottotemi (match keyword). L'endpoint carica PRIMA `load_theme_assignments`; se assignments disponibili E `subnodes=false` → fetch `_NETWORK_COLUMNS` meno `text`; con `subnodes=1` o assignments None → fetch con `text` come oggi (il fallback live di `_match` ha ciò che gli serve).
- **Parità**: risposta full-body identica con/senza dieta (movers non dipendono da diversità; network default non dipende da text quando il matching è materializzato).

## Componente C — Cache warmer

**Modulo** `app/metrics/warmer.py`: UN worker sequenziale (thread daemon + coda; mai warm concorrenti). `enqueue(project_id, reason)` con dedup (progetto già in coda → no-op). Ogni item: apre la sua `SessionLocal`, computa i pannelli nell'ordine `overview → summary lite → summary full → indices → themes → momentum → theme-network → audience → wordcloud → entities` con filtri vuoti (la vista d'ingresso), poi le varianti `overview/lite/full/indices` per OGNI brand tracciato; se il rebuild brand è richiesto (reason=config) lo esegue PRIMA delle varianti brand. Ogni pannello in try/except: errore → log e avanti (mai crash, mai retry).

**Anti-drift endpoint/warmer**: i corpi degli endpoint SCALDATI (overview, summary lite/full, indices, themes, momentum, theme-network, audience, wordcloud, entities) vengono estratti in funzioni `_cached_<panel>(db, project_id, config, <filtri>) -> dict` che incapsulano chiave→get→compute→put (la chiave vive in UN posto solo), usate da ENTRAMBI route e warmer; la route conserva SOLO le guardie (404/formato) prima della chiamata. `interaction-peak`/`sentiment-peak` (week-specific) e `brand-comparison` NON sono scaldati e restano invariati.

**Trigger**: (1) fine ingest confirm (dopo `recompute_duplicates`/`append_assignments`/append brand); (2) `PUT /index-config` (sempre: config nella chiave cache → i pannelli vecchi sono comunque invalidi; se la firma brand è cambiata include il rebuild); (3) **startup** — dopo l'avvio dell'app (lifespan), enqueue di tutti i progetti con ≥1 mention; NON blocca `/ready` né l'avvio. Copre il "riavvio backend svuota le cache in-memory".

## Error handling / edge cases
- Brand non configurato → 422 invariato (guardia prima di store/cache). Progetto senza `tracked_brands` → store vuoto coerente, nessuna scrittura, firma della lista vuota.
- Richieste brand durante un rebuild → self-heal serializzato dal lock (la 1ª paga, le altre riusano il risultato); il warmer normalmente arriva prima.
- Cambio keywords di un brand → firma cambia → store stantio → rebuild (background da PUT o self-heal).
- Import senza brand configurati → nessun append brand. Mention cancellate (delete dataset) → CASCADE + count-marker se ne accorge → self-heal.
- Warmer: qualunque eccezione per-pannello è loggata e non fatale; il thread non muore mai (loop con catch esterno); shutdown pulito non richiesto (daemon).
- SQLite test: tabella/marker/warmer funzionano; smoke Postgres obbligatorio (migrazione + GROUP BY/lock).

## Testing
- **Parità brand (cuore)**: store popolato == scan live forzato, full-body sugli endpoint filtrati; 422 invariato; zero-match → 200 vuoto invariato.
- **Store**: self-heal popola alla 1ª e non ricalcola alla 2ª (contatore su `assign_themes`); firma cambiata → rebuild; count disallineato → rebuild; append incrementale solo su nuove mention; rifiuto append su marker stantio; concorrenza rebuild (2° healer no-op, pattern test C-alfa).
- **Dieta**: momentum e network full-body identici pre/post dieta (fixture con taxonomy+assignments); `include_diversity=True` default byte-identico (parità temi esistente resta verde); network `subnodes=1` invariato con text.
- **Warmer**: dopo `warm_project` l'endpoint corrispondente è cache-hit senza compute (contatore); errore in un pannello non blocca i successivi; dedup coda; trigger PUT/confirm accodano.
- **Migrazione**: catena da `j0e1f2a3b4c5`, upgrade su DB vergine (gate Postgres).
- **SMOKE POSTGRES obbligatorio** + suite intera.
- **Accettazione live**: numeri dell'Obiettivo su Test01 (brand switch, momentum, network, warm post-riavvio).

## Scope
**In:** migrazione (mention_brand + 2 colonne marker su index_config) · brand_store (load/rebuild/append + wiring resolve/PUT/confirm) · dieta text momentum+network (`include_diversity`) · warmer (modulo + refactor `_compute_*` + 3 trigger) · test + smoke + accettazione live.
**Fuori (futuro):** metrics_daily (C3, scala 500k) · single-flight generico su tutti i pannelli · warm di combinazioni di filtri (date/canale) · dieta per Temi/wordcloud/entities (usano davvero i testi) · Redis/persistenza cache cross-processo.

## Open questions
Nessuna (requisito "percepito" scelto dall'utente; approccio 1 approvato; design approvato a sezioni).
