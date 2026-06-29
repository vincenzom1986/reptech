# Qualità autori & impatto — Design (mini-ondata 1+3)

**Data:** 2026-06-29
**Branch:** `qualita-autori-impatto` (off `main` @ 8911141)

## Goal
Evitare che (a) gli "autori" placeholder anonimizzati e (b) i post promozionali spammati dallo stesso autore inquinino le viste autore/influencer e gonfino volume/impatto/temi — restando ancorati ai dati dell'Excel (Sprinklr/Brandwatch). Vincoli prodotto: numeri sempre dal backend mai dall'LLM; funzioni pure + **parità pure/SQL** (con **smoke su Postgres**, perché SQLite non cattura la severità del GROUP BY); performante su ~57k; app live :5200 → backend container :8002 → DB reale :5432.

## Contesto (dati reali, project 44 Sprinklr)
- **"Instagram User" è irriducibilmente anonimo**: 27.180 righe condividono UN solo `SenderUserId`, un solo screen name, 0 follower, nessun link profilo → nessuna informazione per pesarli come autori distinti. Idem "Facebook User", "Anonymous", vuoto. (I **canali** Instagram/Facebook restano dati reali e preziosi: si esclude solo l'AUTORE placeholder dal ranking autori.)
- **Spam promo single-autore**: "da oltre 8 anni BIOFFICINA MIRANDOLA…" = **335 copie, 1 autore, 0 interazioni**; "📌 Consulta i dettagli…" = 197 copie, 1 autore. Gonfiano volume/temi.
- **Amplificazione multi-autore (da PRESERVARE)**: "RT @… " = 300 copie ma **300 autori distinti** → segnale reale, non spam.

## Decisioni (brainstorming)
1. **Scope = 1+3** (esclusione autori placeholder + anti-inflazione duplicati). Rimandati: #2 metrica influencer da follower base, #4 impatto pesato su engagement.
2. **Duplicati = toggle "Escludi promo/duplicati", default ON**, che **collassa** i cluster duplicati single-autore a 1 occorrenza nelle metriche; disattivabile per vedere il grezzo.
3. **Placeholder**: esclusi SOLO dalle viste autore/influencer; canali/volume/sentiment/temi intatti.

## Approccio architetturale
Colonna derivata **`is_duplicate`** (boolean su `Mention`), come `post_type`/`spam`: il toggle riusa **identico** il meccanismo di `exclude_spam` (filtro `is_duplicate IS NOT TRUE`) → threading e parità pure/SQL banali. *(Alternativa scartata: rilevamento dinamico a query-time con window function → costoso su ~57k e parità difficile.)*

---

## Componenti

### 1. Esclusione autori placeholder (#1)
- Costante `_PLACEHOLDER_HANDLES` (set, confronto case-insensitive su `.strip().lower()`): `instagram user, facebook user, twitter user, x user, linkedin user, youtube user, tiktok user, reddit user, pinterest user, anonymous` + vuoto/`None` + `(sconosciuto)`. (Lista esplicita, non regex `\w+ User`, per evitare falsi positivi su handle reali.)
- Helper puro `is_placeholder_handle(h) -> bool`.
- Applicato SOLO in `top_influencers` e `enriched_top_authors` (pure in `insights.py` + mirror SQL in `sql_summary.py`): le righe con handle placeholder NON entrano nel ranking autori. Le altre aggregazioni (volume, channel_breakdown, sentiment, conversation_types, temi) restano invariate.
- **NB Postgres**: il filtro SQL deve essere `lower(trim(author_handle)) NOT IN (...)` con OR per NULL/empty, espresso in modo Postgres-valido; o (preferito, per parità garantita) fetch dei gruppi e filtro/ri-aggregazione del placeholder in Python come fatto per domain/media.

### 2. Rilevamento duplicati promo single-autore (`is_duplicate`)
- Nuova colonna `Mention.is_duplicate: bool | None` (default None). **NON** in `FIELD_TYPES` (derivata, non mappabile — come `post_type`).
- Funzione pura `mark_duplicates(rows, min_cluster=5) -> dict[int, bool]` (o lista flag): raggruppa per chiave `(author_handle, _norm_text(text))` [riuso `_norm_text` dei temi]; per ogni cluster con `count >= min_cluster`, marca `True` **tutte le occorrenze tranne la prima** (ordine per `id`); tutte le altre `False`. Righe con testo vuoto → mai marcate. I duplicati **multi-autore** (stesso testo, autori diversi) cadono in cluster separati di size 1 → mai marcati (amplificazione preservata). Soglia default **5**.
- **Calcolo**: (a) all'ingest, sul `confirm`, ricalcolo `is_duplicate` per l'intero progetto (GROUP BY author+text è economico) → UPDATE; (b) **backfill** per i dati esistenti via migrazione.
- **Limite noto** (documentato): per autori anonimizzati (es. "Instagram User") testi identici sotto lo stesso bucket vengono collassati anche se in teoria potrebbero essere persone diverse anonimizzate; per i contenuti promo (caso d'uso) è corretto, ed è disattivabile col toggle. La cosa NON tocca il caso RT (su Twitter gli autori sono nominali → cluster distinti).

### 3. Toggle "Escludi promo/duplicati" (#3)
- `exclude_duplicates: bool` (default **true**), threadato come `exclude_spam` (Task precedente): `_summary_where`/`_fetch_rows` aggiungono `Mention.is_duplicate.isnot(True)` quando true; propagato a `sql_summary`, `sql_indices` (×2 finestre), wordcloud, temi (generate/get/prev/mentions). Funzioni pure equivalenti filtrano `r.get("is_duplicate") is not True` per parità.
- Endpoint analytics/temi: `exclude_duplicates: bool = Query(True)`. Frontend: secondo toggle "Escludi promo/duplicati" accanto a "Escludi spam" in `Filters`; `AnalyticsFilters.exclude_duplicates` + serializzato in `qs` solo quando `=== false`.
- Con ON: il cluster BIOFFICINA (335) conta **1** in volume/impatto/temi; "Instagram User" sparisce dal ranking influencer; RT multi-autore invariati.

### 4. Migrazione + backfill
- Migrazione Alembic additiva (down_revision = head corrente `2720445a84fe`): `ADD COLUMN is_duplicate BOOLEAN` (nullable) + backfill che, per ogni progetto, esegue `mark_duplicates` sulle sue mention (legge id/author_handle/text dalla tabella, non dal raw) e popola la colonna. Idempotente (ricalcolo deterministico). down = `DROP COLUMN`.
- Helper backfill in `migrations_support.py`, puro/SQLite-testabile.

---

## Data flow
Ingest (futuro): confirm → inserimento → ricalcolo `is_duplicate` per il progetto. Esistenti: migrazione + backfill. Analytics: filtri condivisi (data/canale/exclude_spam/**exclude_duplicates**) → `_fetch_rows`/`_summary_where` (con `is_duplicate IS NOT TRUE`) → pure/SQL. Ranking autori: `top_influencers`/`enriched_top_authors` escludono i placeholder handle. Temi: rows filtrate (no duplicati) → sample/assegnazione.

## Error handling / edge cases
- `is_duplicate` NULL (dati non ricalcolati) → trattato come non-duplicato (`IS NOT TRUE`): nessuna riga persa.
- Cluster < soglia → nessuna marcatura (post legittimamente simili non penalizzati).
- Multi-autore stesso testo → cluster size 1 per autore → mai marcato (RT/amplificazione preservata).
- Placeholder handle: escluso SOLO da ranking autori; i suoi post restano in volume/canali/sentiment/temi.
- Parità: ogni aggregazione modificata (autori filtrati, filtro duplicati) ha test pure-vs-SQL **+ smoke su Postgres**.

## Scope
**In:** colonna `is_duplicate` + `mark_duplicates` + ricalcolo ingest + migrazione/backfill; toggle `exclude_duplicates` globale; esclusione placeholder da `top_influencers`/`enriched_top_authors`; due toggle nel frontend.
**Rimandato:** #2 metrica influencer da follower base (impatto=reach×risonanza, engagement-rate); #4 impatto pesato su engagement; soglia `min_cluster` configurabile da UI; owned-vs-earned.

## Open questions
Nessuna (scope, meccanismo duplicati, default risolti in brainstorming).
