# Research.Insight — M3 Design / Spec: Dashboard analytics + indici proprietari

- **Data:** 2026-06-22
- **Stato:** Approvato (design validato con l'utente in brainstorming)
- **Milestone:** M3 — analytics + indici (parte trasversale §7/§8 dello spec di design del 2026-06-21)
- **Spec padre:** `docs/superpowers/specs/2026-06-21-research-insight-design.md`
- **Base di partenza:** M1 (walking skeleton) + M2 (motore di normalizzazione) sul branch `m2-normalization-engine`.

---

## 1. Obiettivo

Trasformare le mentions normalizzate (output di M2) da **tabella grezza** a **insight leggibile**: una dashboard interattiva con volumi/trend, sentiment, breakdown per canale, top post/autori, e i **due indici proprietari** (Visibilità, Impatto Reputazionale). Motivazione esplicita dell'utente: oggi l'output "non dice molto" — M3 deve renderlo immediatamente comprensibile e azionabile.

### 1.1 In scope (M3)
- **Dashboard** React (Recharts) per progetto: trend volume nel tempo, breakdown sentiment, breakdown per canale, top autori, top post, due card indice; filtri per **intervallo date** e **canale**.
- **Indici proprietari** (§7): Indice di **Visibilità** (0–100) e Indice di **Impatto Reputazionale** (−100…+100), calcolati on-the-fly, normalizzati **sul solo progetto corrente**, con **trasparenza** (base di normalizzazione e fallback documentati nella risposta).
- **`index_config`** per progetto: pesi/opzioni con i default dello spec, **modificabili da un pannello** → ricalcolo.
- **Aggregazioni on-the-fly via SQL** (`GROUP BY`), nessuna `metrics_daily` né job async.

### 1.2 Rimandato (M4 / milestone successivi)
- Export Excel/CSV e slide PPTX; AI insight; ask-your-data (→ **M4 "output"**).
- Benchmarking / competitor (comparison set multi-brand).
- `metrics_daily`, caching materializzato, job async, enrichment lingua/sentiment.
- **Auth, multi-tenancy, billing** → milestone dedicato di productization (vedi §9).

---

## 2. Direzione di prodotto (forward-looking)

Research.Insight nasce come **strumento interno** ma dovrà poi essere **venduto all'esterno** come prodotto commerciale. **Decisione per M3:** resta a uso **interno single-user**; non costruiamo ora auth/multi-tenancy/billing (YAGNI), ma adottiamo scelte che **non chiudono le porte** alla productization:

- Tutto rigorosamente **scoped per `project_id`** (già vero per mentions/datasets; lo è anche `index_config` e ogni endpoint analytics).
- Moduli ben delimitati e interfacce chiare (il calcolo indici è puro e isolato; le aggregazioni stanno dietro endpoint dedicati).
- Nessuna assunzione single-user **cablata** nella logica di dominio.
- Criterio di design ricorrente: *"si potrebbe stratificare in un SaaS multi-tenant in futuro senza riscrivere?"*

Auth + organizzazioni/tenant + isolamento dati per cliente saranno un milestone esplicito (es. **M5 "productization"**) quando si punterà al lancio esterno.

---

## 3. Architettura backend

### 3.1 Modulo indici (puro, TDD) — `backend/app/metrics/indices.py`
Funzioni pure (input → output deterministico), unit-testabili senza DB.

- `DEFAULT_INDEX_CONFIG: dict` — i default dello spec:
  ```python
  {
    "visibility_weights": {"reach": 0.40, "volume": 0.25, "audience": 0.20, "amplification": 0.15},
    "use_engagement_fallback": True,   # peso reputazionale: usa engagement se reach manca
    "authority_weighting": True,       # pesa per authority = log1p(follower)
  }
  ```
- `normalize_series(values: list[float]) -> list[float]` — `log1p` + min-max in [0,1]. Edge: se `max == min`, ritorna `1.0` per ogni valore > 0 e `0.0` per gli zeri (serie costante = "piena presenza"; documentato).
- `authority(followers: float | None, max_log_followers: float, enabled: bool) -> float` — se `enabled` e `max_log_followers > 0`: `0.5 + (log1p(followers or 0) / max_log_followers)`, clampato a `[0.5, 1.5]`; altrimenti `1.0`.
- `visibility_index(daily_components, weights) -> {value: float, series: [{date, value}]}` — per ogni componente costruisce la serie giornaliera (reach=Σreach, volume=conteggio, audience=Σfollower, amplification=Σshare), la normalizza con `normalize_series`, poi per ogni giorno `index_d = 100 * Σ w_i * norm_i(d)`; `value` = media dei `index_d` sul periodo. È una misura **relativa nel periodo selezionato**.
- `reputational_impact_index(mentions, config) -> {value: float, series: [{date, value}], coverage: float, fallbacks: list[str]}` — su mentions con `sentiment` non nullo: `weight_m = base_m * authority_m` con `base_m = reach_m` (fallback `engagement_m` se reach manca e `use_engagement_fallback`; altrimenti `1.0`); `value = 100 * Σ(sentiment_m * weight_m) / Σ(weight_m)`. `series` = stesso calcolo per giorno. `coverage` = frazione di mentions del set con sentiment presente. `fallbacks` documenta gli scostamenti (es. "engagement usato per N righe senza reach", "authority neutra: nessun dato follower").

### 3.2 Modello — `backend/app/models/index_config.py`
`IndexConfig(id, project_id FK unique, config JSON, created_at, updated_at)`. `config` contiene la struttura di `DEFAULT_INDEX_CONFIG`. Tipi portabili (`JSON`, non `JSONB`).

### 3.3 API — `backend/app/api/analytics.py`
Tutti gli endpoint accettano filtri opzionali `from` (date), `to` (date), `channel` (str), e validano l'esistenza del progetto (404 altrimenti).

- `GET /projects/{project_id}/analytics/summary` → aggregazioni SQL:
  ```json
  {
    "total_mentions": int, "total_reach": int, "total_engagement": float,
    "sentiment_breakdown": {"positive": int, "neutral": int, "negative": int, "unknown": int},
    "trend": [{"date": "YYYY-MM-DD", "volume": int, "avg_sentiment": float|null}],
    "channel_breakdown": [{"channel": str|null, "volume": int}],
    "top_authors": [{"author_handle": str|null, "volume": int, "reach": int}],
    "top_posts": [{"id": int, "author_handle": str|null, "text": str|null, "reach": int|null, "engagement": float|null, "likes": int|null, "published_at": str|null}]
  }
  ```
  Soglie sentiment: `positive` se `sentiment > 0.33`, `negative` se `< -0.33`, `neutral` se in mezzo, `unknown` se `null`. `top_authors`/`top_posts` limitati (default 10), ordinati per reach poi volume/engagement.
- `GET /projects/{project_id}/analytics/indices` → usa `index_config` del progetto (default se assente) e i moduli §3.1:
  ```json
  {
    "visibility": {"value": float, "series": [...], "weights": {...}, "basis": "min-max giornaliero nel periodo"},
    "reputational_impact": {"value": float, "series": [...], "coverage": float, "fallbacks": [...]},
    "insufficient_data": bool
  }
  ```
  `insufficient_data=true` se < 1 mention nel set (o un solo bucket temporale → il trend di Visibilità è degenerato, segnalato).
- `GET /projects/{project_id}/index-config` → ritorna la config del progetto, **inizializzandola con i default** se non esiste.
- `PUT /projects/{project_id}/index-config` → valida (pesi Visibilità sommano ~1.0 con tolleranza; booleani) e salva.

### 3.4 Migration
Additiva: crea `index_config`; aggiunge un **indice composito** su `mentions(project_id, published_at, channel)` per le aggregazioni filtrate. `down_revision` = head M2.

---

## 4. Frontend (Recharts)

### 4.1 Dipendenza
Aggiunge `recharts` a `frontend/package.json`.

### 4.2 Layout (due tab per progetto)
`App.tsx`: con un progetto selezionato, due tab — **"Dati"** (l'attuale upload + tabella mentions) e **"Dashboard"** (nuova). Default sul tab Dati; il tab Dashboard è abilitato quando il progetto ha mentions.

### 4.3 Componenti — `frontend/src/components/dashboard/`
- `Dashboard.tsx` — orchestratore: barra filtri (date range, select canale) + griglia delle viste; carica `summary` e `indices` all'apertura e a ogni cambio filtro.
- `Filters.tsx` — input `from`/`to` (date) e select canale (popolato dai canali presenti).
- `IndexCard.tsx` — card per un indice: valore grande, mini-sparkline della `series`, breakdown componenti/coverage, tooltip di trasparenza (base + fallback).
- `TrendChart.tsx` — line chart volume/giorno (overlay sentiment medio opzionale).
- `SentimentChart.tsx` — barre/donut del breakdown sentiment.
- `ChannelChart.tsx` — barre orizzontali volume per canale.
- `TopList.tsx` — tabella riutilizzabile per top autori e top post.
- `IndexSettings.tsx` — pannello "Impostazioni indici": form sui pesi/opzioni (`index_config`), `PUT` → ricalcolo indici.

### 4.4 `api.ts`
Aggiunge tipi e funzioni: `getAnalyticsSummary(projectId, filters)`, `getIndices(projectId, filters)`, `getIndexConfig(projectId)`, `updateIndexConfig(projectId, config)`; tipi `AnalyticsSummary`, `IndicesResult`, `IndexConfig`, `AnalyticsFilters`.

---

## 5. Data flow

```
Mentions (M2) ──GET summary (SQL GROUP BY, filtrato)──> trend/sentiment/canali/top ──> grafici
              ──GET indices (fetch colonne numeriche, calcolo puro §3.1)──> Visibilità + Impatto ──> IndexCard
index_config (default→DB, editabile) ──> parametrizza il calcolo indici
Filtri (date/canale) ──> riconducono entrambe le chiamate ──> dashboard si aggiorna
```

---

## 6. Gestione errori / edge case

- **Progetto vuoto / nessuna mention nel range** → summary ritorna zeri/array vuoti; la dashboard mostra empty state ("nessun dato per i filtri"); indici `insufficient_data=true`.
- **reach/follower mancanti** → Visibilità: componenti assenti contano come 0; Impatto Reputazionale: fallback a `engagement`, authority neutra → flag in `fallbacks`, mostrato nel tooltip della card.
- **sentiment mancante** → escluso dall'Impatto Reputazionale; `coverage` mostrata; se copertura 0% → indice reputazionale "dati insufficienti".
- **Un solo bucket temporale** → la normalizzazione min-max è degenerata; il valore di Visibilità è segnalato come poco significativo (serve un range temporale).
- **`PUT index-config` non valido** (pesi non ~1.0) → 422 con messaggio chiaro; nessuna scrittura.

---

## 7. Testing

- **pytest (TDD sui moduli puri):**
  - `indices.py`: `normalize_series` (caso normale, serie costante, zeri, valore singolo); `authority` (con/senza follower, weighting off); `visibility_index` con componenti giornalieri noti → valore/serie attesi; `reputational_impact_index` con mentions note → valore, coverage e fallback attesi (inclusi reach-mancante→engagement e sentiment-mancante escluso).
  - **API analytics** (integration, SQLite, dati seed): `summary` (sentiment buckets, trend per giorno, channel breakdown, top, filtri date/canale); `indices` (numeri attesi su dataset noto, `insufficient_data`); `index-config` GET (seeding default) + PUT (validazione pesi).
- **Vitest (frontend):** funzioni `api.ts`; un helper puro di trasformazione dati per i grafici (es. mapping `summary.trend` → dati Recharts).
- **Verifica e2e (Playwright):** importa un CSV (riuso flusso M2) → apri tab **Dashboard** → grafici + due card indice renderizzati → modifica un peso in "Impostazioni indici" → l'indice di Visibilità si aggiorna. Porte alternative (≠ 5173) come da prassi.

---

## 8. Struttura file (delta)

```
backend/app/
├── metrics/
│   ├── __init__.py
│   └── indices.py            # nuovo: calcolo puro indici + normalizzazione
├── models/
│   └── index_config.py       # nuovo
├── schemas/
│   └── analytics.py          # nuovo: summary, indices, index_config
├── api/
│   └── analytics.py          # nuovo: summary, indices, index-config GET/PUT
└── alembic/versions/xxxx_m3_analytics.py   # nuovo: index_config + indice composito

frontend/src/
├── components/dashboard/
│   ├── Dashboard.tsx · Filters.tsx · IndexCard.tsx · TrendChart.tsx
│   ├── SentimentChart.tsx · ChannelChart.tsx · TopList.tsx · IndexSettings.tsx
├── App.tsx                   # tab Dati/Dashboard
└── api.ts                    # esteso (analytics + index-config)
```

---

## 9. Criteri di completamento (Definition of Done M3)

1. Con un progetto che ha mentions, il tab **Dashboard** mostra: trend volume, breakdown sentiment, breakdown canale, top autori, top post — filtrabili per data/canale.
2. Le due **card indice** mostrano valore, mini-serie e breakdown/coverage, con trasparenza dei fallback.
3. Il pannello **Impostazioni indici** modifica i pesi (persistiti in `index_config`) e ricalcola gli indici.
4. Aggregazioni **on-the-fly** corrette (verificate da test su dataset noti); nessuna `metrics_daily`/async.
5. Suite **pytest** + **vitest** verdi; **e2e Playwright** del flusso dashboard verificato; build frontend pulita.
6. Architettura coerente con la direzione di prodotto (§2): tutto scoped per `project_id`, moduli isolati, nessun lock-in single-user.

---

## 10. Self-review (in fase di design)

- **Coerenza con lo spec padre (§7/§8):** dashboard (volumi/trend, sentiment, SoV→breakdown canale, top, filtri) ✅; due indici proprietari con pesi configurabili in `index_config` ✅; normalizzazione log1p+min-max ✅ (comparison set = progetto corrente, per scelta utente); trasparenza dei numeri ✅. Export/slide/AI/ask-your-data/benchmarking ⏭️ M4+. `metrics_daily`/async/enrichment ⏭️ (aggregazioni on-the-fly per scelta utente).
- **Productization (§2):** requisito esplicito utente (interno→esterno) catturato; M3 interno ma project-scoped e modulare; auth/multi-tenant/billing rimandati a milestone dedicato.
- **Testabilità:** indici puri e deterministici; API integration su SQLite; e2e su browser.
- **Scope:** un singolo piano di implementazione coerente (dashboard + indici), senza export/AI/multi-tenant.
- **Ambiguità risolte:** comparison set = solo progetto corrente; aggregazioni on-the-fly; `index_config` con pannello editabile; indici come misure relative nel periodo con trasparenza esplicita.
