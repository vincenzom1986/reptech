# Grafici PPTX — pannelli Dashboard nel deck — Design

**Data:** 2026-07-01
**Branch:** `pptx-charts` (off `main` @ 9868e9e)

## Goal
Portare nel deck PPTX (`build_deck`) i pannelli Dashboard spediti dopo la sua costruzione, così il report esportato riflette l'analisi arricchita. Solo chart nativi python-pptx + funzioni pure esistenti; deck deterministico; nessuna migrazione/dipendenza.

## Contesto (stato attuale)
- `app/exports/pptx.py::build_deck(rows, config, project_name, period, insight=None, taxonomy=None)->bytes`: helper `_it` (migliaia), `_blank`, `_title`, `_bullets`, `_table`, `_bar(slide,categories,values,chart_type)` (fallback `["—"],[0]` su liste vuote). Riusa funzioni PURE (`summarize`/`weekly_volume`/`enriched_top_authors`/`theme_breakdown`/indici). Slide: **Title, Panoramica, Sentiment(PIE), Volume(COLUMN), Canali(BAR), Indici, Temi(table, se taxonomy), Top autori(table), Insight AI(bullets, se insight)**. Conteggi in `tests/test_pptx.py`: completo **9**, senza-condizionali **7**, 0-righe **2**. Endpoint `GET /export.pptx` (output.py) riusa ultimo AiInsight+tassonomia, nessun LLM.
- Funzioni pure disponibili in `insights.py`: `weekly_interactions` `[{week_start,interactions}]`; `sentiment_over_time` `[{week_start,positive,negative,neutral}]`; `top_influencers` `[{author_handle,impact,followers,interactions,…}]`; `domain_breakdown` `[{domain,volume}]`; `media_type_breakdown` `[{media_type,volume}]`; `country_breakdown`/`gender_breakdown` `{items:[{label,volume}],known,total}`.
- Il fixture di test `ROWS` (2 righe) NON ha `country`/`gender` → copertura 0% → geo/demo omesse nei test base.

## Decisioni (brainstorming)
1. **Tutte e 7** le nuove slide: Interazioni-nel-tempo, Sentiment-nel-tempo, Top-influencer, Domini, Tipo-media, Geo, Demografia.
2. **Geo/Demografia: gate copertura 15%** (come frontend): copertura `known/total*100`; **sotto 15% → la slide è OMESSA** (coerente coi già-condizionali Temi/Insight; niente grafici fuorvianti né slide-filler). Country e gender valutati separatamente.
3. Solo funzioni pure (deck deterministico); grafo temi/network e word cloud **esclusi** (force-graph/nuvola non nativi in pptx).

---

## Componenti

### 1. `app/exports/pptx.py` — import + helper stacked + nuove slide
- Estendere l'import da `insights`: `weekly_interactions, sentiment_over_time, top_influencers, domain_breakdown, media_type_breakdown, country_breakdown, gender_breakdown`.
- Nuovo helper `_stacked(slide, categories, series)` (multi-serie, `XL_CHART_TYPE.COLUMN_STACKED`; stesso fallback atomico di `_bar`: se `not categories` → `["—"]` + serie a `[0]`):
```python
def _stacked(slide, categories, series):
    if not categories:
        categories = ["—"]
        series = [(name, [0]) for name, _ in series]
    cd = CategoryChartData()
    cd.categories = categories
    for name, vals in series:
        cd.add_series(name, tuple(vals))
    slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_STACKED, Inches(0.7), Inches(1.5), Inches(12), Inches(5.3), cd)
```
- Helper gate `_coverage_ok(b, threshold=15)`: `return bool(b["total"]) and (b["known"] / b["total"] * 100) >= threshold`.
- Nuove slide inserite in ordine coerente (dentro `build_deck`, dopo il blocco `if not rows: return`):
  - **Sentiment nel tempo** (dopo la torta Sentiment): `_stacked` su `sentiment_over_time(rows)` con serie Positivo/Neutro/Negativo.
  - **Interazioni nel tempo** (dopo Volume): `_bar(..., COLUMN_CLUSTERED)` su `weekly_interactions(rows)`.
  - **Domini** (dopo Canali): `_bar(..., BAR_CLUSTERED)` su `domain_breakdown(rows)`.
  - **Tipo media**: `_bar(..., BAR_CLUSTERED)` su `media_type_breakdown(rows)`.
  - **Geo · Paese** (condizionale `_coverage_ok`): `_bar(..., BAR_CLUSTERED)` su `country_breakdown(rows)["items"]`.
  - **Demografia · Genere** (condizionale `_coverage_ok`): `_bar` su `gender_breakdown(rows)["items"]`.
  - **Top influencer per impatto** (dopo Top autori): `_table(["Autore","Impatto","Follower","Interazioni"], …)` su `top_influencers(rows)[:10]` (`impact` `:.1f`, follower/interazioni via `_it`).
