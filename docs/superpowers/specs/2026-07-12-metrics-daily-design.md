# metrics_daily (lite) — Design

**Data:** 2026-07-12
**Branch:** `metrics-daily` (off `main` @2f95de2)
**Contesto:** follow-up #3 di C-beta perf. Il profiling live su Test01 (77k) ha chiarito che il tempo di warm (~6-19min) è dominato da CPU-su-testo *inerente* (tokenizzazione wordcloud ~150s, scan rebuild brand ~190s, temi) — che né la dieta colonne (#2, già fatta) né questo lavoro riducono. Il valore reale di `metrics_daily` è un altro: **le query filtrate ad-hoc** (filtri data/canale che bypassano la cache del warm sul filtro-default) sui pannelli *aggregabili per giorno* passano da secondi a <1s, materializzando l'aggregazione giornaliera che oggi `sql_overview` e il blocco temporale di `sql_summary` calcolano al volo a ogni richiesta.

## Obiettivo
- Pannelli **overview** (KPI totali + sentiment breakdown + channel breakdown) e il **blocco temporale di `sql_summary`** (weekly volume/trend + sentiment-nel-tempo) leggono da una tabella aggregata materializzata quando la richiesta è nello **stato default** (spam esclusi, duplicati esclusi) e **senza brand** → risposta <1s anche su filtri data/canale ad-hoc, invece di scansionare/aggregare le righe grezze.
- **Parità byte-identica** all'output attuale per ogni caso coperto; ogni altro caso (toggle non-default, brand, pannelli non coperti) usa il path live INVARIATO.

## Scope
**In:**
- Tabella `metrics_daily` + colonna marker `index_config.metrics_daily_ver`.
- Modulo `app/metrics/daily_store.py` (`rebuild_metrics_daily`, `load_metrics_daily`, `metrics_daily_ver`).
- Rewiring di `sql_overview` e del blocco temporale di `sql_summary` per leggere da `metrics_daily` nel caso coperto, con fallback live.
- Trigger eager (confirm ingest + fine job sentiment) + self-heal lazy.
- Migrazione additiva; test parità/store/trigger + smoke Postgres.

**Fuori (YAGNI, esplicitamente rimandati):**
- Indici Visibilità/Reputazionale (la normalizzazione `normalize_series` = log1p+min-max ha bisogno della **distribuzione grezza** delle righe, non è sommabile da aggregati giornalieri).
- wordcloud / entities / temi (derivati dal testo, non da aggregati giornalieri).
- `peaks`, top-posts, conversation-types, audience (autori/influencer/domini/media/geo/gender) → restano live/come oggi.
- Varianti per i toggle non-default; filtro brand; aggregazione incrementale per-giorno.

## Componente A — Tabella `metrics_daily`
Una riga per `(project_id, day, channel)`. Pensata come la **materializzazione del GROUP BY giornaliero** che i pannelli coperti già fanno.

Colonne (`app/models/metrics_daily.py`, tabella `metrics_daily`):
```
id                int PK
project_id        int FK projects.id, index
day               Date  NULLABLE     # date(published_at); NULL = mention senza published_at
channel           Text  NULLABLE     # channel grezzo (NULL/"" preservati come oggi)
mention_count     int
pos_count         int                # sentiment > 0.33
neu_count         int                # -0.33 <= sentiment <= 0.33
neg_count         int                # sentiment < -0.33
unk_count         int                # sentiment IS NULL
sent_sum          float              # somma dei sentiment non-NULL (per la media)
sent_cnt          int                # conteggio dei sentiment non-NULL
reach_sum         BIGINT             # somma intera (parità esatta)
engagement_sum    BIGINT
interactions_sum  BIGINT             # stessa definizione ibrida di oggi (vedi §Parità)
```
UNIQUE `uq_metrics_daily_key (project_id, day, channel)`; indice `(project_id, day)`. Popolata **solo per lo stato default**: `WHERE spam IS NOT TRUE AND is_duplicate IS NOT TRUE` (identico ai default `exclude_spam`/`exclude_duplicates`).

**Bucket `day=NULL` (parità):** le mention con `published_at` NULL non hanno giorno. Il path live le include nell'overview no-filtro ma le esclude sotto un filtro-data. Perciò si memorizza un bucket `day=NULL` per esse; la lettura lo **include** quando non c'è filtro-data, lo **esclude** quando c'è (esattamente come il predicato datetime live).

## Componente B — Marker + store (pattern collaudato)
Mirror di `theme_store`/`brand_store` (self-heal con lock + re-check, UNIQUE come rete DB).

- **Marker:** `index_config.metrics_daily_ver` (Integer nullable) = `count(Mention)` del progetto al popolamento. Valido SOLO se `metrics_daily_ver == count attuale`.
  - **Nota mutazione in-place:** il job "calcola sentiment" cambia `sentiment` senza cambiare il count → il marker count NON lo rileverebbe. Gestito **alla fonte**: il rebuild eager a fine job sentiment (Componente C) rinfresca gli aggregati; il marker count copre i casi mai-popolato/ingest.
