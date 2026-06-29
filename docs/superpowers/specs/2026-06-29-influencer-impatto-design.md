# Metrica influencer per impatto reale — Design (fase 2 #2)

**Data:** 2026-06-29
**Branch:** `influencer-impatto` (off `main` @ 338e15e)

## Goal
Rendere utile il pannello Influencer sostituendo la metrica `influencer_score` di Sprinklr (≈0/null per Instagram) con un **punteggio di impatto** derivato dall'Excel: **audience (base follower) × risonanza (interazioni)**, così emergono gli account che contano davvero (grande audience e/o forte risonanza), non gli account silenziosi né i bucket anonimi.

## Contesto (dati reali, project 44 Sprinklr)
- `influencer_score`: ~0/null sui post Instagram → la metrica attuale rende il pannello inutile.
- `author_followers`: popolato ~30% (Cookist 6,5M, GibelliRoberto 679, molti 0/null; i -1 "sconosciuto" già clampati a 0 nell'indice).
- Interazioni (like+comment+share>0): ~36%.
- Già attivi (mini-ondata precedente): esclusione autori placeholder (`is_placeholder_handle`) e filtro `is_duplicate`/`exclude_spam`.

## Decisioni (brainstorming)
1. **Scope = solo #2** (metrica influencer). #4 (impatto pesato engagement negli indici) = brainstorm separato dopo.
2. **Impatto = composito normalizzato 0-100**: `100 × (0.6·norm(followers) + 0.4·norm(interactions))`, `norm` = min-max sul set di autori. Pesi default **60% audience / 40% risonanza**, FISSI (configurabili = futuro).
3. **Aggregazione per autore**: `followers` = max `author_followers` (clamp ≥0); `interactions` = somma `interactions(row)` (ibrido onda 4); `posts` = volume.
4. **Drop `influencer_score`** dal ranking: un autore entra se ha follower **o** interazioni.

## Approccio architetturale
Riscrivo `top_influencers` (pura + mirror SQL) facendo `GROUP BY author_handle` (colonna piana) per ottenere `max(followers)`, `sum(interactions)`, count, sentiment; poi **normalizzazione + blend + sort in PYTHON** su entrambi i lati → parità byte-identica garantita e nessun rischio GROUP BY Postgres. Riuso `normalize_series` di `indices.py` (gestisce il caso valori tutti-uguali / set singolo). Smoke su Postgres reale obbligatorio (SQLite lassista).

---

## Componenti

### 1. Backend — `top_influencers` (pura + SQL)
- **Pura** (`app/metrics/insights.py`): per ogni autore non-placeholder, accumula `followers_max` (clamp `max(0, author_followers or 0)`), `interactions_sum` (`interactions(row)`), `mentions`, sentiment (pos/neu/neg). Poi: `norm_f = normalize_series([followers_max per autore])`, `norm_i = normalize_series([interactions_sum per autore])` (stesso ordine), `impact = round(100*(0.6*norm_f[i] + 0.4*norm_i[i]), 1)`. `engagement_rate = round(interactions_sum/followers_max, 4)` se `followers_max>0` else `None`. Output per autore: `{author_handle, impact, followers, posts, interactions, engagement_rate, pos, neg, neu}`. Sort `(-impact, -interactions, author_handle)`, top_n.
- **SQL** (`app/metrics/sql_summary.py` `sql_top_influencers`): `GROUP BY author_handle` con `func.max(followers_clamped)`, `func.sum(_INTERACTIONS)`, count, case-sentiment; filtra placeholder in Python post-fetch; poi STESSA normalizzazione/blend/round/sort della pura (riuso `normalize_series`). Reuse `_INTERACTIONS` (espressione interazioni già definita in sql_summary). Clamp follower negativi via `case`/`greatest`-equivalente Postgres-safe (o in Python dopo il fetch del max — preferito per parità).
- Esposto nel payload `sql_summary["top_influencers"]` (chiave invariata).
- Rispetta i filtri condivisi (date/canale/exclude_spam/exclude_duplicates) già threadati nei `conds`/`_fetch_rows`.

### 2. Frontend — pannello `TopInfluencers`
- Interfaccia `InfluencerRow` aggiornata: `{ author_handle: string|null; impact: number; followers: number; posts: number; interactions: number; engagement_rate: number|null; pos: number; neg: number; neu: number }` (sostituisce `influence`/`mentions`).
- `TopInfluencers.tsx`: colonna **Impatto** (0-100, barra proporzionale come ChannelList), + follower (it-IT), post, interazioni, engagement-rate (% o ratio, "—" se null), split sentiment. Titolo "Influencer" invariato.

### 3. Testing
- **Parità pure/SQL** (`test_summary_enrichment.py` o nuovo): oracolo pura su `_fetch_rows`; seed con autori a follower diversi (incl. uno senza follower ma con interazioni, uno con follower senza interazioni, un placeholder escluso) → `sql_summary["top_influencers"] == top_influencers(rows)` byte-identico.
- **Edge normalizzazione**: set con un solo autore / valori tutti uguali → `normalize_series` non divide per zero; impatto deterministico.
- **Smoke Postgres reale** (`localhost:5432`): `sql_summary(db,44,...)["top_influencers"]` ritorna senza errori, impact 0-100, nessun placeholder, ordinato.
- **Frontend** vitest: rendering colonne + build.

---

## Data flow
Filtri condivisi → `_fetch_rows`/`_summary_where` (con exclude_spam/exclude_duplicates) → `sql_top_influencers` (GROUP BY author) → normalizzazione/blend/sort in Python → payload `top_influencers` → pannello. La pura `top_influencers(_fetch_rows(...))` è l'oracolo di parità.

## Error handling / edge cases
- `author_followers` null/negativo → clamp a 0 (audience sconosciuta = 0).
- `normalize_series` su set vuoto/singolo/tutti-uguali → nessuna divisione per zero (riuso helper esistente; valori uguali → norm 0 per tutti, coerente pure/SQL).
- `engagement_rate`: `None` se followers=0 (UI mostra "—").
- Autore con né follower né interazioni → impact 0 → fuori dalla top-N (a meno che tutti a 0 → tie-break su interazioni/handle, deterministico).
- Placeholder esclusi PRIMA della normalizzazione (non inquinano min/max).
- Parità: normalizzazione/blend/round/sort IDENTICI pure↔SQL (entrambi in Python sul risultato del GROUP BY).

## Scope
**In:** riscrittura `top_influencers` (impatto composito 60/40 da follower+interazioni) pure+SQL; pannello frontend aggiornato; parità+smoke Postgres.
**Rimandato:** pesi configurabili da UI; #4 impatto pesato su engagement negli indici (brainstorm separato); geo/demografia, reach-nel-tempo, PPTX (fase 2 arricchimento).

## Open questions
Nessuna (scope, formula, pesi risolti in brainstorming).
