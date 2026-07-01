# Interazioni nel tempo — Design

**Data:** 2026-07-01
**Branch:** `interactions-over-time` (off `main` @ 782e1aa)

## Goal
Aggiungere alla Dashboard un grafico **"Interazioni nel tempo"** (totale interazioni per settimana), come sostituto utile di "reach nel tempo" (reach è **0%** valorizzato nei dataset reali; le interazioni sono popolate ~36%/13%). Nessuna migrazione.

## Contesto (stato attuale)
- **Ibrido interazioni** `app/metrics/aggregate.py::interactions(row)`: `likes+comments+shares` se almeno un componente è non-None, altrimenti fallback al campo `engagement`. Usato per il KPI `total_interactions` e `top_influencers`.
- **Mirror SQL** byte-identico `app/metrics/sql_summary.py::_INTERACTIONS` (`case(or_(likes/comments/shares not null) → coalesce-sum, else engagement)`), già usato per `total_interactions`/indici → **parità interactions==\_INTERACTIONS consolidata**.
- **Serie settimanali esistenti**: `insights.weekly_volume(rows)` (pura: `acc[week_start(pub)] += 1`) e, lato SQL, `sql_summary.temporal(db, conds, k)` che fa un GROUP BY per **giorno UTC** e poi il **rollup a settimana in Python** producendo `trend`/`weekly_trend`/`sentiment_over_time`/`peaks`. `sql_summary` assembla il dict `out` (endpoint `GET /analytics/summary` usa il path SQL).
- **Test di parità** `tests/test_sql_summary.py::test_sql_summary_full_parity`: confronta `sql_summary(...)` con `_oracle_full(...)` che ricostruisce il summary dalle funzioni pure.
- **Frontend**: `AnalyticsSummary` in `api.ts` (`weekly_trend: WeeklyPoint[]`, `WeeklyPoint{week_start,volume}`); pannelli `VolumePeaks` (Volume nel tempo, AreaChart + marker max via `lib/extrema.minMax`) e `SentimentOverTime`; la Dashboard rende `VolumePeaks` poi `SentimentOverTime`.

## Decisioni (brainstorming)
1. Metrica = **totale interazioni per settimana** (SUM ibrido), non la media-per-post (diluita dai molti post a 0).
2. Calcolo lato SQL dentro `temporal()` (che già fa il rollup settimanale) + funzione pura **oracolo** `weekly_interactions` per la parità; l'ibrido riusa `_INTERACTIONS`.
3. Grafico = AreaChart settimanale con marker **max**, più leggero di VolumePeaks (niente pannello picchi); posizionato subito **dopo "Volume nel tempo"**.
4. Onestà: settimana senza interazioni → 0.

---

## Componenti

### 1. Backend — funzione pura oracolo (`app/metrics/insights.py`)
```python
def weekly_interactions(rows: list[dict]) -> list[dict]:
    acc: dict[str, float] = defaultdict(float)
    for r in rows:
        pub = r.get("published_at")
        if not pub:
            continue
        acc[week_start(pub)] += interactions(r)
    return [{"week_start": w, "interactions": round(v)} for w, v in sorted(acc.items())]
```
- `interactions` importato da `aggregate` (già disponibile in insights.py o import locale). `round()` una volta per settimana, come `total_interactions`.

### 2. Backend — mirror SQL in `temporal()` (`app/metrics/sql_summary.py`)
- Nel SELECT day-level aggiungere `func.coalesce(func.sum(_INTERACTIONS), 0).label("inter")`.
- Nel dict `daily` aggiungere `"inter": float(r.inter)` (float, **non** arrotondato per giorno → una sola `round()` a fine settimana, per parità col path puro).
- Nel loop di rollup settimanale (dove si accumulano `wk_vol`/`wk_sent`) aggiungere `wk_inter[w] = wk_inter.get(w, 0.0) + d["inter"]`.
- `weekly_interactions = [{"week_start": w, "interactions": round(v)} for w, v in sorted(wk_inter.items())]`.
- Aggiungere `"weekly_interactions": weekly_interactions` al dict di ritorno di `temporal`.
- In `sql_summary`, aggiungere al dict `out` la chiave `"weekly_interactions": temp["weekly_interactions"]`.
- **Parità**: `weekly_interactions(rows)` (pura) somma `interactions(r)` per settimana e arrotonda una volta; il SQL somma `_INTERACTIONS` per giorno (float) → per settimana → arrotonda una volta. Poiché `interactions(r)` == `_INTERACTIONS` per riga (parità già consolidata) e la somma è associativa, i valori settimanali coincidono → byte-identici. Stesso insieme di righe (`published_at is not None`).

