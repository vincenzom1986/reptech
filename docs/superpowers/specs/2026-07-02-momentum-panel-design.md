# "Cosa sta cambiando" — pannello momentum (Trend & anomalie, 1° taglio) — Design

**Data:** 2026-07-02
**Branch:** `momentum-panel` (off `main` @ 26c7dd9)
**Contesto:** 1ª delle 3 ondate "insight Dashboard" scelte dall'utente (poi: Entità & citazioni, Executive summary). Questa copre il **momentum** ("cosa sta cambiando"), il buco più grande: la Dashboard mostra i *livelli* ma non il *cambiamento*.

## Goal
Un pannello **lazy** in cima alla Dashboard che risponde a "cosa sta cambiando rispetto al periodo precedente": variazione dei KPI headline (window-over-window) + **temi in crescita / in calo**. Deterministico, nessun LLM, nessuna migrazione. Riusa primitivi già esistenti (`theme_breakdown.delta_volume_pct`, `previous_window`).

## Contesto (infra esistente da riusare)
- `previous_window(start_iso, end_iso) -> (pf, pt)` in `insights.py`: finestra precedente di pari durata.
- Pattern **corrente+precedente** già usato nel tab Temi (`app/api/themes.py`): `_fetch_rows(current)` → `days=[r["published_at"][:10]]` → `eff_start=frm or min(days)`, `eff_end=to or max(days)` → `previous_window(eff_start,eff_end)` → `_fetch_rows(prev)`.
- `theme_breakdown(rows, prev_rows, taxonomy, config) -> {themes:[...], classified, unclassified, total}`: ogni tema ha già **`delta_volume_pct`** (vs prev), oltre a `volume`, il campo sentiment e il nome (chiavi esatte da `_theme_metrics` — l'implementer le verifica). `_delta_pct` gestisce prev=0/None.
- `interactions(row)` ibrido (`aggregate.py`); soglie sentiment: positivo `>0.33`, negativo `<-0.33` (come ovunque).
- `_fetch_rows`, `_get_or_seed_config`, `_require_project`, `_latest_taxonomy` in `analytics.py`/`themes.py`.
- Endpoint **lazy** già presenti come modello (wordcloud/theme-network): calcolo solo on-demand → non appesantisce il summary (già ~21s su 47k).
- **Anomalie** (volume/sentiment) GIÀ coperte da `detect_peaks`/`weekly_extremes`/`sentiment_extremes` + box "Cosa si dice"/picco → **NON ricostruite** (sarebbe duplicazione).

## Decisioni (brainstorming)
1. **Lazy** (pannello aperto on-demand), non nel summary always-on (perf).
2. Due blocchi: **KPI window-over-window** + **temi movers** (rising/falling). No anomaly detection (già coperta).
3. KPI: Mentions e Interazioni come **conteggi** (delta = variazione %); %Positivi e %Negativi come **quote** (delta = differenza in **punti percentuali**). Distinzione esplicita nello shape (`kind`).
4. Deterministico. Se manca la tassonomia → movers vuoto + `needs_generation` (i KPI deltas funzionano comunque).

---

## Componenti

### 1. Backend — pura `momentum_kpis` (`app/metrics/insights.py`)
```python
def momentum_kpis(rows: list[dict], prev_rows: list[dict] | None) -> list[dict]:
    """KPI window-over-window. Conteggi (mentions/interactions) → delta % variazione;
    quote (positive_pct/negative_pct) → delta in punti percentuali. delta None se prev assente/impossibile."""
    def block(rs):
        n = len(rs)
        inter = round(sum(interactions(r) for r in rs))
        pos = sum(1 for r in rs if r.get("sentiment") is not None and r["sentiment"] > 0.33)
        neg = sum(1 for r in rs if r.get("sentiment") is not None and r["sentiment"] < -0.33)
        return {"mentions": n, "interactions": inter,
                "positive_pct": round(pos / n * 100, 1) if n else 0.0,
                "negative_pct": round(neg / n * 100, 1) if n else 0.0}
    cur = block(rows)
    prev = block(prev_rows) if prev_rows is not None else None
    def ratio_delta(c, p):   # variazione % (conteggi)
        if p is None: return None
        if p == 0: return None
        return round((c - p) / p * 100, 1)
    def point_delta(c, p):   # differenza in punti (quote)
        if p is None: return None
        return round(c - p, 1)
    return [
        {"key": "mentions", "label": "Mentions", "kind": "count",
         "current": cur["mentions"], "previous": (prev or {}).get("mentions"),
         "delta": ratio_delta(cur["mentions"], (prev or {}).get("mentions"))},
        {"key": "interactions", "label": "Interazioni", "kind": "count",
         "current": cur["interactions"], "previous": (prev or {}).get("interactions"),
         "delta": ratio_delta(cur["interactions"], (prev or {}).get("interactions"))},
        {"key": "positive_pct", "label": "% Positivi", "kind": "share",
         "current": cur["positive_pct"], "previous": (prev or {}).get("positive_pct"),
         "delta": point_delta(cur["positive_pct"], (prev or {}).get("positive_pct"))},
        {"key": "negative_pct", "label": "% Negativi", "kind": "share",
         "current": cur["negative_pct"], "previous": (prev or {}).get("negative_pct"),
         "delta": point_delta(cur["negative_pct"], (prev or {}).get("negative_pct"))},
    ]
```
`interactions` è già importato in insights.py? (se no, importarlo da `aggregate` — nessun ciclo: insights già importa da aggregate). NB: `previous_window`/`week_start` vivono qui, `momentum_kpis` è coerente in insights.py (nessun uso di `assign_themes` → niente ciclo con themes).

### 2. Backend — pura `theme_movers` (`app/metrics/themes.py`)
Vive in themes.py perché deriva dall'output di `theme_breakdown` (già lì).
```python
def theme_movers(breakdown: dict, top_n: int = 5) -> dict:
    """Da theme_breakdown → temi con delta_volume_pct >0 (rising, desc) / <0 (falling, asc)."""
    scored = [t for t in breakdown.get("themes", []) if t.get("delta_volume_pct") is not None]
    def view(t):
        return {"id": t.get("id"), "name": t.get("name"), "volume": t.get("volume"),
                "delta_volume_pct": t.get("delta_volume_pct"),
                "sentiment_score": t.get("sentiment_score")}  # chiave sentiment esatta da _theme_metrics
    rising = sorted([t for t in scored if t["delta_volume_pct"] > 0], key=lambda t: -t["delta_volume_pct"])[:top_n]
    falling = sorted([t for t in scored if t["delta_volume_pct"] < 0], key=lambda t: t["delta_volume_pct"])[:top_n]
    return {"rising": [view(t) for t in rising], "falling": [view(t) for t in falling]}
```
(L'implementer verifica le chiavi reali di `_theme_metrics`: `id`/`name`/`volume`/campo sentiment; adatta `view` di conseguenza.)

### 3. Backend — endpoint lazy (`app/api/analytics.py`)
`GET /projects/{id}/analytics/momentum?from=&to=&channel=&exclude_spam=&exclude_duplicates=`:
```python
_require_project(...)
rows = _fetch_rows(db, project_id, frm, to, channel, exclude_spam=..., exclude_duplicates=...)
days = [r["published_at"][:10] for r in rows if r.get("published_at")]
eff_start = frm or (min(days) if days else None)
eff_end = to or (max(days) if days else None)
prev_rows = None
if eff_start and eff_end:
    pf, pt = previous_window(eff_start, eff_end)
    prev_rows = _fetch_rows(db, project_id, pf, pt, channel, exclude_spam=..., exclude_duplicates=...)
kpis = momentum_kpis(rows, prev_rows)
tax = _latest_taxonomy(db, project_id)
if tax is None:
    return {"kpis": kpis, "movers": {"rising": [], "falling": []}, "needs_generation": True}
config = _get_or_seed_config(db, project_id).config
bd = theme_breakdown(rows, prev_rows, tax.themes, config)
return {"kpis": kpis, "movers": theme_movers(bd), "needs_generation": False}
```
Lazy, **nessun LLM**. Import `momentum_kpis`/`previous_window` da insights, `theme_movers`/`theme_breakdown` da themes, `_latest_taxonomy` (già in themes.py — importarlo o replicarne l'accesso; l'implementer sceglie il riuso più pulito già presente in analytics.py).

### 4. Frontend — tipo + fetch (`api.ts`)
- `MomentumKpi { key: string; label: string; kind: "count" | "share"; current: number; previous: number | null; delta: number | null }`.
- `ThemeMover { id: string; name: string; volume: number; delta_volume_pct: number; sentiment_score: number | null }`.
- `Momentum { kpis: MomentumKpi[]; movers: { rising: ThemeMover[]; falling: ThemeMover[] }; needs_generation: boolean }`.
- `fetchMomentum(projectId, filters) -> Promise<Momentum>` (come gli altri lazy: `apiFetch('/projects/{id}/analytics/momentum'+qs(filters))`).

### 5. Frontend — pannello `WhatsChanging.tsx` (lazy)
- In cima alla Dashboard (dopo i KPI, prima/vicino agli indici). Lazy: bottone "Mostra cosa sta cambiando" → `fetchMomentum` (cache per mount, errore→messaggio). (Coerente con WordCloud/ThemeNetwork lazy.)
- **KPI chip** (4): label + valore corrente + badge delta. `kind:"count"` → "+12,3%" / "−5,0%" (variazione); `kind:"share"` → "+3,2 pp" / "−1,0 pp"; `delta===null` → "—". Colore: verde se "meglio" (mentions/interazioni/positivi ↑, negativi ↓), rosso viceversa; grigio se null. Helper puro `lib/momentumFormat.ts` (formatta delta+segno per `kind` e determina il tono per `key`) → testabile con vitest.
- **Temi movers**: due colonne **▲ In crescita** / **▼ In calo**; ogni riga: nome tema · delta% (colorato) · volume. Se `needs_generation` → nota "Genera la tassonomia (tab Temi) per vedere i temi in crescita/calo". Liste vuote → "Nessuna variazione rilevante".
- InfoHint "?" (riusabile) che spiega "confronto col periodo precedente di pari durata".

## Data flow
Apertura pannello → `fetchMomentum(projectId, filters)` → endpoint: fetch corrente + precedente (previous_window) → `momentum_kpis` + `theme_breakdown`→`theme_movers` → JSON → chip KPI + liste movers. Nessun LLM; il costo (2 fetch) è pagato solo all'apertura del pannello.

## Error handling / edge cases
- Nessun periodo precedente (dataset troppo corto / prev vuoto) → `prev_rows` vuoto o None → `previous`/`delta` = None → chip mostra solo il corrente + "—".
- `prev==0` su un conteggio → `delta=None` (evita divisione per zero / "+∞%").
- Nessuna tassonomia → `movers` vuoto + `needs_generation` (KPI comunque calcolati).
- `min(days)`/`max(days)` su rows vuote → eff_start/eff_end None → salta il prev (solo KPI correnti, delta None).
- Temi tutti fermi → rising/falling vuoti → "Nessuna variazione rilevante".

## Testing
- **Backend puro** (`tests/`): `momentum_kpis` — rows corrente vs prev con conteggi/interazioni/sentiment noti → asserisce current/previous e i delta (ratio per count, punti per share; prev=0→None; prev None→None). `theme_movers` — breakdown finto con `delta_volume_pct` misti → rising ordinati desc >0, falling asc <0, cap top_n, esclusi delta None. Non tautologici (rising≠falling, ordinamento reale).
- **Endpoint** (`client`, DB): seed 2 finestre (periodo corrente con più volume del precedente) → GET momentum → KPI deltas positivi + movers; progetto senza tassonomia → `needs_generation:true` + movers vuoto + kpis presenti; cross-org → 404.
- **SMOKE POSTGRES** consigliato (fetch prev-window + datetime via `previous_window`/`_fetch_rows`; le aggregazioni sono **pure su righe**, nessun GROUP BY nuovo → basso rischio, ma il doppio fetch datetime va verificato): `postgresql+psycopg://` v3, throwaway :5544.
- **Frontend**: `lib/momentumFormat.ts` puro (vitest: segno/formato per kind, tono per key); `fetchMomentum` URL in `api.test.ts`. NIENTE component-test (no jsdom) → `npm run build` + smoke live.
- **Live smoke** (proj44): pannello mostra i 4 KPI con variazione e i temi in crescita/calo coerenti col periodo.

## Scope
**In:** endpoint lazy `momentum` + pure `momentum_kpis`/`theme_movers` (riuso `theme_breakdown`/`previous_window`) + tipi/fetch + pannello `WhatsChanging` (KPI deltas + temi movers) + helper `momentumFormat`.
**Fuori:** anomaly detection (già coperta da peaks/extremes); executive summary (ondata 3); entità & citazioni (ondata 2); delta per canale/formato/autore; grafici trend dedicati; configurazione soglie da UI.

## Open questions
Nessuna (lazy, 2 blocchi KPI+movers, delta count=%/share=punti, riuso theme_breakdown, anomalie escluse — risolti).
