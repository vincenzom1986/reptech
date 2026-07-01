# Zoom/pan del grafo Rete dei temi — Design

**Data:** 2026-07-01
**Branch:** `theme-graph-zoom` (off `main` @ 8f16ce1)

## Goal
Permettere di **zoomare/rimpicciolire e spostare (pan)** il grafo "Rete dei temi" per leggere chiaramente temi e sottotemi (col toggle sottotemi ci sono ~42 sotto-nodi). Frontend-only, nessuna nuova dipendenza.

## Contesto (stato attuale)
- `components/themes/ThemeNetwork.tsx`: SVG `viewBox="0 0 640 440"` che rende `<line>` (archi) e `<g><circle>/<text>` (nodi/sotto-nodi) posizionati da d3-force (300 tick sincroni in `useMemo`). Toggle "Mostra sottotemi", tooltip su hover (div assoluto `left-2 top-2`, FUORI dall'SVG). Lazy (bottone + cache).
- `W=640, H=440`. Nessuno zoom oggi (il grafo occupa tutto il viewBox, fisso).
- Deps grafo: d3-force + d3-cloud. `d3-zoom` NON installato (e NON verrà aggiunto).

## Decisioni (brainstorming)
1. Meccanismo = **fatto a mano**, nessuna dipendenza (stato `{k,tx,ty}` + `<g transform>`).
2. Controlli = **rotella** (zoom-verso-cursore) + **trascinamento** (pan) + **bottoni +/−/reset**.
3. Zoom limitato **0.4×–4×**.

---

## Componenti

### 1. Frontend — helper puro (`frontend/src/lib/graphZoom.ts`, nuovo)
```ts
export interface ZoomView { k: number; tx: number; ty: number }
export function zoomAt(v: ZoomView, factor: number, px: number, py: number, min = 0.4, max = 4): ZoomView {
  const k = Math.min(max, Math.max(min, v.k * factor));
  const scale = k / v.k;                 // rapporto reale (dopo il clamp)
  return { k, tx: px - (px - v.tx) * scale, ty: py - (py - v.ty) * scale };
}
```
- Mantiene fisso il punto `(px,py)` (in coord viewBox) sotto il cursore; `scale` è calcolato dopo il clamp, così ai limiti (0.4/4) il pan non "salta". Pura → testabile.

### 2. Frontend — `ThemeNetwork.tsx` (zoom/pan + bottoni)
- Import `zoomAt, ZoomView` da `@/lib/graphZoom`; `useRef` per l'`<svg>`.
- Stato `const [view, setView] = useState<ZoomView>({ k: 1, tx: 0, ty: 0 })`. `reset()` = `setView({k:1,tx:0,ty:0})`.
- Avvolgi TUTTO il contenuto grafico (i `<line>` + i `<g>` dei nodi) in **un** `<g transform={`translate(${view.tx},${view.ty}) scale(${view.k})`}>`.
- **Conversione cursore→viewBox**: helper interno `toVB(e)` = `const r = svgRef.current!.getBoundingClientRect(); return { x: (e.clientX-r.left)/r.width*W, y: (e.clientY-r.top)/r.height*H }`.
- **Rotella**: `onWheel` sull'`<svg>` → `e.preventDefault()`; `const {x,y}=toVB(e); const f = e.deltaY < 0 ? 1.1 : 1/1.1; setView(v => zoomAt(v, f, x, y))`. (usare `onWheel` React; se serve `{ passive:false }` per preventDefault, aggiungere `touch-action: none`/`overscroll` via style; in pratica React onWheel su SVG consente preventDefault — se non bastasse, attach nativo in un useEffect con `{passive:false}`.)
- **Pan (trascinamento)**: pointer events sull'`<svg>` → `onPointerDown` (salva last `{clientX,clientY}`, `setDragging(true)`, `setPointerCapture`), `onPointerMove` (se dragging: `dx=(e.clientX-last.x)/r.width*W`, `dy=(e.clientY-last.y)/r.height*H`; `setView(v=>({...v, tx:v.tx+dx, ty:v.ty+dy}))`; aggiorna last), `onPointerUp/Leave` (dragging=false). Cursor `grab`/`grabbing`.
  - L'hover sui nodi resta su `onMouseEnter/Leave` dei `<g>` nodo → funziona quando non si trascina.
- **Bottoni +/−/reset**: overlay `div` assoluto nell'angolo (es. `absolute right-2 top-2 flex flex-col gap-1`), stile shadcn/Tailwind (bottoncini `border rounded`): `+` = `setView(v=>zoomAt(v,1.3,W/2,H/2))`, `−` = `setView(v=>zoomAt(v,1/1.3,W/2,H/2))`, `reset` = `reset()`.
- Il **tooltip** resta com'è (div assoluto sul contenitore, fuori dal `<g>` trasformato) → posizione invariata, nessun conflitto.
- Il toggle "Mostra sottotemi", il layout d3-force, i colori, i sotto-nodi restano INVARIATI.

## Data flow
Interazione utente (rotella/drag/bottoni) → aggiorna `view={k,tx,ty}` → `<g transform>` riscala/trasla il contenuto SVG. Nessuna chiamata rete; il layout d3-force NON viene ricalcolato (solo trasformato).

## Error handling / edge cases
- `svgRef` null (primo render) → i handler girano solo dopo il mount; guardia `if (!svgRef.current) return`.
- Clamp 0.4×–4× → niente zoom infinito; ai limiti `zoomAt` ricalcola `scale` dopo il clamp (no drift).
- Drag che parte su un nodo → il pan funziona comunque (pointer sull'svg); l'hover riprende al rilascio.
- `reset` riporta a fit iniziale (k=1, nessuna traslazione = layout originale centrato nel viewBox).

## Testing
- `frontend/src/lib/graphZoom.test.ts` (vitest, puro): `zoomAt` mantiene il punto fisso (es. `zoomAt({k:1,tx:0,ty:0},2,100,100)` → `{k:2,tx:-100,ty:-100}` e il punto 100 mappa a `tx+100*k=100`); clamp al max (`factor` enorme → k=4) e al min (k=0.4); ai limiti `scale` usa il k clampato.
- Frontend: NIENTE component-test (no jsdom) → interazioni verificate da `npm run build` (tsc) + smoke live. `postTypeLabel`/`sentimentColor` già testati.

## Scope
**In:** helper puro `zoomAt` + test; zoom rotella + pan drag + bottoni +/−/reset in `ThemeNetwork` (via `<g transform>`), clamp 0.4×–4×.
**Fuori:** pinch-zoom touch (mobile) — futuro; d3-zoom; zoom su altri grafici; persistenza del livello di zoom.

## Open questions
Nessuna (meccanismo/controlli risolti in brainstorming).