- **Modulo `app/metrics/daily_store.py`:**
  - `metrics_daily_ver_value(db, project_id) -> int` (= count Mention).
  - `rebuild_metrics_daily(db, project_id)`: `with_for_update` sulla riga `index_config` + re-check marker (healer concorrenti serializzano, 2° = no-op); `DELETE FROM metrics_daily WHERE project_id=?`; una `INSERT ... SELECT` con `GROUP BY date(published_at), channel` su `WHERE project_id=? AND spam IS NOT TRUE AND is_duplicate IS NOT TRUE`, calcolando le misure; aggiorna `metrics_daily_ver` nello stesso commit.
  - `load_metrics_daily(db, project_id) -> list[Row]`: se marker stantio/assente → `rebuild_metrics_daily`; ritorna le righe del progetto. (Le letture filtrano/sommano in Python o via query parametrica — vedi Componente D.)

## Componente C — Trigger
1. **Confirm ingest** (`app/api/ingest.py`): dopo `append_brand_assignments`, `rebuild_metrics_daily(db, project_id)` (accanto agli altri rebuild post-commit).
2. **Fine job sentiment** (`app/api/sentiment.py`): dove già si fa il clear delle 3 cache, aggiungere `rebuild_metrics_daily` (gestisce la mutazione sentiment in-place).
3. **Self-heal lazy:** dentro `load_metrics_daily` al miss del marker.

Ogni rebuild è un GROUP BY SQL (secondi anche su 77k), idempotente (no-op se marker valido).

## Componente D — Letture (parità SACRA)
Gate comune: si legge da `metrics_daily` **iff** `exclude_spam is True AND exclude_duplicates is True AND ids is None` (no brand). Altrimenti → path live attuale, byte-identico (nessun cambiamento).

- **`sql_overview`:** invece del GROUP BY live, `load_metrics_daily` + somma le righe nel range:
  - `total_mentions/reach/engagement/interactions` = somma (interi → esatto).
  - `sentiment_breakdown` = somma `pos/neu/neg/unk` (interi → esatto).
  - `channel_breakdown` = GROUP BY `channel` sulle righe filtrate (volume + bucket sentiment per canale).
  - Filtro data → seleziona `day` nel range (bucket NULL escluso); filtro canale → `channel==channel` (bucket NULL-day incluso se non c'è filtro-data).
- **Blocco temporale di `sql_summary`** (i bucket per-giorno `{date, vol, sent_sum, sent_cnt, pos, neg, neu, inter}` → weekly volume/trend + `sentiment_over_time`): i bucket giornalieri vengono da `metrics_daily` (sommando i canali per giorno) invece che dal GROUP BY live. Il resto di `sql_summary` (peaks, conversation_types, top-posts, extremes, audience se richiesta) è INVARIATO.

**Parità byte-identica — punti critici:**
- Misure intere sommate come interi → identiche al `SUM` live. L'unica misura float è `sent_sum`, usata solo in `round(sent_sum/sent_cnt, 4)` (media sentiment nel blocco temporale) → il `round(4)` assorbe l'ULP; overview non usa medie float.
- Le **soglie sentiment** e la definizione di `interactions` nella INSERT...SELECT devono essere **byte-identiche** a quelle del path live (`_bucket_sentiment`/`case` a >0.33/<-0.33/NULL; `interactions` ibrido come oggi).
- Il **boundary del filtro-data** letto da `metrics_daily` deve riprodurre esattamente il predicato datetime live (un test parità con filtro-data lo pinna).
- Postgres severo su GROUP BY/tipi → **smoke Postgres obbligatorio** (SQLite non cattura i bug GROUP BY/boolean Postgres-only).

## Error handling / edge cases
- Marker stantio/assente → self-heal (rebuild) alla lettura; migrazione fresca → primo load ricostruisce.
- Progetto senza mention → tabella vuota, letture ritornano zeri coerenti col path live.
- `published_at` NULL → bucket `day=NULL` (vedi §A). `channel` NULL/"" → preservato come oggi.
- Rebuild concorrente (ingest+enrich+self-heal) → serializzati dal lock `with_for_update` sulla riga `index_config` + re-check; UNIQUE come rete DB.
- Rebuild fallito a fine enrich → loggato; il prossimo ingest/self-heal ricostruisce (accettato: la mutazione sentiment è l'unico path in-place ed è raro che il GROUP BY fallisca).

## Testing
- **Parità (cuore):** `sql_overview` e `sql_summary` (blocco temporale) da `metrics_daily` == path live, full-body, su: default no-filtro, filtro-data, filtro-canale, data+canale. Include il caso `published_at` NULL (bucket) e canali misti.
- **Fallback:** toggle non-default (`exclude_spam=False` e/o `exclude_duplicates=False`) e brand → path live invariato (byte-identico al comportamento pre-metrics_daily).
- **Store:** self-heal popola alla 1ª e non ricostruisce alla 2ª (contatore); count cambiato → rebuild; rebuild concorrente 2°=no-op; UNIQUE blocca doppioni.
- **Trigger:** confirm ingest e fine job sentiment invocano `rebuild_metrics_daily`.
- **Migrazione:** catena dalla head attuale, upgrade su DB vergine.
- **SMOKE POSTGRES obbligatorio** + suite intera. Verifica pre-merge su Postgres throwaway :5544 (MAI il DB reale).
- **Accettazione live Test01:** overview/summary con filtro-data ad-hoc <1s post-rebuild; parità visiva col path live.

## Open questions
Nessuna (scope lite, toggle=solo-default, freschezza=eager+self-heal, granularità=progetto/giorno/canale, bucket NULL per parità — tutti approvati in brainstorming).