### 3. Backend — allineare l'oracolo di parità (`tests/test_sql_summary.py`)
- In `_oracle_full` aggiungere `s["weekly_interactions"] = weekly_interactions(rows)` (import da `insights`) così `test_sql_summary_full_parity` copre anche la nuova chiave.

### 4. Frontend — tipo + grafico (`api.ts`, nuovo componente, Dashboard)
- `api.ts`: `export interface InteractionWeekPoint { week_start: string; interactions: number }` + `AnalyticsSummary.weekly_interactions: InteractionWeekPoint[]`.
- `components/dashboard/InteractionsOverTime.tsx`: Card "Interazioni nel tempo"; `AreaChart` (`dataKey="interactions"`) come `SentimentOverTime`, asse X `week_start`, marker **max** via `minMax(data, "interactions", "week_start")` (ReferenceDot come VolumePeaks) + tooltip (`week_start · valore`, numeri `toLocaleString("it-IT")`). Empty state se `data.length===0`.
- `Dashboard.tsx`: rendere `<InteractionsOverTime data={summary.weekly_interactions} />` subito **dopo** `<VolumePeaks .../>`.

## Data flow
`GET /analytics/summary` → `sql_summary` → `temporal()` calcola anche `weekly_interactions` → nel payload → Dashboard passa `summary.weekly_interactions` al nuovo pannello. Shape **additiva**: consumer esistenti (pptx/excel/ask/digest, che leggono altre chiavi) intatti.

## Error handling / edge cases
- Settimana con 0 interazioni → `interactions=0` (il round di 0.0 è 0). Molte righe hanno 0 interazioni: normale e onesto.
- Nessuna riga con `published_at` → serie vuota `[]` → il pannello mostra l'empty state.
- Fallback `engagement` (quando likes/comments/shares tutti None) → gestito dall'ibrido, identico a `total_interactions` (nei dataset reali `engagement` è ~0 → contributo nullo).
- Float: il round una-volta-per-settimana su entrambi i lati evita divergenze di arrotondamento.

## Testing
- **Pura** (`tests/test_insights.py` append): seed di dict-row su ≥2 settimane con likes/comments/shares → `weekly_interactions` ritorna le somme settimanali corrette, ordinate, arrotondate; riga senza `published_at` esclusa.
- **Parità pura==SQL** (`tests/test_sql_summary.py`): `test_sql_summary_full_parity` copre la nuova chiave via `_oracle_full`. In più un test dedicato con seed che ha interazioni non-nulle su ≥2 settimane → `sql_summary(...)["weekly_interactions"] == weekly_interactions(rows)` **e** valori non-zero (non tautologico).
- Suite backend verde. **Smoke Postgres OBBLIGATORIO** (tocca il GROUP BY di `temporal`; aggiunta additiva della `sum(_INTERACTIONS)`): verificare su Postgres throwaway che `weekly_interactions` sia identico al path puro.
- **Frontend**: NIENTE component-test (no jsdom). Il pannello è verificato da `npm run build` (tsc) + smoke live; `minMax` è già testato.
- **Live smoke** (proj 44): il pannello "Interazioni nel tempo" mostra la serie settimanale con il picco di risonanza evidenziato (marker max); coerente col KPI "Interazioni" totale.

## Scope
**In:** `weekly_interactions` pura + mirror SQL in `temporal` + chiave nel summary; oracolo di parità aggiornato; tipo frontend; `InteractionsOverTime` (AreaChart + marker max); posizionamento in Dashboard.
**Fuori:** media-per-post; interazioni per tipo/canale nel tempo (già c'è lo spaccato per tipo altrove); reach nel tempo (dato assente); estremi/peak-summary sulle interazioni; PPTX (shape additiva, il deck non cambia).

## Open questions
Nessuna (metrica = totale settimanale, calcolo in temporal + oracolo puro, AreaChart con marker max, posizione dopo Volume nel tempo — risolti in brainstorming).