- Le slide non-gated (Sentiment-nel-tempo, Interazioni, Domini, Tipo-media, Top-influencer) sono **incondizionate** (come Volume/Canali/Top-autori; `_bar`/`_table` tollerano liste vuote → slide sempre valida).

### 2. Test (`tests/test_pptx.py`, `tests/test_export_api.py`)
- Aggiornare i conteggi: **completo 9→14**, **senza-condizionali 7→12** (5 slide incondizionate aggiunte; geo/demo omesse perché il fixture non ha country/gender), **0-righe 2** (invariato: early-return prima delle nuove slide).
- Nuovi test gate geo/demo: fixture con `country`/`gender` a copertura ≥15% → le 2 slide compaiono (conteggio +2); fixture < 15% (o assente) → omesse.
- `test_export_api.py` (`len(prs.slides) >= 7`) resta valido (12 ≥ 7); opzionale rafforzarlo.

## Data flow
`GET /export.pptx` → `build_deck` (riusa le funzioni pure sui `rows` filtrati) → deck con le nuove slide. Nessun cambiamento all'endpoint; nessun LLM; deterministico.

## Error handling / edge cases
- Serie/breakdown vuoti (`_bar`/`_stacked` fallback `["—"]`) → slide valida, nessun chart malformato.
- 0 righe → early-return con 2 slide (invariato).
- Geo/demo copertura 0% o `total==0` → `_coverage_ok` False → slide omessa (nessuna div-per-zero: `bool(total)` corto-circuita).
- `top_influencers` vuoto (tutti placeholder) → table solo-header (slide valida); su dati reali è popolata.
- `sentiment_over_time` senza settimane → `_stacked` fallback.

## Testing
- **`test_pptx.py`**: conteggi aggiornati (14/12/2); asserzione che le nuove slide esistono (per titolo, iterando `slide.shapes` textbox) — es. "Interazioni nel tempo", "Sentiment nel tempo", "Top influencer per impatto", "Domini", "Tipo media" presenti nel deck completo; geo/demo NON presenti col fixture base (copertura 0%). Nuovo test con fixture country/gender ≥15% → "Geo · Paese"/"Demografia · Genere" presenti; con <15% → assenti.
- Deck resta **valido** (`Presentation(BytesIO(data))` apre senza errori) in tutti gli scenari.
- Suite backend verde. **Smoke Postgres NON necessario** (nessun SQL: `build_deck` opera su liste di dict in memoria, funzioni pure).
- **Live smoke**: `GET /projects/44/export.pptx` → 200, content-type presentationml; scaricare e contare le slide (≥14; geo omessa su proj44 country 14%, demografia 23%→presente → verificare il gate sul dato reale).

## Scope
**In:** 7 nuove slide (5 incondizionate + geo/demo gated 15%) in `build_deck`; helper `_stacked` + `_coverage_ok`; test aggiornati.
**Fuori:** grafo temi/network, word cloud (non nativi pptx); riprogettazione grafica del deck; export configurabile (quali slide) da UI; PDF; cambi all'endpoint.

## Open questions
Nessuna (scope = tutte e 7, gate geo/demo = ometti sotto 15%, ordine slide definito — risolti in brainstorming).
