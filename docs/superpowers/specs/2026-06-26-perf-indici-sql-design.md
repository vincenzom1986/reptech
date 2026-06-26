# Perf `/analytics/indices` lato SQL + stato caricamento indici (onda ①)

**Data:** 2026-06-26
**Branch previsto:** `perf-indici-sql` (off `main` @ `cede019`)
**Stato:** design approvato in brainstorm, in attesa di review utente → piano

## 1. Obiettivo e scope

Dopo il test utente: `GET /projects/{id}/analytics/indices` è **lento (~12s su 57k)** perché — a differenza di `/analytics/summary` ottimizzato nell'onda #4 — materializza ancora le righe in Python (anzi **due** `_fetch_rows`: finestra corrente + finestra precedente per i delta). In più la Dashboard, **mentre gli indici caricano**, mostra erroneamente *"Indici: dati insufficienti (serve più di un giorno di dati)"* invece di uno stato di caricamento.

Questa onda (la prima di 5 derivate dal feedback) fa due cose:
- **A.** Ottimizza `/analytics/indices` lato SQL (12s → ~2s), output JSON **identico**.
- **B.** Corregge lo stato in Dashboard: distingue **caricamento** da **dati insufficienti**.

**In scope:** solo l'endpoint indici + lo stato di caricamento delle due card indice in Dashboard. **Fuori scope (onde successive):** perf Temi + drill-down sui cluster (③), spiegazione picchi indici (④), confronto brand in "Chiedi ai dati" (⑤), polish UX vari (②).

**Decisioni (brainstorm):** GROUP BY on-the-fly come #4; Impatto Reputazionale **interamente in SQL** (SQLite di test supporta `ln`/`log`; la clamp dell'authority via `CASE` portabile); funzioni pure intatte (oracolo + ancora usate da export/digest); parità SQLite-unit + Postgres-e2e.

## 2. Principio (eredità onda #4)

> **SQL aggrega grezzo; Python formatta identico.** Le query fanno solo `COUNT`/`SUM`/`CASE`/`ln`/`GROUP BY` e ritornano insiemi piccoli; un sottile layer Python applica gli **stessi** arrotondamenti/ordinamenti delle funzioni pure, **riusando** dove possibile gli helper esistenti. I `round()` finali si fanno in Python (così differenze di ultima cifra di `ln` tra Postgres e SQLite non divergono).

## 3. Backend — nuovo modulo `app/metrics/sql_indices.py`

Funzione `sql_indices(db, project_id, frm, to, channel, config) -> dict` che ritorna lo **stesso** dict dell'endpoint attuale: `{visibility, reputational_impact, insufficient_data}`. Riusa l'helper WHERE/`_utc_day_expr` di `sql_summary.py` (import diretto, nessun nuovo helper di filtro).

| # | Query (GROUP BY) | Produce | Note parità |
|---|---|---|---|
| 1 | per **giorno UTC** | componenti giornalieri visibilità: `reach=SUM(coalesce(reach,0))`, `volume=COUNT(*)`, `audience=SUM(coalesce(author_followers,0))`, `amplification=SUM(coalesce(shares,0))` | identici a `daily_visibility_components`; poi `visibility_index(components, weights)` **puro** (invariato) calcola normalizzazione log+minmax e serie |
| 2 | scalari + per **giorno UTC** | Impatto Reputazionale: le somme pesate (`num`/`den`, per-giorno, `max_log_follower`, conteggio fallback engagement) calcolate **solo sulle righe con `sentiment` non-null**; `coverage = COUNT(sentiment non-null) / COUNT(*)` dove il denominatore è il **totale delle righe della finestra** (sentiment null inclusi) | `base` = `CASE WHEN reach IS NOT NULL THEN reach WHEN use_engagement AND engagement IS NOT NULL THEN engagement ELSE 1 END`; `authority` = se `authority_on AND max_log_follower>0`: `CASE`-clamp(0.5–1.5) di `0.5 + ln(1+coalesce(author_followers,0))/max_log_follower`, altrimenti `1.0`; `value=round(100·num/den,2)`, serie per giorno `round(100·n/d,2)` — **round in Python**; `fallbacks` ricostruiti come la funzione pura (engagement-fallback count + authority-neutra). Se nessuna riga ha sentiment → `value 0`, serie `[]`, `fallbacks=["nessuna mention con sentiment"]` come la pura |
| — | (le query 1 e 2 ripetute sulla **finestra precedente**) | `delta` di visibilità e impatto vs periodo precedente (`round(cur−prev,1)`, `null` se assente) | `previous_window` (esistente) per il range; stessa logica di `analytics_indices` attuale |

