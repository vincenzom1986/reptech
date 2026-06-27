# Rifinitura Dashboard — temi sui picchi + % tipo conversazione (onda ⑥)

**Data:** 2026-06-27
**Branch previsto:** `rifinitura-dashboard-picchi` (off `main` @ `51087da`)
**Stato:** design approvato in brainstorm, in attesa di review utente → piano

## 1. Obiettivo e scope

Feedback dal test utente sulla **Dashboard** (4 punti):
1. **Indici (Visibilità/Impatto):** al passaggio del mouse sui marker **max** e **min** leggere tema + fattore del picco.
2. **Volume nel tempo:** tema su hover dei marker max/min; **risolvere l'incoerenza** "max 15114" ma "Nessun picco rilevato" → quando non ci sono picchi k-sigma, il pannello mostra i punti notevoli (max/min).
3. **Sentiment nel tempo:** marker sul picco dei **positivi** e dei **negativi** con tema su hover.
4. **Tipo di conversazione:** oltre al volume, mostrare la **% di positivo/neutro/negativo** per tipo.

**Decisioni (brainstorm):** tooltip sui marker **max/min** (non su ogni punto); per il Volume **fallback** ai max/min quando mancano i picchi k-sigma; per il Sentiment marcare **picco positivi + picco negativi**; per il #4 formato «45% pos · 30% neu · 25% neg».

**Principio:** i temi sono calcolati **dal backend** (riuso `_top_theme`/`assign_themes`/`_peak_week_rows`, come onde ③/④); il frontend li mostra. Tutto **additivo**, nessuna migrazione, nessuna dipendenza nuova.

**Fuori scope (YAGNI):** tooltip su ogni punto (solo max/min); nuovi grafici; modifiche al motore k-sigma `detect_peaks`; il #4 è solo frontend.

## 2. #1 — Indici: estremi con tema (`sql_indices.py` + `IndexCard`)

**Backend.** Sostituisco il `peak` singolo di onda ④ con `extremes` (max **e** min della serie giornaliera), per ogni indice:
```json
"extremes": {
  "max": {"date":"YYYY-MM-DD","driver":"reach|volume|audience|amplification|positive|negative","theme":"…|null"},
  "min": {"date":"YYYY-MM-DD","driver":"…","theme":"…|null"}
}
```
- `max.date` = `series_peak_date(series)` (già; max valore, tie→data recente); `min.date` = nuovo `series_trough_date(series)` (min valore, tie→data recente).
- Driver **Visibilità**: `visibility_peak_driver(components, weights, date)` per ciascun estremo. Driver **Impatto**: `"positive"` se il `value` di quel giorno ≥ 0 altrimenti `"negative"`.
- `theme` via `_peak_theme(db, conds, date, taxonomy, name_by_id)` (finestra 1 giorno, già esistente).
- `insufficient_data`/serie vuota → `extremes: null`.
- La funzione pura `series_extreme_date` (onda ④, max-deviazione-dalla-media) **non è più usata** dall'endpoint → la rimuovo con il suo test (l'Impatto ora usa min=giorno più negativo, più intuitivo come "giorno critico").

**Frontend (`IndexCard`).** Tooltip Recharts **custom**: una mappa `{date → {driver,theme}}` da `extremes.{max,min}`; passando il mouse su un punto, se la sua data è max o min mostra «gg/mm · trainato da {fattore} · {tema}», altrimenti il valore. La **didascalia fissa** sotto il grafico resta: Visibilità da `extremes.max`, Impatto da `extremes.min` (riuso/adatto `indexPeakCaption`). La mappa fattore→IT resta nel frontend.

## 3. #2 — Volume: tema sui max/min + fallback (`sql_summary.py` + `VolumePeaks`)

**Backend.** Nuovo campo nel summary:
```json
"weekly_extremes": {
  "max": {"week_start":"YYYY-MM-DD","volume":int,"theme":"…|null"},
  "min": {"week_start":"YYYY-MM-DD","volume":int,"theme":"…|null"}
}
```
- Max/min di `weekly_trend` per `volume` (helper puro per la selezione); `theme` via `_top_theme(_peak_week_rows(db, conds, week_start, week_end), …)` con `week_end = week_start + 6 giorni`.
- Serie settimanale vuota → `weekly_extremes: null`.

**Frontend (`VolumePeaks`).** (a) Tooltip custom sui marker max/min: hover → «settimana {week_start} · {volume} · {tema}». (b) Quando `peaks` (k-sigma) è **vuoto**, il pannello a destra mostra i **punti notevoli** da `weekly_extremes`: «▲ Max {gg/mm} · {volume} · {tema}» e «▼ Min {gg/mm} · {volume} · {tema}» invece di "Nessun picco rilevato". Quando ci sono picchi k-sigma, restano (comportamento attuale).

## 4. #3 — Sentiment: picco positivi/negativi (`sql_summary.py` + `SentimentOverTime`)

