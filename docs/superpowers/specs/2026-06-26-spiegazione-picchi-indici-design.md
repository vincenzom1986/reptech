# Spiegazione picchi indici (onda ④ di 5 feedback test)

**Data:** 2026-06-26
**Branch previsto:** `spiegazione-picchi-indici` (off `main` @ `4df4bb4`)
**Stato:** design approvato in brainstorm, in attesa di review utente → piano

## 1. Obiettivo e scope

Quarta onda dei feedback dal test utente (#7): quando un **indice** (Visibilità o Impatto Reputazionale) ha un picco nel grafico della sua card, spiegare **perché** — il **fattore strutturale** che l'ha trainato + il **tema** dominante di quel giorno.

**Decisioni (brainstorm):**
- **Contenuto = fattore + tema.** Visibilità: componente trainante (reach/volume/audience/amplification) + tema. Impatto: direzione del sentiment (positivo/negativo) + tema.
- **Quale punto, su misura per indice:** Visibilità → il giorno **massimo** della serie (il picco). Impatto → il giorno con **massima deviazione assoluta dalla media** del periodo (tipicamente il minimo/giorno peggiore = rischio reputazionale).
- **Granularità giornaliera** (come la serie e i pallini min/max già disegnati). Niente rilevazione k-sigma multi-picco.

**In scope:** arricchimento backend di `GET /analytics/indices` (oggetto `peak` per indice) + caption nel frontend `IndexCard`.

**Fuori scope (YAGNI):** export PPTX/Excel e AI insight/ask **non** toccati (restano sui dati base); nessuna nuova tabella/migrazione/dipendenza; ⑤ confronto brand è l'onda successiva.

## 2. Architettura

> **Backend computa, frontend mostra.** La spiegazione richiede aggregazione lato server (contributi normalizzati dei componenti + assegnazione tema su tassonomia), quindi NON è calcolabile solo nel frontend. Si estende `sql_indices`/`analytics_indices` perché ogni indice ritorni un oggetto `peak` con `{date, driver, driver_label, theme}` — stesso spirito del `top_theme` già presente sui picchi di volume (`_enrich_peaks_with_theme` in `sql_summary.py`). Le funzioni pure di `indices.py` restano l'oracolo.

## 3. Selezione del punto da spiegare

Entrambi gli indici ritornano già una `series: [{date, value}]` giornaliera (`sql_indices.py`).

- **Visibilità:** `peak_date` = la data del **massimo** `value` nella serie. (È già il pallino verde `max` di `IndexCard`.) Tie → data più recente (coerente col senso "ultimo picco"); deterministico.
- **Impatto Reputazionale:** sia `mean` = media dei `value` della serie; `peak_date` = la data che massimizza `abs(value - mean)`. Tie → il `value` più basso (il minimo, "giorno peggiore"). (Solo regola di *selezione* del giorno; l'etichetta mostrata è la direzione del sentiment, §4.2 — niente campo "minimo/massimo" per evitare combinazioni ambigue tipo "minimo · positivo".)

Se `insufficient_data` (meno di 2 giorni di dati) → `peak = null` per entrambi (nessuna spiegazione).

## 4. Fattore trainante (driver)

### 4.1 Visibilità — componente dominante
Il punteggio giornaliero di Visibilità è `100 * Σ_k weight[k] * normalized[k][giorno]` con `k ∈ {reach, volume, audience, amplification}` (`indices.py:visibility_index`), dove `normalized[k]` è la serie del componente `k` log1p-normalizzata min-max sul periodo.

- Nuovo helper **puro** in `app/metrics/indices.py`:
  `visibility_peak_driver(components: list[dict], weights: dict, peak_date: str) -> str | None`
  - Ricostruisce le serie normalizzate dei 4 componenti con la **stessa** `normalize_series` usata da `visibility_index` (parità garantita).
  - Per il giorno `peak_date`, calcola `contributo[k] = weight[k] * normalized[k][peak_date]` e ritorna l'`argmax_k` (il nome del componente, es. `"reach"`).
  - Tie tra componenti → ordine fisso `(reach, volume, audience, amplification)`. Se `components` non contiene `peak_date` → `None`.
- `driver` = il nome del componente (`"reach"|"volume"|"audience"|"amplification"`); `driver_label` (IT) mappato nel frontend (`reach`→"reach", `volume`→"volume", `audience`→"audience", `amplification`→"condivisioni") — etichetta breve coerente con `IndexSettings`.

### 4.2 Impatto — direzione sentiment
L'indice Impatto è una media di sentiment pesata per autorità (`indices.py:reputational_impact_index`); il `value` giornaliero della serie ha lo **stesso segno** del sentiment netto di quel giorno.
- `driver` = `"positive"` se `value(peak_date) >= 0` altrimenti `"negative"`.
- `driver_label` (IT, nel frontend): `"sentiment positivo"` / `"sentiment negativo"`.
- Nessuna query extra: si legge dal `value` del punto già scelto in §3.

## 5. Tema dominante del giorno di picco

Riusa il pattern esistente `_top_theme(rows, taxonomy, name_by_id)` (`sql_summary.py`), già usato per i picchi di volume, applicato alle mention del **giorno** di picco (finestra di 1 giorno UTC) invece della settimana:
- Nuovo helper in `sql_summary.py` (o accanto a `_peak_week_rows`): `_peak_day_rows(db, project_id, day: str, conds) -> list[dict]` che recupera `(text, sentiment, published_at)` dove `published_at` cade nel giorno `day` (bound `[dayT00:00Z, day+1T00:00Z)`, dialect-aware come il resto) **e** rispetta i `conds` correnti (filtri from/to/channel).
- `_top_theme` su quelle righe: se esiste tassonomia → `assign_themes` (match word-boundary) → nome del tema più frequente; altrimenti → `word_cloud(rows, top_n=1)` keyword. Ritorna stringa o `None`.
- `theme` = quella stringa (nome tema o keyword o `null`).

## 6. Endpoint

`GET /projects/{project_id}/analytics/indices` — shape esteso (additivo, retro-compatibile):
```json
{
  "visibility": {
    "value": float, "series": [...], "weights": {...}, "basis": "...", "delta": float|null,
    "peak": { "date": "YYYY-MM-DD", "driver": "reach", "theme": "Energia e petrolio" } | null
  },
  "reputational_impact": {
    "value": float, "series": [...], "coverage": float, "fallbacks": [...], "delta": float|null,
    "peak": { "date": "YYYY-MM-DD", "driver": "negative", "theme": "Proteste ambientali" } | null
  },
  "insufficient_data": bool
}
```
- `peak` è `null` quando `insufficient_data` è true o la serie è vuota.
- Il calcolo del `peak` avviene in `sql_indices` dopo aver assemblato le due serie; la tassonomia si legge come fa `_enrich_peaks_with_theme` (query diretta `ProjectThemes`, nessun ciclo di import). Il tema usa le mention del solo giorno di picco → costo trascurabile (no full-scan).

## 7. Frontend

`frontend/src/components/dashboard/IndexCard.tsx` riceve una nuova prop opzionale `peak?: { date; driver; theme? }` e, sotto il grafico, mostra **una caption** (`text-xs text-muted-foreground`, stile coerente con la caption "Tema del picco" di `VolumePeaks`):
- Visibilità: «**Picco {gg/mm}** · trainato da **{driver_label}**{ · {theme} se presente}».
- Impatto: «**Giorno critico {gg/mm}** · **{sentiment positivo|negativo}**{ · {theme} se presente}».
- Se `peak` è `null` → nessuna caption.
- La mappa `driver → etichetta IT` vive nel frontend (piccolo `Record`: per Visibilità `reach/volume/audience/amplification`→`reach/volume/audience/condivisioni`; per Impatto `positive/negative`→`sentiment positivo/sentiment negativo`), così il backend resta neutro sulla lingua. Le date formattate con `toLocaleDateString("it-IT")` o slice `gg/mm`.
- Il `Dashboard` passa `indices.visibility.peak` / `indices.reputational_impact.peak` alle due `IndexCard`. Tipi in `api.ts` (`IndexPeak`).

## 8. Testing

- **Backend pytest (puro):**
  - `visibility_peak_driver`: con componenti giornalieri e pesi noti, su una data il cui componente `reach` domina → ritorna `"reach"`; cambiando i pesi cambia l'argmax; data assente → `None`; tie → ordine fisso.
  - selezione punto: Visibilità prende l'argmax della serie; Impatto prende l'argmax di `abs(value-mean)` con tie→min e `direction` corretta.
  - `_peak_day_rows`/tema: seed mention in 2 giorni con tassonomia → il tema del giorno di picco è quello atteso; senza tassonomia → keyword fallback; giorno senza mention → `None`.
- **Backend pytest (endpoint):** seed progetto con dati su ≥2 giorni → `GET /analytics/indices` ritorna `visibility.peak` con `driver`+`theme` corretti e `reputational_impact.peak` con `driver`/`direction` corretti; con <2 giorni → `peak` `null` su entrambi; rispetta i filtri `from/to/channel`.
- **Frontend vitest/build:** tipi `IndexPeak` in `api.ts`; `IndexCard` con/ senza `peak` verificato via `npm run build` (tsc strict); eventuale piccolo test della mappa etichette se isolabile.
- **e2e Playwright (Docker su, project 9):** Dashboard → le due card indice mostrano la caption del picco con fattore + tema coerenti; abbassando il periodo a <2 giorni la caption sparisce.

## 9. Note di metodo / rischi

- **Parità normalizzazione:** `visibility_peak_driver` DEVE riusare la stessa `normalize_series` di `visibility_index` (stesso log1p + min-max) — altrimenti l'argmax del contributo non corrisponde al punteggio mostrato. Test di parità dedicato.
- **Impatto, definizione "estremo":** max deviazione assoluta dalla media (non max `|value|`) → su una serie tutta positiva con un avvallamento, il punto scelto è l'avvallamento (il "giorno peggiore" relativo), coerente con la richiesta utente "di solito il minimo".
- **Tema = costo trascurabile:** solo le mention del giorno di picco (1 giorno), non l'intero periodo; nessun impatto sulla perf SQL ottenuta nell'onda ①.
- **Retro-compatibilità:** `peak` è additivo; i consumatori esistenti di `/analytics/indices` ignorano il campo nuovo.
- **`series` vuota / 1 punto:** `insufficient_data` già true sotto 2 giorni → `peak` null; nessun crash su `mean`/argmax di serie vuota (guardia esplicita).

## 10. Riuso esistente

- `normalize_series`, `visibility_index`, `reputational_impact_index` (`indices.py`) → driver Visibilità + serie.
- `visibility_components`, `reputational`, `sql_indices`, `previous_window` (`sql_indices.py`/`insights.py`) → serie giornaliere già pronte.
- `_top_theme`, `assign_themes`, `word_cloud`, pattern `_peak_week_rows`/lettura tassonomia diretta (`sql_summary.py`) → tema del giorno.
- `IndexCard`, `deltaLabel`, `minMax`/`extrema`, caption "Tema del picco" di `VolumePeaks` → UI.
