# Milestone C-alfa: temi materializzati + cache Temi + fix pagina Dati — Design

**Data:** 2026-07-07
**Branch:** `milestone-c-alfa` (off `main` @bb03a9d)
**Contesto:** check di velocità completo su Test01 (77k, VM Docker a ~4,8GB). Dashboard core ok (split+cache: ripetute 0,02-0,5s). Restano tre problemi misurati: (1) **sezione Temi 207s→200s** = nessuna cache, 3,5 min a OGNI visita; (2) il **costo dominante trasversale** è il re-match tema→mention (`assign_themes` regex su 77k testi) rifatto da zero in Temi (207s), momentum (297s), theme-network (179s 1ª), idratazione summary-full e peak-detail; (3) **pagina Dati 5,5s** per 50 righe (ORDER BY `published_at DESC NULLS LAST, id DESC` senza indice corrispondente → sort di 77k a ogni pagina; endpoint per il resto pulito, raw non serializzato, payload 0,2MB). Scope deciso dall'utente: **C-alfa = C1+C2+C5**; C3 (metrics_daily) e C4 (dieta memoria+semaforo) = fase C-beta successiva.

## Obiettivo (accettazione live su Test01)
- Sezione Temi: 1ª visita **<10s**, successive **<1s** (oggi 207s/200s).
- Momentum 1ª volta **<15s** (oggi 297s); theme-network 1ª e idratazione summary-full in secondi.
- Pagina Dati **<0,3s** (oggi 5,5s).
- Parità: output IDENTICO byte-per-byte al percorso attuale (il match materializzato È l'output di assign_themes).

## Componenti

### C2 — Tabella `mention_theme` (il pezzo strutturale)
**Modello** (`app/models/mention_theme.py`, tabella `mention_theme`):
```
id            int PK
project_id    int FK projects.id, index
mention_id    int FK mentions.id, index
theme_id      str (Text)         # l'id stringa del tema nel JSON di taxonomy (es. "t1")
tax_ref       int                # ProjectThemes.id della taxonomy usata al popolamento (marker staleness)
```
Indici: `(project_id, theme_id)` e `(mention_id)`. **Migrazione additive** (nuova tabella + indici, NESSUN backfill dentro la migrazione — popolamento lazy, vedi sotto). Prima migrazione con tabella nuova dell'era M5: catena `i9d0e1f2a3b4 → <nuova>`.

**Scritture (3 momenti, stesso oracolo `assign_themes` di oggi):**
1. **Generazione temi** (endpoint generate, dopo il salvataggio della taxonomy): DELETE `mention_theme` del progetto → `assign_themes(rows, taxonomy)` su tutte le righe → bulk insert (batch 1000, pattern `_INSERT_BATCH`) con `tax_ref = max(ProjectThemes.id)` corrente.
2. **Ingest confirm** (DOPO il commit delle mention, accanto a `recompute_duplicates`): se il progetto ha una taxonomy → `assign_themes` SOLO sulle mention appena inserite → append con lo stesso `tax_ref` corrente.
3. **Self-heal pigro** (nel loader, sotto): tabella vuota o `tax_ref` disallineato rispetto a `max(ProjectThemes.id)` → ricalcolo completo + riscrittura (una tantum; niente backfill lungo in alembic, niente downtime).

**Lettura** — helper unico `load_theme_assignments(db, project_id) -> dict[int, list[str]] | None` (in `app/metrics/theme_store.py`, nuovo modulo piccolo):
- `None` se il progetto non ha taxonomy (comportamento attuale invariato: needs_generation).
- Se assignments validi (tax_ref == max ProjectThemes.id): ritorna `{mention_id: [theme_id, ...]}` dalla tabella.
- Se stantii/assenti: self-heal (ricalcola con assign_themes, riscrive, ritorna).

**Consumatori commutati al fast-path** (costruiscono `by_theme` dalla mappa id→temi JOINata alle righe già fetchate, invece di ri-regexare): sezione Temi (`theme_breakdown` path in api/themes), momentum (movers), theme-network, contesto temi del summary full (`_weekly_extremes`/`_sentiment_extremes`/`_top_theme` dove applicabile), peak-detail (interaction/sentiment-peak). **`assign_themes` NON cambia** (resta l'oracolo e il motore di popolamento; è ancora usato live dal filtro brand e dal confronto brand — quelli hanno già la loro cache ids e NON sono in scope).
**Parità per costruzione + guardia**: la tabella è scritta dall'oracolo stesso; il loader verifica `tax_ref` e in caso di dubbio ricalcola. Test di parità full-body per ogni consumer (con-tabella == match-live).

### C1 — Cache sezione Temi
`GET /projects/{id}/themes` entra nel pattern `panels` esistente: chiave `_panel_cache_key(db, "themes", pid, config, <filtri propri dell'endpoint>)` (tax_ver già nella chiave → la rigenerazione invalida; data_ver → l'import invalida). Guardie attuali (404, needs_generation) PRIMA/INVARIATE secondo il pattern consolidato. Drill-down `/themes/{id}/mentions` FUORI (payload di righe, apertura sporadica).

### C5 — Indice per la pagina Dati
Nella STESSA migrazione di C2: indice `ix_mention_project_published_desc` su `(project_id, published_at DESC NULLS LAST, id DESC)` (sintassi Postgres; su SQLite l'ordinamento dell'indice è ignorato senza errori — mirror in `__table_args__` come per il covering index del perf-split). EXPLAIN prima/dopo sul live in fase finishing. Endpoint INVARIATO.

## Error handling / edge cases
- Progetto senza taxonomy → loader `None` → tutti i percorsi come oggi (needs_generation; nessuna riga in mention_theme).
- Rigenerazione temi → DELETE+ripopola in transazione; richieste concorrenti durante → o vedono i vecchi assignments (tax_ref vecchio ma coerente fino al commit) o self-heal dopo; mai stato misto (unica transazione).
- Import senza taxonomy → nessuna scrittura mention_theme (self-heal non serve: tabella coerentemente vuota).
- **Staleness marker (decisione)**: colonna `assignments_data_ver` (nullable, additive, stessa migrazione) su `ProjectThemes` = `count(Mention)` del progetto al momento del popolamento. Il loader considera gli assignments validi SOLO se `tax_ref == max(ProjectThemes.id)` E `assignments_data_ver == count attuale`; altrimenti self-heal. Check O(1), copre anche crash a metà append e import senza append.
- Mention cancellate (delete dataset cascade): FK con `ondelete=CASCADE` su mention_id → righe assignments spariscono col dataset; il count-marker se ne accorge → self-heal.
- SQLite test: tabella/indici funzionano (ordinamento indice ignorato); parità testata su entrambi.

## Testing
- **Migrazione**: catena lineare da `i9d0e1f2a3b4`; upgrade su DB vergine (gate Postgres CI-style).
- **Parità (cuore)**: per Temi/momentum/network/summary-full/peak-detail → risposta con tabella popolata == risposta con tabella droppata forzando il match live (fixture che bypassa/svuota) — full-body.
- **Self-heal**: taxonomy presente + tabella vuota → 1ª richiesta popola (contatore assign_themes: 1) e la 2ª non ricalcola (0); tax_ref stantio → ripopola; count-marker disallineato (mention aggiunta senza append) → ripopola.
- **Incrementale**: confirm con taxonomy → solo le nuove mention abbinate (contatore su assign_themes con subset).
- **Cache Temi**: doppia chiamata → 1 calcolo + full-body identico; rigenerazione temi → ricalcolo (tax_ver).
- **C5**: l'indice esiste post-migrazione (`__table_args__` mirror test come il covering index); EXPLAIN live in finishing.
- **SMOKE POSTGRES obbligatorio** (migrazione + parità + GROUP BY nuovi della lettura assignments).
- **Accettazione live**: numeri dell'Obiettivo, misurati come nel check.

## Scope
**In:** migrazione (mention_theme + colonna marker su ProjectThemes + indice Dati) · theme_store (loader + self-heal + scritture generate/ingest) · switch dei 5 consumer col fast-path · cache endpoint /themes · test parità/self-heal/incrementale/cache · EXPLAIN live.
**Fuori (C-beta):** metrics_daily; dieta memoria wordcloud/entities; semaforo richieste pesanti; drill-down temi in cache; brand/ask/export sui temi materializzati oltre i consumer elencati.

## Open questions
Nessuna (scope C-alfa scelto dall'utente; marker staleness deciso: tax_ref + assignments_data_ver).
