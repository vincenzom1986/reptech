# Network grafo dei temi — Design

**Data:** 2026-07-01
**Branch:** `theme-network` (off `main` @ 94905c7)

## Goal
Un grafo a forze che mostra **i temi e le loro connessioni**: quali temi sono discussi insieme (co-occorrenza), quali sono isolati, e quanto le discussioni sono cross-tema. Risponde a "quante discussioni sono connesse e quali no, come si distribuiscono".

## Contesto (stato attuale)
- `themes.py::assign_themes(rows, taxonomy) -> (by_theme: dict[theme_id, list[rows]], classified)`: una mention può matchare **più temi** (keyword regex) → la stessa riga appare in più `by_theme[tid]`. La co-occorrenza si ricava per **identità dell'oggetto riga** (`id(r)`), senza ri-matchare.
- `_theme_metrics` calcola già volume/reach_sum/sentiment (avg) per tema da `by_theme[tid]`.
- Endpoint lazy precedente (word cloud): `GET /analytics/wordcloud` usa `_fetch_rows(db, project_id, frm, to, channel, exclude_spam, exclude_duplicates)` e ritorna `{terms: word_cloud(rows)}`. `_load_taxonomy(db, project_id)` (in `sql_summary.py`) ritorna `(taxonomy, name_by_id)`.
- Frontend: sezione Temi (`components/themes/{ThemesPanel,ThemeBubble,ThemeCard,WeakSignals,ThemeMentions}`); `InfoHint` esiste (`components/dashboard/InfoHint.tsx`). Recharts NON fa grafi a forze; solo `d3-cloud` fra le deps.

## Decisioni (brainstorming)
1. Nodo = **tema** (non audience). 2. Arco = **co-occorrenza / associazione** (temi discussi insieme; niente causalità). 3. Libreria = **`d3-force`** per il layout + render **SVG React**. 4. Nodi: size = volume, colore = sentiment. 5. **Lazy** (bottone), come la word cloud. 6. Nessuna chiamata LLM (taxonomy già esistente).

---

## Componenti

### 1. Backend — funzione pura `theme_network` (`backend/app/metrics/insights.py`)
```python
def theme_network(rows: list[dict], taxonomy: list[dict], name_by_id: dict, min_weight: int = 1) -> dict:
    ...
    return {"nodes": [...], "edges": [...], "stats": {...}}
```
Logica:
- `by_theme, classified = assign_themes(rows, taxonomy)`.
- Set di temi per mention via identità: `row_themes[id(r)].add(tid)` iterando `by_theme`. (`classified == len(row_themes)`.)
- **nodes**: per ogni tema con `volume>0`: `{"id", "name" (da name_by_id), "volume": len(by_theme[id]), "reach": round(sum _num(reach)), "sentiment_score": round(avg sentiment, 3) | None}`.
- **edges**: per ogni mention con `len(tset)>=2`, per ogni coppia ordinata `(a,b)` (a<b) incrementa il peso; tieni gli archi con `weight >= min_weight`; shape `{"source","target","weight"}`, ordinati per `-weight` poi `(source,target)`.
- **stats**: `{"classified": classified, "multi_theme": <mention con ≥2 temi>, "cross_theme_pct": round(multi/classified*100,1) if classified else 0.0, "isolated": [id dei nodi senza archi]}`.
- Pura, deterministica, nessun I/O. Testabile direttamente.

### 2. Backend — endpoint lazy (`backend/app/api/analytics.py`)
`GET /projects/{project_id}/analytics/theme-network`
- Query: filtri globali (`frm`/`to`/`channel`/`exclude_spam`/`exclude_duplicates`) + `min_weight` (int, default 1).
- `_require_project`; `rows = _fetch_rows(...)`; `taxonomy, name_by_id = _load_taxonomy(db, project_id)`.
- Se `taxonomy` assente/vuota → `{"nodes": [], "edges": [], "stats": {"classified":0,"multi_theme":0,"cross_theme_pct":0.0,"isolated":[]}, "needs_generation": true}`.
- Altrimenti → `theme_network(rows, taxonomy, name_by_id, min_weight)` (+ `"needs_generation": false`).
- Nessuna chiamata LLM. Datetime assenti dal payload.

