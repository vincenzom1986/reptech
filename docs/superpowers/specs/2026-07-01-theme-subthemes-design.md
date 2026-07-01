# Sottotemi (keyword) nel grafo dei temi — Design

**Data:** 2026-07-01
**Branch:** `theme-subthemes` (off `main` @ 2e1a2e2)

## Goal
Rendere il grafo "Rete dei temi" più granulare: mostrare, dietro un **toggle**, i **sottotemi** = le keyword di ciascun tema come sotto-nodi collegati al tema padre. Deterministico, **nessun costo LLM** (dati già nella taxonomy).

## Contesto (stato attuale)
- `themes.theme_network(rows, taxonomy, name_by_id, min_weight=1)` (pura): nodi=temi (volume>0) con `{id,name,volume,reach,sentiment_score,media,post_types}`, archi=co-occorrenza tema-tema, `stats`. Ritorna `{nodes,edges,stats}`.
- `_compile_matchers` compila UN regex per tema (`(?<!\w)(?:kw1|kw2|…)(?!\w)`, IGNORECASE|UNICODE). `re` è importato in `themes.py`.
- Taxonomy: `theme={id,name,description,keywords}` (4-8 keyword/tema; proj44 8 temi).
- Frontend `components/themes/ThemeNetwork.tsx`: d3-force SVG, nodi=temi (size volume, colore sentiment), archi co-occorrenza, tooltip (volume/reach/formati/tipi); lazy con bottone+cache. `sentimentColor` in `lib/sentimentColor.ts`.

## Decisioni (brainstorming)
1. Sottotemi = **keyword del tema** (deterministico, dati pronti, costo 0).
2. Rendering = **toggle "Mostra sottotemi"** (default OFF → solo temi; ON → aggiunge i sotto-nodi collegati ai temi padre).
3. Archi sotto-nodo = solo **padre-figlio** (tema→keyword). Co-occorrenza keyword↔keyword FUORI scope (eviterebbe l'hairball).

---

## Componenti

### 1. Backend — `theme_network` guadagna `subnodes`/`subedges` (`backend/app/metrics/themes.py`)
- Nel loop dei nodi (dove c'è `trows = by_theme[tid]`), per ogni tema con volume>0 calcola i sotto-nodi keyword:
  - per ogni `kw` in `t.get("keywords", [])` (non vuota): `pat = re.compile(r"(?<!\w)(?:%s)(?!\w)" % re.escape(kw), re.IGNORECASE | re.UNICODE)`; `vol = sum(1 for r in trows if pat.search(r.get("text") or ""))`; se `vol > 0`: aggiungi a `subnodes` `{"id": f"{tid}::{kw}", "theme_id": tid, "label": kw, "volume": vol}` e a `subedges` `{"source": tid, "target": f"{tid}::{kw}"}`.
- Ordina `subnodes` per `(theme_id, -volume, label)`.
- Aggiungi `"subnodes": subnodes, "subedges": subedges` al dict di ritorno.
- Calcolo sul **subset** `trows` (righe già assegnate al tema) → costo contenuto; nessun ri-fetch/LLM. Pura/deterministica.

### 2. Frontend — tipi (`frontend/src/api.ts`)
- `ThemeNetworkSubNode {id: string; theme_id: string; label: string; volume: number}`; `ThemeNetworkSubEdge {source: string; target: string}`.
- `ThemeNetwork` guadagna `subnodes: ThemeNetworkSubNode[]` e `subedges: ThemeNetworkSubEdge[]`.

### 3. Frontend — `ThemeNetwork.tsx` (toggle + rendering 2 livelli)
- Stato `showSub` (default `false`); un piccolo controllo "Mostra sottotemi" (checkbox/bottone) accanto alla riga stats, visibile solo quando ci sono dati.
- Layout `useMemo` keyed su `[state.data, showSub]`:
  - Base: theme nodes + theme-theme edges (come ora).
  - Se `showSub`: aggiungi ai sim-nodes i `subnodes` (con un `kind:"sub"` + `theme_id`) e ai links i `subedges`; esegui la stessa simulazione a 300 tick.
- Render:
  - Sotto-nodi: `<circle>` piccoli (raggio fisso ~4), `fill` = colore del **tema padre** (`sentimentColor` del tema, mappa `theme_id`→sentiment_score) con opacità ridotta; **link padre-figlio** `<line>` sottile/tenue.
  - Label sotto-nodo solo on-hover.
  - Tooltip sotto-nodo: `label` (keyword) + `volume` + nome del tema padre.
- I temi restano invariati (size/colore/tooltip formati-tipi).

## Data flow
`GET /analytics/theme-network` (invariato, ora ritorna anche `subnodes`/`subedges`) → `ThemeNetwork`: toggle OFF mostra i temi; ON aggiunge i sotto-nodi keyword.

## Error handling / edge cases
- Tema senza keyword o keyword con 0 match nel tema → nessun sotto-nodo per quella keyword (solo volume>0).
- Toggle ON con 0 subnodes → grafo identico ai soli temi (nessun crash).
- `showSub` ricalcola il layout (keyed nel useMemo) → posizioni stabili in entrambi gli stati.
- Filtri globali rispettati (i sottotemi si calcolano sulle stesse righe filtrate).

## Testing
- Backend: estendi i test di `theme_network` — seed con un tema le cui mention contengono alcune keyword (es. taxonomy con keyword ["caro","prezzo"] e mention che le citano) → asserisci `subnodes` coi volumi keyword corretti (id `"<tid>::<kw>"`, volume = n. mention che matchano) e `subedges` padre-figlio; keyword con 0 match assente. Pura, nessun LLM/DB nuovo. I test/endpoint esistenti restano verdi (campi additivi).
- Frontend: NIENTE component-test (no jsdom). Logica di presentazione (toggle+layout) coperta da `npm run build` + smoke live. (Eventuale helper puro estraibile se serve, ma il grosso è la simulazione d3.)
- Smoke Postgres non necessario (nessun SQL nuovo). Suite backend verde.

## Scope
**In:** `subnodes`/`subedges` in `theme_network` (keyword-satellite, parent-child); tipi frontend; toggle "Mostra sottotemi" + rendering 2 livelli in `ThemeNetwork`.
**Fuori:** co-occorrenza keyword↔keyword; top-termini derivati (approccio B); LLM/rigenerazione taxonomy; nuovi endpoint/dep.

## Open questions
Nessuna (keyword-satellite + toggle risolti in brainstorming).
