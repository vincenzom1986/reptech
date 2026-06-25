# Perf `/analytics/summary` lato SQL

**Data:** 2026-06-25
**Branch previsto:** `perf-summary-sql` (off `main` @ `8d2d1d7`)
**Stato:** design approvato in brainstorm, in attesa di review utente → piano

## 1. Obiettivo e scope

`GET /projects/{id}/analytics/summary` oggi materializza **tutte** le righe filtrate (fino a ~57k) in dict Python via `_fetch_rows`, poi esegue 6 funzioni pure in memoria (`summarize`, `weekly_volume`, `detect_peaks`, `sentiment_over_time`, `enriched_top_authors`, `post_type_breakdown`). Costo misurato: **~21s su 57k** (collo di bottiglia: trasferimento di ~1M celle + costruzione di 57k dict + 6 iterazioni Python).

Questa onda sostituisce — **solo per questo endpoint** — quel percorso con **poche query GROUP BY** che restituiscono insiemi piccoli (Postgres aggrega in C con gli indici). **L'output JSON resta identico** (il frontend ne dipende). Atteso: ~21s → sub-secondo/pochi secondi.

**In scope:** nuovo modulo `app/metrics/sql_summary.py`; `analytics_summary` lo usa al posto di `_fetch_rows`+funzioni pure; test di parità (SQLite unit + Postgres reale in e2e).

**Fuori scope:** `/analytics/indices`, `/analytics/wordcloud`, export, ask, temi (restano sulle funzioni pure). Tabelle precalcolate (`metrics_daily`). Cambi all'output JSON.

**Decisioni (brainstorm):** ambito solo `summary`; **GROUP BY on-the-fly** (no tabella, rispetta i filtri, no staleness); parità testata **SQLite (unit) + Postgres reale (e2e)**.

## 2. Principio anti-divergenza (cuore del design)

> **SQL aggrega grezzo; Python formatta identico.** Le query eseguono solo `COUNT`/`SUM`/`CASE`/`GROUP BY` e ritornano insiemi piccoli. Un sottile layer Python applica **gli stessi** arrotondamenti, ordinamenti+tie-break, slicing `[:N]` e il rollup giorno→settimana delle funzioni pure, **riusando** gli helper esistenti (`_bucket_sentiment`, `week_start`, e le identiche chiavi di sort). Conseguenza: rounding e ordinamenti **non possono divergere** tra Postgres e SQLite, perché avvengono in Python sugli aggregati piccoli; in SQL restano solo operazioni esatte (conteggi, somme, confronti di soglia).

## 3. Le query (`app/metrics/sql_summary.py`)

Funzione `sql_summary(db, project_id, frm, to, channel, config) -> dict` che ritorna lo **stesso** dict costruito oggi dall'endpoint (chiavi di `summarize` + `weekly_trend`/`peaks`/`sentiment_over_time`/`top_authors_enriched`/`conversation_types`). Un helper privato costruisce la clausola `WHERE` condivisa (project_id + from/to su `published_at` in UTC + channel), identica a `_fetch_rows`.

| # | Query (GROUP BY) | Produce | Note parità |
|---|---|---|---|
| 1 | scalari + sentiment, 1 riga | `total_mentions/reach/engagement/interactions`, `sentiment_breakdown{pos,neu,neg,unknown}` | `interactions` = `CASE WHEN (likes IS NOT NULL OR comments IS NOT NULL OR shares IS NOT NULL) THEN coalesce(likes,0)+coalesce(comments,0)+coalesce(shares,0) ELSE coalesce(engagement,0) END`; `total_reach` = `SUM(trunc(coalesce(reach,0)))` (troncamento per-riga come `int()`, **non** CAST che arrotonda); i `round()` finali in Python |
| 2 | per **giorno UTC** | base temporale: per giorno `volume`, `sum(sentiment)`, `count(sentiment)`, conteggi pos/neu/neg | da qui in Python: `trend` (giornaliero {date,volume,avg_sentiment}), `weekly_trend` e `sentiment_over_time` (rollup a settimana via `week_start`), `peaks` (`detect_peaks` sulla serie settimanale). Estrazione del giorno UTC **dialect-aware** (ramo SQLite vs Postgres `AT TIME ZONE 'UTC'`, scelto da `db.bind.dialect.name`); **nessun** `date_trunc('week')` (la settimana si calcola in Python) |
| 3 | GROUP BY `channel` | `channel_breakdown` [{channel,volume}] | sort `(-volume, str(channel))` in Python |
| 4 | GROUP BY `author_handle` | `top_authors` (summarize) [{author_handle,volume,reach}] | esclude handle NULL; sort `(-reach,-volume)`, `[:10]` in Python |
| 5 | GROUP BY `author_handle` | `top_authors_enriched` [{author_handle,mentions,pos,neg,neu,interactions_avg}] | esclude handle NULL; `int_sum` somma ibrido; `interactions_avg` arrotondato in Python come la funzione pura; sort `(-neg,-mentions)`, `[:10]` |
| 6 | GROUP BY `post_type` | `conversation_types` (`post_type_breakdown`) [{post_type,volume,share,sentiment_split,interactions…}] | `share` e round in Python; struttura identica alla funzione pura |
| 7 | `ORDER BY reach DESC, engagement DESC LIMIT 10` | `top_posts` (righe individuali: id/author/text/reach/engagement/likes/published_at) | non è un aggregato: top-10 righe; tie-break identici |