### 3. Frontend — dipendenza + API
- Aggiungi `d3-force` (+ `@types/d3-force`) a `package.json` (committa anche il lock). Gira in CI (`npm ci`/build).
- `api.ts`: tipi `ThemeNetworkNode {id,name,volume,reach,sentiment_score:number|null}`, `ThemeNetworkEdge {source,target,weight}`, `ThemeNetworkStats {classified,multi_theme,cross_theme_pct,isolated:string[]}`, `ThemeNetwork {nodes,edges,stats,needs_generation}`; `fetchThemeNetwork(projectId, filters) -> Promise<ThemeNetwork>` (serializzazione filtri come gli altri).

### 4. Frontend — `components/themes/ThemeNetwork.tsx`
- **Lazy**: bottone "Mostra rete dei temi" → `fetchThemeNetwork` → stato loading/error/data (cache per la sessione, come peak-summary/wordcloud).
- **Layout**: `d3-force` in un `useMemo` keyed sui dati — costruisci `simNodes`/`simLinks`, applica `forceManyBody`, `forceLink(links).distance(...)`, `forceCenter`, `forceCollide(r)`, esegui N tick sincroni (~300) → posizioni `x/y` stabili; render **SVG** statico (niente loop d'animazione).
- **Render**: archi come `<line>` (spessore ∝ `weight` normalizzato, opacità bassa); nodi come `<circle>` (raggio ∝ `sqrt(volume)`, `fill` = colore sentiment da `sentiment_score`: >0.15→`--pos`, <-0.15→`--neg`, else `--neu`; null→`--muted-foreground`); label (nome) sui nodi più grandi; **hover** → tooltip (nome, volume, reach, n. temi connessi). Drag opzionale (nice-to-have, non bloccante).
- **Stats**: riga "X% delle discussioni tocca più temi · N temi isolati" (da `stats`). Temi **isolati** evidenziati (es. bordo tratteggiato o elencati sotto).
- Empty/`needs_generation` → messaggio "Genera prima i temi" / "Nessun tema nel periodo".

### 5. Frontend — `ThemesPanel.tsx`
- Integra `<ThemeNetwork projectId filters />` nella sezione Temi, con un **InfoHint "?"** che spiega: "Ogni nodo è un tema (dimensione = volume, colore = sentiment); un arco collega due temi discussi insieme (spessore = quante discussioni li toccano entrambi). I temi vicini/collegati sono correlati; quelli isolati sono discussi a sé."

## Data flow
click "Mostra rete dei temi" → `GET theme-network?<filtri>` → `_fetch_rows` + `assign_themes` → co-occorrenza → `{nodes,edges,stats}` → `d3-force` (layout) → SVG.

## Error handling / edge cases
- Nessuna taxonomy → `needs_generation:true` → messaggio, nessun crash.
- 0/1 tema con volume>0 → nodi senza archi (tutti isolati) → grafo con soli nodi; stats `cross_theme_pct=0`.
- `min_weight` alza la soglia per diradare grafi densi (default 1 = tutte le co-occorrenze reali).
- Filtri globali rispettati (stesse righe delle altre viste).

## Testing
- Backend: `theme_network` pura — co-occorrenza corretta (coppie/pesi su seed con mention multi-tema), volume/reach/sentiment per nodo, `cross_theme_pct`, `isolated` (tema senza co-occorrenza), `min_weight` filtra; endpoint (200 con taxonomy+filtri, `needs_generation` senza taxonomy). **Smoke Postgres** (l'endpoint fa `_fetch_rows` — già Postgres-safe; verifica su throwaway :5544, MAI il DB reale).
- Frontend: NIENTE component-test (no jsdom). Se serve, una piccola funzione pura (es. `sentimentColor(score)`) testabile in un `*.test.ts`. Il resto: `npm run build` (tsc: nuovi tipi, `d3-force`) + e2e/smoke live.

## Scope
**In:** `theme_network` pura + endpoint lazy; dep `d3-force`; tipi+`fetchThemeNetwork`; `ThemeNetwork.tsx` (layout+SVG+hover+stats+lazy); integrazione in `ThemesPanel` + InfoHint.
**Fuori:** audience clustering (Audiense); lead-lag/causalità ("chi genera chi"); colore-per-cluster (default sentiment); rigenerazione LLM della taxonomy; export del grafo.

## Open questions
Nessuna (nodo/arco/libreria/lazy risolti in brainstorming).