- `max_log_follower` si calcola con un sub-select/CTE (serve prima del peso per-riga). `ln` è disponibile sia su Postgres sia su SQLite (verificato).
- `insufficient_data` = `len(componenti_giornalieri) < 2` (come oggi).
- `0 righe` → stesso dict vuoto di oggi (`value 0`, serie `[]`, `insufficient_data True`).

**Endpoint:** `analytics_indices` (in `app/api/analytics.py`) chiama `sql_indices(...)` invece di `_fetch_rows` + le funzioni pure. `_require_project`/`_get_or_seed_config` invariati. Le **funzioni pure `visibility_index`/`reputational_impact_index`/`daily_visibility_components` restano intatte** (oracolo dei test + usate da `export PPTX` [`pptx.py`] e `digest`): l'unico import potenzialmente rimovibile da `analytics.py` va tolto solo se non più usato da altri endpoint del file (grep prima).

## 4. Frontend — stato caricamento indici (Dashboard)

In `components/dashboard/Dashboard.tsx`, oggi:
```tsx
{indices && !indices.insufficient_data ? <cards/> : <Card>Indici: dati insufficienti…</Card>}
```
→ con `indices === null` (in caricamento) finisce nel ramo "dati insufficienti". Nuovo: **tre stati**:
- `indices === null` → **skeleton** (riuso `Skeleton`, come la riga KPI: due placeholder al posto delle due card).
- `indices.insufficient_data === true` → card "dati insufficienti (serve più di un giorno di dati)".
- altrimenti → le due `IndexCard` (con i marker max/min già presenti).

Nessun cambio all'API frontend; la summary e gli indici si caricano in parallelo come ora (e con la #① gli indici tornano in ~2s).

## 5. Testing

- **Backend pytest (SQLite, parità):** `sql_indices(db, …)` confrontato **campo-per-campo** con il dict costruito via le funzioni pure (`daily_visibility_components`+`visibility_index`+`reputational_impact_index`+delta) sullo **stesso** dataset seminato. Casi: dataset multi-giorno; **delta** vs finestra precedente (seminare anche il periodo prima); `sentiment` None (coverage<1, esclusi dal reputazionale); `reach` None con `use_engagement` on/off (fallback engagement → conteggio nei `fallbacks`); `authority_weighting` on/off; **0 righe** e **1 solo giorno** (`insufficient_data` true). I `round` finali garantiscono parità nonostante differenze minime di `ln`.
- **Backend pytest endpoint:** `GET /analytics/indices` resta verde sui test esistenti (ora passano dalla via SQL → prova di non-regressione).
- **e2e Postgres reale:** parità `sql_indices` vs funzioni pure su project 9 (57k) + **tempo prima/dopo** (atteso 12s → ~2s) + JSON identico.
- **Frontend vitest/build:** lo stato di caricamento è markup condizionale → verificato via build; e2e: aprendo la Dashboard si vede lo **skeleton** degli indici (non più "dati insufficienti") finché caricano, poi le card.

## 6. Note di metodo / rischi

- **Parità reputazionale:** è la parte delicata (peso per-riga con `ln`/clamp). Mitigata da: `round` in Python, `CASE`-clamp portabile, `base`/authority espressi come la funzione pura, e i test di parità (SQLite + Postgres reale). Differenze di ultima cifra di `ln` tra dialetti non devono affiorare dopo il `round(…,2)`.
- **`max_log_follower` come `MAX(ln(1+follower))`** = `ln(1+MAX(follower))` (monotòna): se conveniente in fase di piano si può calcolare `MAX(follower)` in SQL e il `ln` in Python — equivalente, a scelta dell'implementazione, purché il risultato combaci.
- **Niente nuova migrazione/dipendenza.** Eventuale indice `(project_id, published_at)` solo se l'e2e mostra che la query è il collo di bottiglia (come per #4: probabilmente no, il guadagno viene dal non materializzare).
- **Funzioni pure intatte**: la doppia semantica (pura + SQL) è tenuta allineata dai test di parità.

## 7. Riuso esistente

- `_summary_where`/`_utc_day_expr`/`_INTERACTIONS`(non serve qui) di `app/metrics/sql_summary.py` → filtro + giorno UTC.
- `visibility_index`/`reputational_impact_index`/`daily_visibility_components` (`app/metrics/indices.py`/`aggregate.py`), `previous_window` (`app/metrics/insights.py`) → oracolo + delta.
- `Skeleton` (`components/ui/skeleton`) già usato per i KPI → stato di caricamento indici.
- `_require_project`/`_get_or_seed_config` (`app/api/analytics.py`) → invariati.