`published_at` ritorna come stringa ISO (come oggi). Le soglie sentiment restano `>0.33` → positive, `<-0.33` → negative, `NULL` → unknown, altrimenti neutral (in `CASE` per i conteggi: confronti esatti, nessun rounding).

## 4. Endpoint

`analytics_summary` (in `app/api/analytics.py`) chiama `sql_summary(db, project_id, frm, to, channel, config)` invece di `_fetch_rows` + le 6 funzioni. Nessun'altra modifica all'endpoint; `peak_sensitivity` continua a essere letto da `config` e passato a `detect_peaks` dentro `sql_summary`. **Le funzioni pure restano intatte** (`summarize`/`weekly_volume`/`detect_peaks`/`sentiment_over_time`/`enriched_top_authors`/`post_type_breakdown`/`interactions`/`_bucket_sentiment`/`week_start`): le usano export PPTX/Excel, `digest`, `ask`, `indices`, e sono l'**oracolo** dei test.

## 5. Testing

- **Backend pytest (SQLite, unit di parità)** — `sql_summary(db, …)` confrontato **campo-per-campo** con il dict costruito via le funzioni pure su `_fetch_rows` sullo **stesso** dataset seminato. Casi: dataset misto (più canali/giorni/settimane/autori/post_type), **0 righe**, `sentiment` None (bucket unknown + avg_sentiment None), componenti interazioni misti (alcune righe con likes/comments/shares, altre solo `engagement` → ibrido), filtri `from/to/channel`. La query SQL gira anche su SQLite: i costrutti sono portabili (count/sum/CASE/coalesce/trunc/group-by) e l'unico pezzo dialect-aware (estrazione giorno UTC) ha un ramo SQLite; la settimana è in Python. NB: l'unit su SQLite esercita il ramo SQLite, la parità sul ramo Postgres è coperta dall'e2e.
- **Parità su Postgres reale (e2e/verify)** — stesso confronto `sql_summary` vs funzioni pure su un dataset seminato nel container Postgres (cattura divergenze dialetto/fuso che SQLite non vede), + misura del **tempo reale** su project 3 (57k) prima/dopo (atteso: da ~21s a pochi secondi) e verifica che il JSON sia identico a quello salvato dal vecchio percorso.

## 6. Note di metodo / rischi

- **Parità sentinella:** soglie sentiment, ibrido interazioni, `trunc` per-riga su `reach`, `round()` in Python, tie-break di sort, **data UTC** (non fuso sessione del DB). Tutti coperti dai test di parità; il principio §2 li tiene in Python dove possibile.
- **Indice composito `(project_id, published_at)`:** valutato in e2e. Il collo di bottiglia attuale è la materializzazione Python, non la query; lo si aggiunge (migrazione) **solo se** la misura mostra che la query stessa è lenta — niente over-engineering preventivo.
- **Atomicità output:** un eventuale errore SQL lascia l'endpoint a ritornare 500 come oggi; nessuno stato scritto (sola lettura).
- **Manutenzione doppia logica:** `sql_summary` duplica la *semantica* delle funzioni pure; i test di parità sono la guardia anti-drift. Se in futuro cambia una soglia/struttura, va aggiornata in entrambi e il test di parità lo impone.

## 7. Riuso esistente

- `_bucket_sentiment`/`interactions`/`week_start`/`detect_peaks` (`app/metrics/*`) → riusati nel layer Python di `sql_summary` per garantire parità (rollup settimana, peaks, bucket).
- `Mention` (colonne + indici esistenti su project_id/channel/published_at) → query.
- `_get_or_seed_config`/`_require_project` (`app/api/analytics.py`) → invariati nell'endpoint.
- funzioni pure → oracolo dei test (e ancora usate da export/ask/indices/digest).