**Backend.** Nuovo campo nel summary:
```json
"sentiment_extremes": {
  "positive": {"week_start":"YYYY-MM-DD","count":int,"theme":"…|null"},
  "negative": {"week_start":"YYYY-MM-DD","count":int,"theme":"…|null"}
}
```
- `positive` = settimana col max di `positive` in `sentiment_over_time`; `negative` = settimana col max di `negative`; `theme` via `_top_theme` sulla settimana. Serie vuota → `null`.

**Frontend (`SentimentOverTime`).** Due `ReferenceDot`: uno sulla linea positivi alla settimana `positive.week_start` (verde), uno sulla linea negativi alla settimana `negative.week_start` (rosso). Tooltip custom: hover su quei punti → «picco {positivi|negativi} {gg/mm} · {count} · {tema}».

## 5. #4 — Tipo di conversazione: % sentiment (`ConversationTypes`)

**Solo frontend.** I conteggi `d.sentiment.{pos,neu,neg}` sono già nel componente. Accanto/sotto la mini-barra sentiment aggiungo le **% colorate** sul totale pos+neu+neg: «**{pos%}** pos · {neu%} neu · **{neg%}** neg» (`text-pos`/`text-muted-foreground`/`text-neg`), arrotondamento intero (riuso `lib/pct` se utile). Nessun cambio backend.

## 6. Architettura / helper

- **Puri (testabili):** `series_trough_date(series)` in `indices.py` (specchio di `series_peak_date`, min/tie→recente). Selezione max/min settimana per volume e per sentiment: helper puri (es. in `insights.py`) che ritornano `{week_start, value}` di max/min di una lista settimanale data una chiave — il **tema** è aggiunto a parte (serve il DB).
- **DB (riuso):** `_peak_week_rows(db, conds, week_start, week_end)` + `_top_theme(rows, taxonomy, name_by_id)` (già) per il tema di una settimana/giorno; `_peak_theme` (1 giorno) per gli indici; lettura tassonomia come `_enrich_peaks_with_theme`.
- **Frontend:** tooltip custom Recharts (una funzione `content` che consulta una mappa data→info estremi); `lib/extrema.minMax` resta per i marker; `ReferenceDot` per i marker sentiment.

## 7. Testing

- **Backend pytest:**
  - `series_trough_date` (min, tie→recente, vuoto→None).
  - selezione max/min settimana (volume e sentiment positivi/negativi) — puri.
  - `sql_indices`: `extremes.{max,min}` con `date/driver/theme` corretti (Visibilità driver componente, Impatto driver segno); `insufficient_data` → `extremes null`. Parità: rimozione `series_extreme_date` non rompe il resto.
  - `sql_summary`: `weekly_extremes` e `sentiment_extremes` con settimana+tema attesi (seed multi-settimana con tassonomia); serie vuota → null.
- **Frontend vitest/build:** `lib/pct`/formattazione % tipi; tipi nuovi in `api.ts`; tooltip/fallback/marker verificati via `npm run build`.
- **e2e Playwright (Docker su, project 9):** hover sui marker max/min di Indici/Volume mostra il tema; il pannello Volume mostra i punti notevoli quando non ci sono picchi k-sigma; il Sentiment mostra i due marker con tema; Tipo di conversazione mostra le %. Screenshot. **Verifica perf:** `GET /analytics/summary` resta nei ~secondi (i ~4 lookup-tema settimanali aggiunti non devono degradare sensibilmente).

## 8. Note di metodo / rischi

- **Cambio onda ④:** `peak` (singolo) → `extremes{max,min}` sugli indici; la didascalia Impatto passa da "max-deviazione-dalla-media" a "min della serie" (giorno più negativo) — più intuitivo. `IndexPeak`/`indexPeakCaption` adattati; `series_extreme_date` rimossa.
- **Perf summary:** +4 lookup-tema settimanali (max/min volume, picco pos/neg). Ognuno è una fetch di 1 settimana + `assign_themes`; ordine di grandezza simile ai temi dei picchi k-sigma già presenti. Da confermare nell'e2e; se troppo costoso, valutare lazy in un secondo giro.
- **Tooltip Recharts:** la `content` custom consulta una mappa `data→estremo`; mostra il tema solo sui punti max/min, il valore altrove. Nessuna nuova dipendenza.
- **Retro-compat:** `weekly_extremes`/`sentiment_extremes` additivi; `extremes` sostituisce `peak` (consumatore unico = `IndexCard`, aggiornato nella stessa onda).

## 9. Riuso esistente

- `series_peak_date`/`visibility_peak_driver`/`_peak_theme` (`indices.py`/`sql_indices.py`, onda ④) → estremi indici.
- `_peak_week_rows`/`_top_theme`/`_enrich_peaks_with_theme` (`sql_summary.py`, onde ③/④) → tema settimana/giorno.
- `weekly_volume`/`sentiment_over_time`/`detect_peaks` (`insights.py`) → serie e picchi k-sigma (invariati).
- `IndexCard`/`VolumePeaks`/`SentimentOverTime`/`ConversationTypes`, `lib/extrema`/`lib/pct`/`lib/indexPeak` → UI.
